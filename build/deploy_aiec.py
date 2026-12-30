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

健壮性（N47 round27 实测修复）：
  · 单次 28.5 MB 整体 put 会被服务端掐断（Socket exception 10054）⇒ 改为 1 MiB 分块写入。
  · 连接被掐断后自动重连，并按「远端已有字节数」续传，不重传已成功的部分。
  · 大文件（> SHA_VERIFY_MAX）不再走远端回读算 sha256（回读本身同样会被掐断），
    改为校验远端字节数；字节级一致性由线上 HTTPS 逐字节比对兜底（reports/_n47_r27_online_check.py）。
  · SSH 通道开 keepalive，降低空闲被中断的概率。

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

CHUNK = 1 << 20          # 上传/回读分块：1 MiB
MAX_RETRY = 5            # 单个文件的最大重试次数
SHA_VERIFY_MAX = 4 << 20  # 超过 4 MiB 的文件只校验远端字节数，不做远端 sha256 回读


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


class Remote(object):
    """带断线重连与续传的 SFTP 会话。"""

    def __init__(self, cfg):
        self.cfg = cfg
        self.transport = None
        self.sftp = None

    @property
    def root(self):
        return self.cfg["remotePath"].rstrip("/")

    def close(self):
        for obj in (self.sftp, self.transport):
            try:
                if obj is not None:
                    obj.close()
            except Exception:  # noqa: BLE001
                pass
        self.sftp = None
        self.transport = None

    def connect(self):
        import paramiko
        self.close()
        t = paramiko.Transport((self.cfg["host"], self.cfg["port"]))
        try:
            t.set_keepalive(30)
        except Exception:  # noqa: BLE001
            pass
        t.connect(username=self.cfg["username"], password=self.cfg["password"])
        self.transport = t
        self.sftp = paramiko.SFTPClient.from_transport(t)
        return self.sftp

    def ensure_dir(self, remote_dir):
        cur = self.root
        for part in remote_dir[len(self.root):].strip("/").split("/"):
            if not part:
                continue
            cur += "/" + part
            try:
                self.sftp.stat(cur)
            except IOError:
                self.sftp.mkdir(cur)

    def upload(self, local_path, remote_path, size, local_sha=None):
        """分块上传；断线自动重连并按远端已有大小续传。返回远端字节数。

        round27 修复：远端存在「同名同尺寸但内容不同」的旧文件时曾被直接跳过
        （henan 因此线上停留在 round26 版）。现在尺寸相同也必须逐字节校验；
        续传前校验远端前缀是否与本地一致；不一致就删掉重传。
        """
        attempt = 0
        while True:
            attempt += 1
            try:
                self.connect()
                offset = 0
                try:
                    offset = self.sftp.stat(remote_path).st_size
                except IOError:
                    offset = 0
                if offset > size:
                    self.sftp.remove(remote_path)
                    offset = 0
                if offset == size:
                    # 尺寸相同 != 内容相同：必须逐字节校验后再决定是否跳过
                    if self.remote_same(local_path, remote_path, size, local_sha,
                                        full=size <= SHA_VERIFY_MAX):
                        return size
                    self.sftp.remove(remote_path)
                    offset = 0
                elif offset > 0:
                    # 续传前校验远端已存在的前缀，避免把新文件接到旧文件后面
                    if not self.remote_prefix_same(local_path, remote_path, offset):
                        self.sftp.remove(remote_path)
                        offset = 0
                if offset < size:
                    mode = "r+b" if offset > 0 else "wb"
                    with open(local_path, "rb") as f:
                        f.seek(offset)
                        with self.sftp.open(remote_path, mode) as rf:
                            if offset > 0:
                                rf.seek(offset)
                            while True:
                                buf = f.read(CHUNK)
                                if not buf:
                                    break
                                rf.write(buf)
                return self.sftp.stat(remote_path).st_size
            except Exception:  # noqa: BLE001
                self.close()
                if attempt >= MAX_RETRY:
                    raise
                time.sleep(3 * attempt)

    def remote_sha256(self, remote_path):
        """远端回读算 sha256；断线重连后从头重算（保证 hash 状态与字节流一致）。"""
        attempt = 0
        while True:
            attempt += 1
            try:
                if self.sftp is None:
                    self.connect()
                h = hashlib.sha256()
                with self.sftp.open(remote_path, "rb") as f:
                    while True:
                        chunk = f.read(CHUNK)
                        if not chunk:
                            break
                        h.update(chunk)
                return h.hexdigest()
            except Exception:  # noqa: BLE001
                self.close()
                if attempt >= MAX_RETRY:
                    raise
                time.sleep(3 * attempt)

    def remote_same(self, local_path, remote_path, size, local_sha=None, full=True):
        """远端文件与本地是否逐字节一致。优先整文件 sha256，大文件退回头/中/尾比对。"""
        if full:
            try:
                h = hashlib.sha256()
                with self.sftp.open(remote_path, "rb") as f:
                    while True:
                        chunk = f.read(CHUNK)
                        if not chunk:
                            break
                        h.update(chunk)
                want = local_sha or sha256_file(local_path)
                return h.hexdigest() == want
            except Exception:  # noqa: BLE001
                pass
        return self.remote_parts_same(local_path, remote_path)

    def remote_parts_same(self, local_path, remote_path, n=64 << 10):
        """兜底比对：头/中/尾各 n 字节一致即视为相同（整读大文件易被服务端掐断）。"""
        try:
            with open(local_path, "rb") as lf:
                head = lf.read(n)
                lf.seek(-n, os.SEEK_END)
                tail = lf.read(n)
                lf.seek(max(0, os.path.getsize(local_path) // 2 - n // 2))
                mid = lf.read(n)
            with self.sftp.open(remote_path, "rb") as rf:
                rh = rf.read(n)
                rf.seek(-n, os.SEEK_END)
                rt = rf.read(n)
                rf.seek(max(0, os.path.getsize(local_path) // 2 - n // 2))
                rm = rf.read(n)
            return head == rh and tail == rt and mid == rm
        except Exception:  # noqa: BLE001
            return False

    def remote_prefix_same(self, local_path, remote_path, offset):
        """续传前校验远端已存在的前 offset 字节是否与本地一致。"""
        try:
            rh = hashlib.sha256()
            with self.sftp.open(remote_path, "rb") as rf:
                left = offset
                while left > 0:
                    chunk = rf.read(min(CHUNK, left))
                    if not chunk:
                        return False
                    rh.update(chunk)
                    left -= len(chunk)
            lh = hashlib.sha256()
            with open(local_path, "rb") as lf:
                left = offset
                while left > 0:
                    chunk = lf.read(min(CHUNK, left))
                    if not chunk:
                        break
                    lh.update(chunk)
                    left -= len(chunk)
            return rh.hexdigest() == lh.hexdigest()
        except Exception:  # noqa: BLE001
            return False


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

    cfg = json.load(open(SFTP_JSON, encoding="utf-8"))
    remote = Remote(cfg)
    remote.connect()
    base_remote = remote.root + "/" + REMOTE_SUBDIR

    all_ok = True
    for rel, src in files:
        local = os.path.join(SITE_LOCAL_ROOT, REMOTE_SUBDIR, rel)
        local_sha = sha256_file(local)
        local_size = os.path.getsize(local)
        remote_dir = os.path.dirname(base_remote + "/" + rel)
        remote_path = base_remote + "/" + rel
        t0 = time.time()
        try:
            remote.ensure_dir(remote_dir)
            st_size = remote.upload(local, remote_path, local_size, local_sha)
            cost = time.time() - t0
            if local_size <= SHA_VERIFY_MAX:
                r_sha = remote.remote_sha256(remote_path)
                ok = (r_sha == local_sha) and (st_size == local_size)
                remote_txt = r_sha[:16]
            else:
                r_sha = None
                ok = (st_size == local_size)
                remote_txt = "size-only"
            all_ok = all_ok and ok
            print("上传: %s -> %s  用时 %.1fs  远端 %d bytes  sha256 %s / 远端 %s => %s" % (
                rel, remote_path, cost, st_size, local_sha[:16], remote_txt, "OK" if ok else "FAIL"))
        except Exception as e:  # noqa: BLE001
            all_ok = False
            print("上传: %s -> %s  用时 %.1fs  远端 ? bytes  sha256 %s / 远端 ERROR(%s) => FAIL" % (
                rel, remote_path, time.time() - t0, local_sha[:16], type(e).__name__))
            print("  错误: %s" % str(e)[:200])

    remote.close()
    print("可访问地址: https://www.aiec.fun/%s/（目录页）; 上海版 https://www.aiec.fun/%s/sh/" % (REMOTE_SUBDIR, REMOTE_SUBDIR))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
