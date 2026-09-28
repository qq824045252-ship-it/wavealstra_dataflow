#!/usr/bin/env python3
"""Live HTTP e2e probe: FastAPI + Vite /api proxy."""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from urllib.parse import quote

API = "http://127.0.0.1:8000"
FE = "http://127.0.0.1:5777"


def get(url: str, timeout: float = 20):
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "e2e-probe"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()


def main() -> int:
    results: list[tuple[bool, str, object, str]] = []

    def check(name: str, url: str, ok) -> None:
        status, body = get(url)
        text = (
            body.decode("utf-8", errors="replace")
            if isinstance(body, (bytes, bytearray))
            else str(body)
        )
        detail = ""
        passed = False
        data = None
        if status is None:
            detail = text[:200]
        else:
            try:
                data = (
                    json.loads(text)
                    if text.strip()[:1] in "[{"
                    else text
                )
            except Exception:
                data = text
            try:
                passed = bool(ok(status, data))
            except Exception as ex:
                detail = f"ok_fn: {ex}"
            if not detail:
                if isinstance(data, list):
                    detail = f"list n={len(data)}"
                elif isinstance(data, dict):
                    detail = f"keys={list(data.keys())[:10]}"
                else:
                    detail = str(data)[:100].replace("\n", " ")
        results.append((passed, name, status, detail))
        print(f"[{'PASS' if passed else 'FAIL'}] {name}  status={status}  {detail}")

    check(
        "API server-info",
        f"{API}/api/server-info",
        lambda s, d: s == 200 and isinstance(d, dict),
    )
    check(
        "API production/lines",
        f"{API}/api/production/lines?format=json",
        lambda s, d: s == 200 and isinstance(d, list) and len(d) >= 1,
    )
    check(
        "API production/tables",
        f"{API}/api/production/tables?format=json",
        lambda s, d: s == 200,
    )
    check(
        "API db/status",
        f"{API}/api/db/status",
        lambda s, d: s == 200,
    )

    st, body = get(f"{API}/api/production/lines?format=json")
    lines = json.loads(body.decode()) if st == 200 else []

    data_ok = 0
    cols_ok = 0
    thr_ok = 0
    for line in lines:
        name = line.get("line_name") or ""
        sub = line.get("sub_table") or ""
        qn = quote(str(name), safe="")
        st_d, body_d = get(
            f"{API}/api/production/data?sub_table={qn}&limit=5&format=json"
        )
        ok_d = st_d == 200
        if ok_d:
            data_ok += 1
            try:
                payload = json.loads(body_d.decode())
                rows = (
                    payload
                    if isinstance(payload, list)
                    else payload.get("data")
                    or payload.get("rows")
                    or []
                )
                n = len(rows) if isinstance(rows, list) else "?"
            except Exception:
                n = "?"
        else:
            n = body_d[:80]
        print(
            f"[{'PASS' if ok_d else 'FAIL'}] data {name}  status={st_d}  rows={n}"
        )
        results.append((ok_d, f"data {name}", st_d, f"rows={n}"))

        st_c, body_c = get(
            f"{API}/api/production/columns?sub_table={qn}&format=json"
        )
        ok_c = st_c == 200
        if ok_c:
            cols_ok += 1
            try:
                payload = json.loads(body_c.decode())
                cols = (
                    payload.get("columns")
                    if isinstance(payload, dict)
                    else payload
                )
                nc = len(cols) if isinstance(cols, list) else "?"
            except Exception:
                nc = "?"
        else:
            nc = "?"
        print(
            f"[{'PASS' if ok_c else 'FAIL'}] columns {name}  status={st_c}  n={nc}"
        )
        results.append((ok_c, f"columns {name}", st_c, f"n={nc}"))

        st_t, _ = get(f"{API}/api/threshold/config/{sub}")
        ok_t = st_t in (200, 404)
        if st_t == 200:
            thr_ok += 1
        print(
            f"[{'PASS' if ok_t else 'FAIL'}] threshold {sub}  status={st_t}"
        )
        results.append((ok_t, f"threshold {sub}", st_t, ""))

    # sample first line fields
    if lines:
        name = lines[0]["line_name"]
        st_s, body_s = get(
            f"{API}/api/production/data?sub_table={quote(name, safe='')}&limit=1&format=json"
        )
        if st_s == 200:
            payload = json.loads(body_s.decode())
            rows = (
                payload
                if isinstance(payload, list)
                else payload.get("data") or []
            )
            if rows:
                row = rows[0]
                print(f"[INFO] sample {name} keys: {list(row.keys())[:15]}")
                for k in (
                    "日期时间",
                    "批号",
                    "包装重量(kg)",
                    "合计重量(kg)",
                    "ts",
                    "batch_id",
                ):
                    if k in row:
                        print(f"       {k}={row[k]!r}"[:100])

    check("FE /", f"{FE}/", lambda s, d: s == 200)
    check("FE /src/main.ts", f"{FE}/src/main.ts", lambda s, d: s == 200)
    check(
        "FE proxy /api/production/lines",
        f"{FE}/api/production/lines?format=json",
        lambda s, d: s == 200 and isinstance(d, list) and len(d) >= 1,
    )
    check(
        "FE proxy data CP5-1#",
        f"{FE}/api/production/data?sub_table=CP5-1%23&limit=3&format=json",
        lambda s, d: s == 200,
    )
    check(
        "FE proxy columns CP5-1#",
        f"{FE}/api/production/columns?sub_table=CP5-1%23&format=json",
        lambda s, d: s == 200,
    )

    # optional alerts
    for path in ("/api/alerts/stats", "/api/alerts/today", "/api/alerts"):
        st_a, _ = get(f"{API}{path}")
        ok_a = st_a in (200, 401, 403, 404, 422)
        print(f"[{'PASS' if ok_a else 'FAIL'}] {path}  status={st_a}")
        results.append((ok_a, path, st_a, ""))

    print("---")
    n_pass = sum(1 for p, _, _, _ in results if p)
    n_fail = sum(1 for p, _, _, _ in results if not p)
    print(
        f"SUMMARY pass={n_pass} fail={n_fail} total={len(results)} "
        f"lines={len(lines)} data_ok={data_ok}/{len(lines)} "
        f"cols_ok={cols_ok}/{len(lines)} thr_200={thr_ok}/{len(lines)}"
    )
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
