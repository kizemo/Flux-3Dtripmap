"""把 dist/sh/index.html 部署到 aiec.fun 站点的 tripmap/ 子目录。

站点根目录（本机）: E:\\办公文件\\L1网站
站点远程根目录:     <sftp.json>.remotePath （当前 /var/www/wordpress）
凭证:               E:\\办公文件\\L1网站\\.vscode\\sftp.json（不硬编码、不打印）

流程：
  1. 复制 dist/sh/index.html -> <站点根>\\tripmap\\index.html（本地与远程保持相同相对路径）
  2. SFTP 建远程目录 /var/www/wordpress/tripmap 并上传 index.html
  3. 远端回读 sha256 与本地比对，不一致则 exit 1

用法：
  python build/deploy_aiec.py            # 正常部署
  python build/deploy_aiec.py --dry      # 只复制本地文件，不上传
"""
import hashlib
import json
import os
import shutil
import sys
import time

import paramiko

SFTP_JSON = r"E:\办公文件\L1网站\.vscode\sftp.json"
SITE_LOCAL_ROOT = r"E:\办公文件\L1网站"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_HTML = os.path.join(PROJECT_ROOT, "dist/sh/index.html")
REMOTE_SUBDIR = "tripmap"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def remote_sha256(sftp, remote_path):
    h = hashlib.sha256()
    with sftp.open(remote_path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main():
    dry = "--dry" in sys.argv
    if not os.path.exists(SRC_HTML):
        print("!! 缺产物:", SRC_HTML, "（先跑 python build\\build_html.py）")
        return 1

    cfg = json.load(open(SFTP_JSON, encoding="utf-8"))
    remote_root = cfg["remotePath"].rstrip("/")

    local_dir = os.path.join(SITE_LOCAL_ROOT, REMOTE_SUBDIR)
    os.makedirs(local_dir, exist_ok=True)
    dst = os.path.join(local_dir, "index.html")
    shutil.copyfile(SRC_HTML, dst)
    local_sha = sha256_file(dst)
    local_size = os.path.getsize(dst)
    print("本地已就位: %s  (%d bytes, sha256=%s)" % (dst, local_size, local_sha[:16]))

    if dry:
        print("--dry：跳过上传")
        return 0

    transport = paramiko.Transport((cfg["host"], cfg["port"]))
    transport.connect(username=cfg["username"], password=cfg["password"])
    sftp = paramiko.SFTPClient.from_transport(transport)

    cur = remote_root
    for part in REMOTE_SUBDIR.split("/"):
        cur += "/" + part
        try:
            sftp.stat(cur)
        except IOError:
            sftp.mkdir(cur)
    remote_path = cur + "/index.html"

    t0 = time.time()
    sftp.put(dst, remote_path, confirm=True)
    cost = time.time() - t0

    st = sftp.stat(remote_path)
    r_sha = remote_sha256(sftp, remote_path)
    ok = (r_sha == local_sha) and (st.st_size == local_size)
    print("上传: %s -> %s  用时 %.1fs  远端 %d bytes" % (os.path.basename(dst), remote_path, cost, st.st_size))
    print("sha256 本地 %s / 远端 %s  => %s" % (local_sha[:16], r_sha[:16], "OK" if ok else "FAIL"))
    print("可访问地址: https://www.aiec.fun/%s/" % REMOTE_SUBDIR)

    sftp.close()
    transport.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
