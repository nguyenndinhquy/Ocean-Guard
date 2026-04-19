# =============================================================================
# ingestor.py — Tầng Extract của pipeline ELT
#
# Nhiệm vụ:
#   Lắng nghe kết nối TCP từ sim-rust, nhận byte stream, tách thành
#   các JSON Lines, gom đủ batch rồi đẩy qua VmsTransformer → DuckDBWriter.
#
#   Cơ chế batching (architecture.md § processor-py):
#     - Flush khi đủ BATCH_SIZE records (100)
#     - Flush khi hết BATCH_TIMEOUT_SECS giây (5s) dù chưa đủ batch
#
#   Reconnect: chấp nhận kết nối mới sau khi client ngắt (vòng lặp ngoài).
#
# Phụ thuộc:
#   VmsTransformer (transformer.py) — xử lý transform
#   DuckDBWriter   (storage.py)     — ghi DuckDB
# =============================================================================

import json
import time
from socket import socket, AF_INET, SOCK_STREAM

import config
from transformer import VmsTransformer
from storage import DuckDBWriter


class TcpIngestor:
    """
    TCP server nhận dữ liệu NDJSON từ sim-rust,
    gom batch và điều phối qua transform → storage.
    """

    def __init__(self, transformer: VmsTransformer, writer: DuckDBWriter) -> None:
        self._transformer = transformer
        self._writer      = writer

    # ── Entry point ───────────────────────────────────────────────────────────

    def run(self) -> None:
        """
        Khởi động TCP server, vòng lặp chấp nhận kết nối liên tục.
        Mỗi kết nối mới được xử lý bởi _handle_connection().

        TODO: Implement ở đây
        """
        raise NotImplementedError

    # ── Connection handler ────────────────────────────────────────────────────

    def _handle_connection(self, conn_sock: socket, addr: tuple) -> None:
        """
        Đọc byte stream từ một client, tách newline, parse JSON,
        gom vào batch_records.

        Flush batch khi:
          - len(batch_records) >= config.BATCH_SIZE
          - Thời gian từ lần flush cuối >= config.BATCH_TIMEOUT_SECS

        Khi client ngắt kết nối (data rỗng): flush batch còn lại rồi return.

        TODO: Implement ở đây
        """
        raise NotImplementedError

    # ── Batch flush ───────────────────────────────────────────────────────────

    def _flush(self, records: list[dict]) -> None:
        """
        Đẩy một batch records qua transformer rồi ghi vào DuckDB.
        Bỏ qua nếu transformer trả về None (batch rỗng sau validate).

        TODO: Implement ở đây
        """
        raise NotImplementedError
