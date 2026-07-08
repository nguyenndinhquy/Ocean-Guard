r"""In ra SIM_START_TIME hợp lệ cho kịch bản KẾ TIẾP khi test liên tục.

Mỗi kịch bản dồn 2-3.5 giờ mô phỏng vào vài phút thực, nên MAX(timestamp)
trong DB luôn vượt giờ thực sau khi chạy. Bản đồ live neo theo MAX(timestamp),
vì vậy kịch bản kế tiếp phải bắt đầu SAU điểm cuối của kịch bản trước —
script này trả về MAX(timestamp) + 1 phút (hoặc UTC now nếu DB trống/trễ).

Dùng (PowerShell, từ thư mục sim-rust):
    $env:SIM_START_TIME = (& ..\.venv\Scripts\python.exe ..\scripts\next_scenario_start.py)
Dùng (bash, từ thư mục sim-rust):
    export SIM_START_TIME=$(../.venv/Scripts/python.exe ../scripts/next_scenario_start.py)

Đọc DB ở chế độ read_only nên chạy được khi processor đang bật.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "db" / "ocean_guard.db"


def main() -> int:
    utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
    start = utc_now
    try:
        con = duckdb.connect(str(DB_PATH), read_only=True)
        max_ts = con.sql("SELECT MAX(timestamp) FROM raw_vms").fetchone()[0]
        con.close()
        if max_ts is not None and max_ts + timedelta(minutes=1) > start:
            start = max_ts + timedelta(minutes=1)
    except duckdb.Error as exc:
        print(f"[canh bao] khong doc duoc DB, dung UTC now: {exc}", file=sys.stderr)

    print(start.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
