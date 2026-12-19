# -*- coding: utf-8 -*-
"""P3 多区域部署线上回读：逐 URL 拉取并与本地 dist/ 产物比对 sha256。

· 分块流式读取 + 300s 超时 + 重试 3 次
· HTML 剔除服务器注入（Jetpack EditURI link + Cloudflare beacon）后再比 sha256
· regions.json 为静态 JSON，直接比原始字节

用法: python build/online_check_p3.py
退出码: 0 全部一致; 1 有内容不一致; 2 有回读失败
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(ROOT, "build", "logs", "online_check_p3.json")
TIMEOUT = 300
RETRIES = 3

TARGETS = [
    ("https://www.aiec.fun/tripmap/", "index.html", True),
    ("https://www.aiec.fun/tripmap/index.html", "index.html", True),
    ("https://www.aiec.fun/tripmap/regions.json", "regions.json", False),
    ("https://www.aiec.fun/tripmap/sh/", os.path.join("sh", "index.html"), True),
    ("https://www.aiec.fun/tripmap/sh/index.html", os.path.join("sh", "index.html"), True),
    ("https://www.aiec.fun/tripmap/henan/", os.path.join("henan", "index.html"), True),
    ("https://www.aiec.fun/tripmap/henan/index.html", os.path.join("henan", "index.html"), True),
]
INJECTIONS = [
    rb'<link rel="EditURI"[^>]*/>',
    rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\r?\n?',
]


def fetch(url):
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 p3-online-check",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            })
            chunks = []
            h = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                status = getattr(r, "status", 200)
                final_url = r.geturl()
                while True:
                    c = r.read(1 << 20)
                    if not c:
                        break
                    h.update(c)
                    chunks.append(c)
            return b"".join(chunks), status, final_url, h.hexdigest()
        except Exception as e:  # noqa: BLE001
            last = e
            print("  attempt %d/%d failed: %s %s" % (attempt, RETRIES, type(e).__name__, str(e)[:160]), flush=True)
            if attempt < RETRIES:
                time.sleep(10)
    raise last


def strip_injections(b):
    hits = {}
    out = b
    for pat in INJECTIONS:
        out, n = re.subn(pat, b"", out)
        hits[pat.decode("utf-8", "replace")[:36]] = n
    return out, hits


def main():
    results = []
    failed_fetch = 0
    mismatched = 0
    for url, rel, is_html in TARGETS:
        local_path = os.path.join(DIST, rel)
        with open(local_path, "rb") as f:
            local_b = f.read()
        lsha = hashlib.sha256(local_b).hexdigest()
        print("== %s  <- dist/%s (%d bytes)" % (url, rel, len(local_b)), flush=True)
        try:
            b, status, final_url, osha = fetch(url)
        except Exception as e:  # noqa: BLE001
            failed_fetch += 1
            results.append({"url": url, "local": rel, "ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:200])})
            print("  [FETCH FAILED] %s %s" % (type(e).__name__, str(e)[:160]), flush=True)
            continue
        stripped, hits = strip_injections(b) if is_html else (b, {})
        ssha = hashlib.sha256(stripped).hexdigest()
        match = (ssha == lsha)
        if not match:
            mismatched += 1
            n = min(len(stripped), len(local_b))
            diff_at = next((i for i in range(n) if stripped[i] != local_b[i]), n)
        else:
            diff_at = None
        print("  status=%s final=%s online=%d bytes (delta=%+d) stripped=%d  injection_hits=%s" % (
            status, final_url, len(b), len(b) - len(local_b), len(stripped), hits), flush=True)
        print("  %s local_sha=%s online_raw_sha=%s online_stripped_sha=%s" % (
            "[PASS]" if match else "[FAIL]", lsha[:16], osha[:16], ssha[:16]), flush=True)
        if not match:
            print("  diff_at=%d (stripped %d vs local %d)" % (diff_at, len(stripped), len(local_b)), flush=True)
        results.append({
            "url": url, "local": rel, "ok": match, "status": status, "final_url": final_url,
            "local_bytes": len(local_b), "online_bytes": len(b), "stripped_bytes": len(stripped),
            "delta": len(b) - len(local_b), "local_sha256": lsha, "online_raw_sha256": osha,
            "online_stripped_sha256": ssha, "injection_hits": hits, "diff_at": diff_at,
        })
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    ok_all = (not failed_fetch) and (not mismatched)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"ok": ok_all, "results": results}, f, ensure_ascii=False, indent=2)
    print("SUMMARY", "PASS" if ok_all else "FAIL", "targets=%d mismatched=%d fetch_failed=%d -> %s" % (
        len(TARGETS), mismatched, failed_fetch, OUT), flush=True)
    if failed_fetch:
        return 2
    return 0 if not mismatched else 1


if __name__ == "__main__":
    sys.exit(main())
