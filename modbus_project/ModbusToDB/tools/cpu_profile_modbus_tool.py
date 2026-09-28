"""Sample CPU/memory of running Modbus_Tool after monitoring optimization."""
from __future__ import annotations

import time
from pathlib import Path

import psutil

OUT = Path(__file__).resolve().parent.parent / "logs" / "cpu_profile_modbus_tool.txt"


def find_main() -> psutil.Process:
    candidates = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
            if "Modbus_Tool.py" in cmd:
                candidates.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not candidates:
        raise SystemExit("Modbus_Tool not found")
    return max(candidates, key=lambda p: p.memory_info().rss)


def main() -> None:
    # Wait for auto-start countdown (~30s) + warmup
    print("Waiting 40s for GUI auto-start + collector warmup...")
    for i in range(40):
        time.sleep(1)
        if (i + 1) % 10 == 0:
            print(f"  ... {i + 1}s")

    main_proc = find_main()
    p = psutil.Process(main_proc.pid)
    # Prime cpu_percent
    p.cpu_percent(interval=None)
    time.sleep(1.0)

    lines = []
    rows = []
    t0 = time.time()
    samples = 24  # ~2 min at 5s
    print(f"Sampling PID={main_proc.pid} for ~{samples * 5}s ...")
    for _ in range(samples):
        try:
            proc = psutil.Process(main_proc.pid)
            cpu = proc.cpu_percent(interval=1.0)  # 1s window
            mi = proc.memory_info()
            ws = mi.rss / (1024 * 1024)
            thr = proc.num_threads()
            elapsed = int(time.time() - t0)
            line = (
                f"{elapsed:4d}s | pid={main_proc.pid} | "
                f"cpu%={cpu:6.1f} | WS={ws:7.1f} MB | thr={thr:3d}"
            )
            print(line, flush=True)
            lines.append(line)
            rows.append({"sec": elapsed, "cpu": cpu, "ws": ws, "thr": thr})
        except psutil.NoSuchProcess:
            print("Process exited")
            break
        time.sleep(4.0)

    if not rows:
        raise SystemExit("No samples")

    cpus = [r["cpu"] for r in rows]
    wss = [r["ws"] for r in rows]
    summary = [
        "",
        "======== SUMMARY ========",
        f"samples={len(rows)} duration={rows[-1]['sec']}s",
        f"CPU%  min/avg/max = {min(cpus):.1f} / {sum(cpus)/len(cpus):.1f} / {max(cpus):.1f}",
        f"WS MB min/avg/max = {min(wss):.1f} / {sum(wss)/len(wss):.1f} / {max(wss):.1f}",
        f"thr   min/max     = {min(r['thr'] for r in rows)} / {max(r['thr'] for r in rows)}",
        "",
        "Compare (pre-optimization rough, same 0.1s local config):",
        "  previous: cpu% spikes often 15-100, WS ~187-189 MB stable",
        "  note: absolute cpu% depends on core count (psutil = 100% per core)",
    ]
    for s in summary:
        print(s)
        lines.append(s)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
