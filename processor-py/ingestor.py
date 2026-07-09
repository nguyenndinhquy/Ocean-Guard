# =============================================================================
# ingestor.py — Tầng Extract của pipeline ETL (micro-batch)
# =============================================================================

import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from socket import socket, AF_INET, SOCK_STREAM, SOL_SOCKET, SO_REUSEADDR

import config
from storage import DuckDBWriter
from transformer import VmsTransformer

logger = logging.getLogger(__name__)


class TcpIngestor:
    """
    TCP server nhận NDJSON từ sim-rust, gom batch và điều phối
    qua transform → storage.
    """

    def __init__(self, transformer: VmsTransformer, writer: DuckDBWriter) -> None:
        self._transformer = transformer
        self._writer      = writer
        self._flush_lock  = threading.Lock()
        self._bench_mode  = os.environ.get("BENCH_MODE", "").strip() == "1"
        self._metrics_path = os.environ.get("BENCH_METRICS_PATH", "").strip()
        self._metrics_lock = threading.Lock()
        self._metrics = {
            "rx_total": 0,
            "flush_total": 0,
            "pos_written": 0,
            "parse_dropped": 0,
        }

    def get_metrics(self) -> dict:
        with self._metrics_lock:
            return dict(self._metrics)

    def _bump_metric(self, key: str, delta: int = 1) -> None:
        if not self._bench_mode:
            return
        with self._metrics_lock:
            self._metrics[key] = self._metrics.get(key, 0) + delta

    def _write_metrics_snapshot(self) -> None:
        if not self._bench_mode or not self._metrics_path:
            return
        payload = {
            **self.get_metrics(),
            "ts_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        try:
            with open(self._metrics_path, "w", encoding="utf-8") as f:
                json.dump(payload, f)
        except OSError as exc:
            logger.debug("bench metrics write failed: %s", exc)

    # ── Entry point ───────────────────────────────────────────────────────────

    def run(self) -> None:
        """
        Khởi động TCP server. Mỗi kết nối được xử lý trong daemon thread riêng
        — nhiều client (sim-rust) có thể kết nối đồng thời.
        """
        server = socket(AF_INET, SOCK_STREAM)
        server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        server.bind((config.HOST, config.PORT))
        server.listen(5)
        logger.info("Listening on %s:%s", config.HOST, config.PORT)

        while True:
            conn_sock, addr = server.accept()
            logger.info("Connected: %s", addr)
            threading.Thread(
                target=self._handle_connection,
                args=(conn_sock, addr),
                daemon=True,
            ).start()

    # ── Connection handler ────────────────────────────────────────────────────

    def _handle_connection(self, conn_sock: socket, addr: tuple) -> None:
        """
        Đọc byte stream, tách JSON Lines, gom batch.
        Flush khi đủ BATCH_SIZE hoặc hết BATCH_TIMEOUT_SECS.
        Chạy trong daemon thread riêng — tự đóng socket khi xong.
        """
        batch: list[dict] = []
        last_flush = time.monotonic()
        buf = ""
        conn_sock.settimeout(0.5)

        try:
            while True:
                timed_out = False
                try:
                    data = conn_sock.recv(8192)
                except TimeoutError:
                    timed_out = True
                    data = b""
                except OSError:
                    break

                if data:
                    buf += data.decode("utf-8", errors="replace")

                    # Tách từng JSON Lines
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            batch.append(json.loads(line))
                            self._bump_metric("rx_total")
                        except json.JSONDecodeError:
                            self._bump_metric("parse_dropped")
                            logger.warning(
                                "Dropped invalid JSON line from %s: %r",
                                addr,
                                line[:120],
                            )
                elif timed_out:
                    # Socket timeout: kiểm tra timeout flush trước khi tiếp tục recv
                    now = time.monotonic()
                    if batch and (now - last_flush) >= config.BATCH_TIMEOUT_SECS:
                        self._flush(batch)
                        batch = []
                        last_flush = now
                    continue
                else:
                    # Peer đóng kết nối
                    break

                now = time.monotonic()
                if (
                    len(batch) >= config.BATCH_SIZE
                    or (now - last_flush) >= config.BATCH_TIMEOUT_SECS
                ) and batch:
                    self._flush(batch)
                    batch = []
                    last_flush = now

            # Parse nốt dòng JSON cuối không có newline
            tail = buf.strip()
            if tail:
                try:
                    batch.append(json.loads(tail))
                    self._bump_metric("rx_total")
                except json.JSONDecodeError:
                    self._bump_metric("parse_dropped")
                    logger.warning(
                        "Dropped invalid JSON tail from %s: %r",
                        addr,
                        tail[:120],
                    )

            # Flush phần còn lại khi client ngắt
            if batch:
                self._flush(batch)
        except Exception as exc:
            logger.error("Error from %s: %s", addr, exc)
        finally:
            conn_sock.close()
            logger.info("Disconnected: %s", addr)

    # ── Batch flush ───────────────────────────────────────────────────────────

    def _flush(self, records: list[dict]) -> None:
        """Tách batch thành 3 nhóm (positions / static / zone events) rồi ghi DuckDB.

        Không được raise: lỗi ghi (vd. lock DB) chỉ mất batch hiện tại,
        không được giết connection handler — tàu sẽ mất khỏi live feed vĩnh viễn.
        """
        with self._flush_lock:
            n_pos = n_static = n_zone = 0
            try:
                pos_df      = self._transformer.process(records)
                static_recs = self._transformer.process_static(records)
                zone_recs   = self._transformer.process_zone_events(records)

                if pos_df is not None and not pos_df.is_empty():
                    self._writer.write_batch(pos_df)
                    n_pos = len(pos_df)
                if static_recs:
                    self._writer.write_static_batch(static_recs)
                    n_static = len(static_recs)
                if zone_recs:
                    self._writer.write_zone_events(zone_recs)
                    n_zone = len(zone_recs)
            except Exception:
                logger.exception("Flush failed — bỏ %d records, giữ kết nối", len(records))

            if n_pos or n_static or n_zone:
                logger.info("Wrote pos=%s static=%s zone=%s to DuckDB", n_pos, n_static, n_zone)
            if self._bench_mode:
                self._bump_metric("flush_total")
                if n_pos:
                    self._bump_metric("pos_written", n_pos)
                self._write_metrics_snapshot()
