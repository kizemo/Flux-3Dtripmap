"""把 dist/ 下的多区域产物部署到 aiec.fun 站点的 tripmap/ 子目录。

站点根目录（本机镜像）: E:\\办公文件\\L1网站
站点远程根目录:        <sftp.json>.remotePath（当前 /var/www/wordpress）
凭证:                  E:\\办公文件\\L1网站\\.vscode\\sftp.json（不硬编码、不打印）

远程布局（P3 起）：
  /tripmap/index.html          目录页   <- dist/index.html
  /tripmap/regions.json        目录数据 <- dist/regions.json
  /tripmap/<code>/index.html   各区域   <- dist/<code>/index.html

用法：
  python build/deploy_aiec.py                   # 部署目录页 + regions.json + 全部区域地图
  python build/deploy_aiec.py --index           # 只部署目录页 + regions.json
  python build/deploy_aiec.py --region henan    # 只部署指定区域地图
  python build/deploy_aiec.py --dry             # 只复制到本地站点镜像，不上传
  python build/deploy_aiec.py --list            # 只列出将部署的文件，不写盘不上传

注意：旧直链 https://www.aiec.fun/tripmap/ 上线后变为目录页（首页卡片可直达上海版）；
上海地图移至 https://www.aiec.fun/tripmap/sh/index.html。
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

SFTP_JSON = r"E:\办公文件\L1网站\.vscode\sftp.json"
SITE_LOCAL_ROOT = r"E:\办公文件\L1网站"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(PROJECT_ROOT, "dist")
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


def region_files(code):
    """区域产物全部文件（index.html + data/*.js 等分片），index.html 排最前。"""
    root = os.path.join(DIST, code)
    out = []
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            src = os.path.join(dp, fn)
            rel = os.path.relpath(src, DIST).replace(os.sep, "/")
            out.append((rel, src))
    out.sort(key=lambda x: (0 if x[0] == "%s/index.html" % code else 1, x[0]))
    return out


def collect_files(args):
    """返回 [(相对 tripmap/ 的路径, 本地源绝对路径)]。"""
    index_pair = [("index.html", os.path.join(DIST, "index.html")),
                  ("regions.json", os.path.join(DIST, "regions.json"))]
    code_dirs = sorted(
        d for d in os.listdir(DIST)
        if os.path.isdir(os.path.join(DIST, d)) and os.path.isfile(os.path.join(DIST, d, "index.html"))
    ) if os.path.isdir(DIST) else []
    if args.region:
        if args.region not in code_dirs:
            sys.exit("!! 缺区域产物: dist/%s/index.html（先运行 python shared/build.py %s）" % (args.region, args.region))
        return region_files(args.region)
    if args.index:
        return list(index_pair)
    files = list(index_pair)
    for code in code_dirs:
        files.extend(region_files(code))
    return files


def main():
    ap = argparse.ArgumentParser(description="部署 dist/ 多区域产物到 aiec.fun /tripmap/")
    ap.add_argument("--region", help="只部署指定区域地图（dist/<code>/index.html）")
    ap.add_argument("--index", action="store_true", help="只部署目录页与 regions.json")
    ap.add_argument("--dry", action="store_true", help="只复制到本地站点镜像，不上传")
    ap.add_argument("--list", action="store_true", help="只列出将部署的文件后退出")
    a = ap.parse_args()
    if a.region and a.index:
        sys.exit("--region 与 --index 不能同时使用")

    files = collect_files(a)
    missing = [src for _, src in files if not os.path.isfile(src)]
    if missing:
        sys.exit("!! 缺产物: %s" % "; ".join(missing))

    if a.list:
        for rel, src in files:
            print("待部署: /%s/%s <- dist/%s  (%d bytes)" % (REMOTE_SUBDIR, rel, rel, os.path.getsize(src)))
        return 0

    for rel, src in files:
        local = os.path.join(SITE_LOCAL_ROOT, REMOTE_SUBDIR, rel)
        os.makedirs(os.path.dirname(local), exist_ok=True)
        shutil.copyfile(src, local)
        print("本地已就位: %s  (%d bytes, sha256=%s)" % (local, os.path.getsize(local), sha256_file(local)[:16]))

    if a.dry:
        print("--dry：跳过上传（%d 个文件）" % len(files))
        return 0

    import paramiko
    cfg = json.load(open(SFTP_JSON, encoding="utf-8"))
    remote_root = cfg["remotePath"].rstrip("/")
    transport = paramiko.Transport((cfg["host"], cfg["port"]))
    transport.connect(username=cfg["username"], password=cfg["password"])
    sftp = paramiko.SFTPClient.from_transport(transport)
    base_remote = remote_root + "/" + REMOTE_SUBDIR

    def ensure_dir(remote_dir):
        cur = remote_root
        for part in remote_dir[len(remote_root):].strip("/").split("/"):
            if not part:
                continue
            cur += "/" + part
            try:
                sftp.stat(cur)
            except IOError:
                sftp.mkdir(cur)

    all_ok = True
    for rel, src in files:
        local = os.path.join(SITE_LOCAL_ROOT, REMOTE_SUBDIR, rel)
        local_sha = sha256_file(local)
        local_size = os.path.getsize(local)
        remote_dir = os.path.dirname(base_remote + "/" + rel)
        ensure_dir(remote_dir)
        remote_path = base_remote + "/" + rel
        t0 = time.time()
        sftp.put(local, remote_path, confirm=True)
        cost = time.time() - t0
        st = sftp.stat(remote_path)
        r_sha = remote_sha256(sftp, remote_path)
        ok = (r_sha == local_sha) and (st.st_size == local_size)
        all_ok = all_ok and ok
        print("上传: %s -> %s  用时 %.1fs  远端 %d bytes  sha256 %s / 远端 %s => %s" % (
            rel, remote_path, cost, st.st_size, local_sha[:16], r_sha[:16], "OK" if ok else "FAIL"))

    sftp.close()
    transport.close()
    print("可访问地址: https://www.aiec.fun/%s/（目录页）; 上海版 https://www.aiec.fun/%s/sh/" % (REMOTE_SUBDIR, REMOTE_SUBDIR))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
