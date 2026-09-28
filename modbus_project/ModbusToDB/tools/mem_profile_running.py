"""Sample memory of a running Modbus_Tool.py process for ~3 minutes."""
from __future__ import annotations

import csv
import time
from pathlib import Path

import psutil

OUT = Path(__file__).resolve().parent.parent / "logs" / "mem_profile_modbus_tool.csv"


def find_main() -> psutil.Process:
    candidates: list[psutil.Process] = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
            if "Modbus_Tool.py" in cmd or "Modbus_Tool" in cmd:
                candidates.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not candidates:
        raise SystemExit("Modbus_Tool process not found")
    main = max(candidates, key=lambda p: p.memory_info().rss)
    print(f"Found {len(candidates)} related process(es); main PID={main.pid}")
    return main


def main() -> None:
    main_proc = find_main()
    rows: list[dict] = []
    t0 = time.time()
    samples = 36  # 36 * 5s ≈ 180s
    for _ in range(samples):
        try:
            p = psutil.Process(main_proc.pid)
            mi = p.memory_info()
            ws = mi.rss / (1024 * 1024)
            priv = getattr(mi, "private", mi.rss) / (1024 * 1024)
            thr = p.num_threads()
            cpu = p.cpu_percent(interval=0.2)
            cpu_times = p.cpu_times().user + p.cpu_times().system
            handles = p.num_handles() if hasattr(p, "num_handles") else 0
            elapsed = int(time.time() - t0)
            print(
                f"{elapsed:4d}s | pid={main_proc.pid} | WS={ws:7.1f} MB | "
                f"Private={priv:7.1f} MB | thr={thr:3d} | handles={handles:5d} | "
                f"cpu%={cpu:5.1f} | cpu_s={cpu_times:6.1f}",
                flush=True,
            )
            rows.append(
                {
                    "sec": elapsed,
                    "ws": round(ws, 1),
                    "private": round(priv, 1),
                    "thr": thr,
                    "handles": handles,
                    "cpu_pct": round(cpu, 1),
                    "cpu_s": round(cpu_times, 1),
                }
            )
        except psutil.NoSuchProcess:
            print("Process exited")
            break
        time.sleep(5)

    if not rows:
        raise SystemExit("No samples collected")

    first, last = rows[0], rows[-1]
    print()
    print("======== SUMMARY ========")
    print(f"samples={len(rows)} duration={last['sec']}s")
    print(
        f"WS:      first={first['ws']} last={last['ws']} "
        f"delta={round(last['ws'] - first['ws'], 1)} "
        f"min={min(r['ws'] for r in rows)} max={max(r['ws'] for r in rows)}"
    )
    print(
        f"Private: first={first['private']} last={last['private']} "
        f"delta={round(last['private'] - first['private'], 1)} "
        f"min={min(r['private'] for r in rows)} max={max(r['private'] for r in rows)}"
    )
    print(f"threads: min={min(r['thr'] for r in rows)} max={max(r['thr'] for r in rows)}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
