#!/usr/bin/env python3
"""
real_ais_evidence.py — PLAUSIBILITY / ROBUSTNESS CHECK trên dữ liệu AIS thật.

*** KHÔNG đo accuracy. *** Dữ liệu thật không có nhãn ground-truth nên script này
CHỈ kiểm chứng: pipeline OceanGuard có ingest được dữ liệu thực tế (real MMSI,
real toạ độ, real độ phủ thời gian) end-to-end mà không crash, tính H3, ghi DuckDB,
và cho phân bố nội tại hợp lý hay không.

QUAN TRỌNG — KHÔNG sửa "thứ đang được kiểm":
  - Import nguyên trạng VmsTransformer + DuckDBWriter + TcpIngestor từ processor-py.
  - Dùng đúng RESTRICTED_ZONES / WATER_CELLS / H3_RESOLUTION từ config.
  - Ghi vào DB evidence RIÊNG (data/evidence/…), KHÔNG đụng data/db/ocean_guard.db.

NGUỒN DỮ LIỆU THẬT:
  data/seeds/Data_AIS_VN_2024_Filtered.parquet
  → Đây KHÔNG phải raw AIS position reports. Đây là dữ liệu kiểu Global Fishing
    Watch: fishing-effort GỘP THEO NGÀY trên lưới ô 0.1°.
    Cột: date, cell_ll_lat, cell_ll_lon, mmsi, hours, fishing_hours.
    → Không có SOG / COG / heading / nav_status / timestamp dưới-ngày.

MAPPING (mỗi dòng GFW → một position report theo contract processor):
  msg_type   = 18 (Class B — phù hợp tàu cá)
  mmsi       = mmsi thật
  lat, lon   = TÂM ô lưới = cell_ll + 0.05° (toạ độ THẬT, độ phân giải 0.1°)
  timestamp  = date + offset trong-ngày tổng hợp, đuôi 'Z' (UTC) — xem chú thích bug TZ
  speed      = TÁI DỰNG từ 2 tâm ô liên tiếp / Δt (KHÔNG phải SOG thật) — clamp [0,102.2]
  course     = TÁI DỰNG bearing giữa 2 tâm ô (KHÔNG phải COG thật)
  heading    = 511   (ITU: không khả dụng)
  nav_status = 15    (ITU: undefined — KHÔNG suy ra từ fishing_hours để tránh "mớm" đáp án)

GHI CHÚ accuracy: vì nav_status=15 và speed/course là tái dựng (dữ liệu gốc gộp theo
ngày, mất kinematics), nhánh phát hiện fishing hầu như chỉ chạy qua behavior-detector
với dữ liệu thưa → phần lớn 'unknown'. Đây là KẾT QUẢ HỢP LỆ, KHÔNG được diễn giải
thành "độ chính xác".

Cách chạy:
  python scripts/real_ais_evidence.py --vessels 300 --max-rows 40000
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

import duckdb
import polars as pl

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "processor-py"))

import config  # noqa: E402  (đọc RESTRICTED_ZONES / WATER_CELLS / H3_RESOLUTION thật)
from geo_utils import haversine_nm, bearing_deg  # noqa: E402
from transformer import VmsTransformer  # noqa: E402
from storage import DuckDBWriter  # noqa: E402
from ingestor import TcpIngestor  # noqa: E402

PARQUET = REPO_ROOT / "data" / "seeds" / "Data_AIS_VN_2024_Filtered.parquet"
CELL_DEG = 0.1            # GFW grid resolution
SLOT_MIN = 30            # khoảng cách trong-ngày tổng hợp giữa 2 điểm của 1 tàu (phút)
SPEED_CAP = 102.2        # ngưỡng validator của processor


# ─────────────────────────────────────────────────────────────────────────────
# 1. Build contract records từ GFW parquet
# ─────────────────────────────────────────────────────────────────────────────

def build_records(n_vessels: int, max_rows: int, seed: int) -> tuple[list[dict], dict]:
    """Đọc parquet thật, map sang contract JSON Lines. Trả (records, stats)."""
    df = pl.read_parquet(PARQUET)
    total_rows = df.height

    # Chọn tàu xác định (deterministic): sort mmsi rồi lấy n_vessels đầu.
    all_mmsi = df.select("mmsi").unique().sort("mmsi")["mmsi"].to_list()
    chosen = all_mmsi[:n_vessels]
    sub = df.filter(pl.col("mmsi").is_in(chosen)).sort(["mmsi", "date", "cell_ll_lon", "cell_ll_lat"])

    stats = {
        "parquet_total_rows": total_rows,
        "parquet_total_vessels": len(all_mmsi),
        "selected_vessels": len(chosen),
        "rows_for_selected": sub.height,
        "read": 0, "mapped_ok": 0,
        "dropped_bad_coord": 0, "dropped_null_mmsi": 0,
        "speed_clamped": 0,
    }

    records: list[dict] = []
    prev_by_mmsi: dict[int, dict] = {}
    day_slot: dict[tuple, int] = defaultdict(int)  # (mmsi, date) -> counter

    for r in sub.iter_rows(named=True):
        if max_rows and stats["mapped_ok"] >= max_rows:
            break
        stats["read"] += 1

        mmsi = r["mmsi"]
        if mmsi is None:
            stats["dropped_null_mmsi"] += 1
            continue

        lat = r["cell_ll_lat"] + CELL_DEG / 2.0
        lon = r["cell_ll_lon"] + CELL_DEG / 2.0
        if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            stats["dropped_bad_coord"] += 1
            continue

        # timestamp tổng hợp: midnight(date) + slot*30' — đuôi 'Z' = UTC.
        # BUG TZ lịch sử: processor parse '...Z' thành naive datetime GIỮ NGUYÊN
        # clock-time (không +7). Ta emit 'Z' và verify lại year=2024 trong DB.
        d = datetime.strptime(r["date"], "%Y-%m-%d")
        slot = day_slot[(mmsi, r["date"])]
        day_slot[(mmsi, r["date"])] += 1
        ts = d + timedelta(minutes=SLOT_MIN * slot)
        ts_str = ts.strftime("%Y-%m-%dT%H:%M:%SZ")

        cur = {"lat": lat, "lon": lon}
        prev = prev_by_mmsi.get(mmsi)
        speed = 0.0
        course = 0.0
        if prev is not None:
            dt_h = (ts - prev["ts"]).total_seconds() / 3600.0
            if dt_h > 0:
                nm = haversine_nm(prev, cur)
                speed = nm / dt_h
                if speed > SPEED_CAP:
                    stats["speed_clamped"] += 1
                    speed = SPEED_CAP
            b = bearing_deg(prev, cur)
            course = b if b is not None else 0.0
        prev_by_mmsi[mmsi] = {"lat": lat, "lon": lon, "ts": ts}

        records.append({
            "msg_type": 18,
            "mmsi": int(mmsi),
            "timestamp": ts_str,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "speed": round(float(speed), 2),
            "course": round(float(course), 1),
            "heading": 511,       # ITU: không khả dụng
            "nav_status": 15,     # ITU: undefined
        })
        stats["mapped_ok"] += 1

    return records, stats


# ─────────────────────────────────────────────────────────────────────────────
# 2. Chạy qua REAL transformer + writer (đường ống thật, DB evidence riêng)
# ─────────────────────────────────────────────────────────────────────────────

def run_pipeline(records: list[dict], db_path: Path, chunk: int) -> dict:
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    transformer = VmsTransformer(config.RESTRICTED_ZONES, config.WATER_CELLS)
    writer = DuckDBWriter(str(db_path))
    t_init = time.time() - t0

    written = 0
    crash = None
    try:
        for i in range(0, len(records), chunk):
            batch = records[i:i + chunk]
            pos_df = transformer.process(batch)   # ĐÚNG code phát hiện, KHÔNG sửa
            if pos_df is not None and not pos_df.is_empty():
                writer.write_batch(pos_df)
                written += len(pos_df)
    except Exception as exc:  # bắt để báo nguyên văn, không nuốt
        import traceback
        crash = traceback.format_exc()

    return {"init_secs": round(t_init, 1), "elapsed_secs": round(time.time() - t0, 1),
            "written": written, "crash": crash}


# ─────────────────────────────────────────────────────────────────────────────
# 3. TCP smoke + anomaly probe (kiểm robustness tầng socket/sticky-packet)
# ─────────────────────────────────────────────────────────────────────────────

def tcp_smoke(records: list[dict], db_path: Path, port: int, n: int) -> dict:
    """Stream n bản ghi thật + vài bản ghi DỊ THƯỜNG qua TCP tới REAL TcpIngestor."""
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    transformer = VmsTransformer(config.RESTRICTED_ZONES, config.WATER_CELLS)
    writer = DuckDBWriter(str(db_path))
    ingestor = TcpIngestor(transformer, writer)

    # REAL TcpIngestor.run() bind config.HOST:config.PORT — chạy trong daemon thread.
    srv_err = {}
    def _serve():
        try:
            ingestor.run()
        except Exception as exc:  # noqa
            srv_err["err"] = repr(exc)
    threading.Thread(target=_serve, daemon=True).start()
    time.sleep(1.0)

    sample = records[:n]
    # Bản ghi dị thường (cố ý) để xem validator xử lý graceful:
    anomalies = [
        '{"msg_type":18,"mmsi":574999001,"timestamp":"2024-06-01T00:00:00Z","lat":999.0,"lon":108.5,"speed":3.0}',  # lat ngoài miền
        '{"msg_type":18,"mmsi":574999002,"timestamp":"2024-06-01T00:00:00Z","lat":10.5,"lon":108.5,"speed":-5.0}',  # SOG âm
        '{"msg_type":18,"mmsi":574999003,"timestamp":"2024-06-01T00:00:00Z","lat":10.5,"lon":108.5,"speed":9999}',  # SOG khổng lồ
        '{"msg_type":18,"mmsi":574999004,"timestamp":"not-a-timestamp","lat":10.5,"lon":108.5,"speed":3.0}',        # ts hỏng
        '{"msg_type":18,"mmsi":574999005,"lat":10.5,"lon":108.5,"speed":3.0}',                                       # thiếu timestamp
        '{"msg_type":18,"mmsi":574999006,"timestamp":"2024-06-01T00:00:00Z","speed":3.0}',                          # thiếu lat/lon
        '{"brok en json',                                                                                            # JSON hỏng
    ]
    payload = "\n".join([json.dumps(x) for x in sample] + anomalies) + "\n"
    raw = payload.encode("utf-8")

    crash = None
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        # Gửi theo từng mẩu 1500 byte để CỐ TÌNH chẻ JSON Lines (test sticky-packet).
        for i in range(0, len(raw), 1500):
            s.sendall(raw[i:i + 1500])
            time.sleep(0.01)
        s.close()
    except Exception as exc:
        import traceback
        crash = traceback.format_exc()

    # Đợi handler drain + flush. DuckDB không cho read_only song song với
    # write-connection TRONG CÙNG process → nếu writer còn mở sẽ ném exception;
    # ta retry tới khi count ổn định (writes đã xong) hoặc hết giờ.
    rows = 0
    stable = 0
    for _ in range(40):  # tối đa ~40s
        time.sleep(1)
        try:
            n = duckdb.connect(str(db_path), read_only=True).execute(
                "SELECT count(*) FROM raw_vms").fetchone()[0]
        except Exception:
            continue  # writer còn mở (đang flush) → đợi
        if n == rows and n > 0:
            stable += 1
            if stable >= 3:
                break
        else:
            stable = 0
        rows = n
    return {"sent_real": len(sample), "sent_anomalies": len(anomalies),
            "stored": rows, "server_err": srv_err.get("err"), "crash": crash}


# ─────────────────────────────────────────────────────────────────────────────
# 4. Thống kê output từ DB evidence
# ─────────────────────────────────────────────────────────────────────────────

def summarize(db_path: Path) -> dict:
    c = duckdb.connect(str(db_path), read_only=True)
    out = {}
    out["rows"] = c.execute("SELECT count(*) FROM raw_vms").fetchone()[0]
    out["vessels"] = c.execute("SELECT count(DISTINCT mmsi) FROM raw_vms").fetchone()[0]
    out["ts_min"], out["ts_max"] = c.execute(
        "SELECT min(timestamp), max(timestamp) FROM raw_vms").fetchone()
    out["lat_min"], out["lat_max"], out["lon_min"], out["lon_max"] = c.execute(
        "SELECT min(lat),max(lat),min(lon),max(lon) FROM raw_vms").fetchone()
    out["activity"] = c.execute(
        "SELECT activity_state, count(*) FROM raw_vms GROUP BY 1 ORDER BY 2 DESC").fetchall()
    out["risk"] = c.execute(
        "SELECT risk_level, count(*) FROM raw_vms GROUP BY 1 ORDER BY 2 DESC").fetchall()
    out["zone"] = c.execute(
        "SELECT zone_status, count(*) FROM raw_vms GROUP BY 1 ORDER BY 2 DESC").fetchall()
    out["in_restricted"] = c.execute(
        "SELECT count(*) FROM raw_vms WHERE in_restricted_zone = TRUE").fetchone()[0] \
        if "in_restricted_zone" in {r[0] for r in c.execute("DESCRIBE raw_vms").fetchall()} else "n/a"
    out["violations"] = c.execute(
        "SELECT count(*) FROM raw_vms WHERE is_violation = TRUE").fetchone()[0]
    out["outside_zone"] = c.execute(
        "SELECT count(*) FROM raw_vms WHERE is_outside_zone = TRUE").fetchone()[0]
    # sanity: speed của các điểm activity='suspected_fishing' vs 'moving'
    out["speed_by_activity"] = c.execute(
        "SELECT activity_state, round(avg(speed),2), round(min(speed),2), round(max(speed),2), count(*) "
        "FROM raw_vms GROUP BY 1 ORDER BY 5 DESC").fetchall()
    out["bad_speed"] = c.execute(
        "SELECT count(*) FROM raw_vms WHERE speed < 0 OR speed > 102.2").fetchone()[0]
    out["bad_coord"] = c.execute(
        "SELECT count(*) FROM raw_vms WHERE lat < -90 OR lat > 90 OR lon < -180 OR lon > 180").fetchone()[0]
    out["samples"] = c.execute(
        "SELECT mmsi, CAST(timestamp AS VARCHAR), round(lat,4), round(lon,4), speed, "
        "h3_index, activity_state, zone_status, risk_level, is_violation "
        "FROM raw_vms ORDER BY mmsi, timestamp LIMIT 5").fetchall()
    c.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vessels", type=int, default=300)
    ap.add_argument("--max-rows", type=int, default=40000)
    ap.add_argument("--chunk", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--port", type=int, default=config.PORT)
    ap.add_argument("--tcp-smoke", type=int, default=2000)
    ap.add_argument("--db", default=str(REPO_ROOT / "data" / "evidence" / "real_ais_eval.db"))
    args = ap.parse_args()

    print("=" * 70)
    print("PLAUSIBILITY / ROBUSTNESS CHECK — AIS THẬT (KHÔNG đo accuracy)")
    print("=" * 70)
    print(f"Restricted H3 cells (thật): {len(config.RESTRICTED_ZONES):,}")
    print(f"Water-mask H3 cells (thật): {len(config.WATER_CELLS):,}")
    print(f"H3 resolution: {config.H3_RESOLUTION}\n")

    print("[1] Build contract records từ GFW parquet thật ...")
    records, st = build_records(args.vessels, args.max_rows, args.seed)
    for k, v in st.items():
        print(f"    {k}: {v:,}" if isinstance(v, int) else f"    {k}: {v}")
    if not records:
        print("    [LỖI] Không có record nào — dừng.")
        return 1

    main_db = Path(args.db)
    print(f"\n[2] Chạy REAL pipeline (transformer+writer) → {main_db.relative_to(REPO_ROOT)}")
    rp = run_pipeline(records, main_db, args.chunk)
    print(f"    init={rp['init_secs']}s  total={rp['elapsed_secs']}s  written={rp['written']:,}")
    if rp["crash"]:
        print("    [CRASH]\n" + rp["crash"])

    print(f"\n[3] TCP smoke + anomaly probe (REAL TcpIngestor @127.0.0.1:{args.port})")
    smoke_db = main_db.parent / "real_ais_tcp_smoke.db"
    sm = tcp_smoke(records, smoke_db, args.port, args.tcp_smoke)
    print(f"    sent_real={sm['sent_real']} sent_anomalies={sm['sent_anomalies']} "
          f"stored={sm['stored']} server_err={sm['server_err']}")
    if sm["crash"]:
        print("    [CRASH]\n" + sm["crash"])

    print("\n[4] Thống kê output (DB evidence chính):")
    s = summarize(main_db)
    print(f"    rows={s['rows']:,}  vessels={s['vessels']:,}")
    print(f"    timestamp: {s['ts_min']} → {s['ts_max']}")
    print(f"    bbox: lat[{s['lat_min']:.3f},{s['lat_max']:.3f}] lon[{s['lon_min']:.3f},{s['lon_max']:.3f}]")
    print(f"    in_restricted_zone={s['in_restricted']}  violations={s['violations']}  outside_zone={s['outside_zone']}")
    print(f"    bad_speed_in_db={s['bad_speed']}  bad_coord_in_db={s['bad_coord']}")
    print("    activity_state:", s["activity"])
    print("    risk_level    :", s["risk"])
    print("    zone_status   :", s["zone"])
    print("    speed_by_activity (state, avg, min, max, n):")
    for row in s["speed_by_activity"]:
        print("       ", row)
    print("    5 sample rows (mmsi, ts, lat, lon, speed, h3, activity, zone, risk, viol):")
    for row in s["samples"]:
        print("       ", row)

    # Lưu evidence JSON
    ev = {"feeder_stats": st, "run_pipeline": rp, "tcp_smoke": sm,
          "summary": {k: (v if not isinstance(v, list) else [list(x) for x in v])
                      for k, v in s.items()}}
    evp = REPO_ROOT / "out_real_ais_evidence.json"
    evp.write_text(json.dumps(ev, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\n    Đã lưu evidence: {evp.name}")

    parse_ok = st["mapped_ok"] / st["read"] * 100 if st["read"] else 0
    print(f"\n  PARSE-OK (feeder): {st['mapped_ok']:,}/{st['read']:,} = {parse_ok:.2f}%")
    print(f"  Crash chính: {'KHÔNG' if not rp['crash'] else 'CÓ'} | Crash TCP: {'KHÔNG' if not sm['crash'] else 'CÓ'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
