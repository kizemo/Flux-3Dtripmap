#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""r91 线上回读差异定位：把线上 HTML 与本地 SH_tripmap.html 做首差定位，输出被服务器改写的内容。"""
import hashlib
import os
import sys
import time
import urllib.request

LOCAL = r"G:\SH_tripmap\SH_tripmap.html"
OUT_TXT = r"G:\SH_tripmap\build\_r91_online_diff.txt"
OUT_HTML = r"G:\SH_tripmap\build\_online_r91.html"
URL = "https://www.aiec.fun/tripmap/"


def fetch():
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(URL, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0 Safari/537.36",
                "Accept-Encoding": "identity",
                "Cache-Control": "no-cache",
            })
            with urllib.request.urlopen(req, timeout=300) as r:
                buf = bytearray()
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    buf.extend(chunk)
            return bytes(buf), r.headers.get("Content-Encoding", "")
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"[attempt {attempt+1}] fetch failed: {e}", flush=True)
            time.sleep(15)
    raise last


def main():
    local = open(LOCAL, "rb").read()
    online, enc = fetch()
    open(OUT_HTML, "wb").write(online)

    L = []
    L.append(f"URL={URL}")
    L.append(f"Content-Encoding header = {enc!r}")
    L.append(f"local  bytes={len(local)} sha256={hashlib.sha256(local).hexdigest()}")
    L.append(f"online bytes={len(online)} sha256={hashlib.sha256(online).hexdigest()}")
    L.append(f"delta bytes = {len(online) - len(local)}")

    n = min(len(local), len(online))
    i = 0
    while i < n and local[i] == online[i]:
        i += 1
    L.append(f"first byte divergence at offset = {i} (of local {len(local)} / online {len(online)})")
    if i >= n:
        L.append("one is a strict prefix of the other (tail-only difference).")
    lo = max(0, i - 300)
    L.append("")
    L.append("=== LOCAL context [-300,+300] ===")
    L.append(local[lo:i + 300].decode("utf-8", "replace"))
    L.append("")
    L.append("=== ONLINE context [-300,+900] ===")
    L.append(online[lo:min(len(online), i + 900)].decode("utf-8", "replace"))
    L.append("")
    L.append("=== ONLINE tail (last 1200 chars) ===")
    L.append(online[-1200:].decode("utf-8", "replace"))
    L.append("")
    L.append("=== LOCAL tail (last 1200 chars) ===")
    L.append(local[-1200:].decode("utf-8", "replace"))

    txt = "\n".join(L)
    open(OUT_TXT, "w", encoding="utf-8").write(txt)
    print(txt[:6000])
    print(f"\n[written] {OUT_TXT}")


if __name__ == "__main__":
    sys.exit(main())
