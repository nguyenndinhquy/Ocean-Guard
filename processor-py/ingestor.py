# =============================================================================
# ingestor.py — Tầng Extract của pipeline ELT
# =============================================================================

import json
import threading
import time
from socket import socket, AF_INET, SOCK_STREAM, SOL_SOCKET, SO_REUSEADDR

import config
from storage import DuckDBWriter
from transformer import VmsTransformer


class TcpIngestor:
    """
    TCP server nhận NDJSON từ sim-rust, gom batch và điều phối
    qua transform → storage.
    """

    def __init__(self, transformer: VmsTransformer, writer: DuckDBWriter) -> None:
        self._transformer = transformer
        self._writer      = writer
        self._flush_lock  = threading.Lock()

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
        print(f"[ingestor] Listening on {config.HOST}:{config.PORT}", flush=True)

        while True:
            conn_sock, addr = server.accept()
            print(f"[ingestor] Connected: {addr}", flush=True)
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
                        except json.JSONDecodeError:
                            pass  # bỏ qua dòng hỏng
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
                except json.JSONDecodeError:
                    pass

            # Flush phần còn lại khi client ngắt
            if batch:
                self._flush(batch)
        except Exception as exc:
            print(f"[ingestor] Error from {addr}: {exc}", flush=True)
        finally:
            conn_sock.close()
            print(f"[ingestor] Disconnected: {addr}", flush=True)

    # ── Batch flush ───────────────────────────────────────────────────────────

    def _flush(self, records: list[dict]) -> None:
        """Tách batch thành 3 nhóm (positions / static / zone events) rồi ghi DuckDB."""
        with self._flush_lock:
            pos_df      = self._transformer.process(records)
            static_recs = self._transformer.process_static(records)
            zone_recs   = self._transformer.process_zone_events(records)

            n_pos = n_static = n_zone = 0
            if pos_df is not None and not pos_df.is_empty():
                self._writer.write_batch(pos_df)
                n_pos = len(pos_df)
            if static_recs:
                self._writer.write_static_batch(static_recs)
                n_static = len(static_recs)
            if zone_recs:
                self._writer.write_zone_events(zone_recs)
                n_zone = len(zone_recs)

            if n_pos or n_static or n_zone:
                print(
                    f"[ingestor] Wrote pos={n_pos} static={n_static} "
                    f"zone={n_zone} to DuckDB",
                    flush=True,
                )
