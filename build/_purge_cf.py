# 一次性工具：清 Cloudflare 上 tripmap 这一条的边缘缓存（凭据从站点既有脚本运行时读取，不落盘到本仓库）
import json
import re
import urllib.request

SRC = r"E:\办公文件\L1网站\.claude\purge_all.py"
URLS = [
    "https://www.aiec.fun/tripmap/",
    "https://www.aiec.fun/tripmap/index.html",
    "https://www.aiec.fun/tripmap/regions.json",
    "https://www.aiec.fun/tripmap/sh/",
    "https://www.aiec.fun/tripmap/sh/index.html",
    "https://www.aiec.fun/tripmap/henan/",
    "https://www.aiec.fun/tripmap/henan/index.html",
    "https://www.aiec.fun/tripmap/cn/",
    "https://www.aiec.fun/tripmap/cn/index.html",
    "https://www.aiec.fun/tripmap/cn/data/spots.js",
    "https://www.aiec.fun/tripmap/cn/data/spoticons.js",
    "https://www.aiec.fun/tripmap/cn/data/city_henan.js",
]

txt = open(SRC, encoding="utf-8", errors="ignore").read()
key = re.search(r"CF_API_KEY\s*=\s*['\"]([^'\"]+)", txt).group(1)
zone = re.search(r"CF_ZONE_ID\s*=\s*['\"]([^'\"]+)", txt).group(1)
email = re.search(r"CF_EMAIL\s*=\s*['\"]([^'\"]+)", txt).group(1)

body = json.dumps({"files": URLS}).encode()
req = urllib.request.Request(
    f"https://api.cloudflare.com/client/v4/zones/{zone}/purge_cache",
    data=body,
    headers={"X-Auth-Key": key, "X-Auth-Email": email, "Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read().decode("utf-8"))
    print("PURGE_SUCCESS=", out.get("success"), "ERRORS=", out.get("errors"))
except Exception as e:  # noqa: BLE001
    print("PURGE_FAILED=", type(e).__name__, str(e)[:200])
