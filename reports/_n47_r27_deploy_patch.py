# -*- coding: utf-8 -*-
"""round27 补丁：修两处缺陷

1) build/deploy_aiec.py 的续传缺陷：远端存在「同名同尺寸但内容不同」的旧文件时，
   upload() 会因 offset == size 直接跳过写入 ⇒ 线上停留在旧版本（henan 实测如此）。
   修法：尺寸相同也必须逐字节校验；续传前校验远端前缀；不一致就删掉重传。
2) reports/_n47_r27_online_check.py 的 Cloudflare beacon 剥离正则失效
   （integrity="..." 里含双引号，旧正则 [^"]* 遇之即断）⇒ 线上比对误判 FAIL。
   修法：改 DOTALL + .*?</script>，并把自测夹具改成与真实注入同形态。

用法：py -3 -X utf8 reports/_n47_r27_deploy_patch.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCHED = []


def load(path):
    raw = open(path, 'rb').read()
    text = raw.decode('utf-8')
    eol = '\r\n' if '\r\n' in text else '\n'
    return text.replace('\r\n', '\n'), eol


def save(path, norm, eol):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(norm.replace('\n', eol))


def sub(norm, old, new, tag):
    n = norm.count(old)
    if n != 1:
        print('!! %s: 命中 %d 次（应为 1），中止' % (tag, n))
        sys.exit(1)
    PATCHED.append(tag)
    return norm.replace(old, new, 1)


def patch_deploy():
    path = os.path.join(ROOT, 'build', 'deploy_aiec.py')
    norm, eol = load(path)

    norm = sub(norm,
               "    def upload(self, local_path, remote_path, size):\n"
               "        \"\"\"分块上传；断线自动重连并按远端已有大小续传。返回远端字节数。\"\"\"\n",
               "    def upload(self, local_path, remote_path, size, local_sha=None):\n"
               "        \"\"\"分块上传；断线自动重连并按远端已有大小续传。返回远端字节数。\n"
               "\n"
               "        round27 修复：远端存在「同名同尺寸但内容不同」的旧文件时曾被直接跳过\n"
               "        （henan 因此线上停留在 round26 版）。现在尺寸相同也必须逐字节校验；\n"
               "        续传前校验远端前缀是否与本地一致；不一致就删掉重传。\n"
               "        \"\"\"\n",
               'deploy:upload 签名')

    norm = sub(norm,
               "                if offset > size:\n"
               "                    self.sftp.remove(remote_path)\n"
               "                    offset = 0\n"
               "                if offset < size:\n",
               "                if offset > size:\n"
               "                    self.sftp.remove(remote_path)\n"
               "                    offset = 0\n"
               "                if offset == size:\n"
               "                    # 尺寸相同 != 内容相同：必须逐字节校验后再决定是否跳过\n"
               "                    if self.remote_same(local_path, remote_path, size, local_sha,\n"
               "                                        full=size <= SHA_VERIFY_MAX):\n"
               "                        return size\n"
               "                    self.sftp.remove(remote_path)\n"
               "                    offset = 0\n"
               "                elif offset > 0:\n"
               "                    # 续传前校验远端已存在的前缀，避免把新文件接到旧文件后面\n"
               "                    if not self.remote_prefix_same(local_path, remote_path, offset):\n"
               "                        self.sftp.remove(remote_path)\n"
               "                        offset = 0\n"
               "                if offset < size:\n",
               'deploy:upload 内容校验')

    norm = sub(norm,
               "                time.sleep(3 * attempt)\n"
               "\n"
               "\n"
               "def region_files(code):\n",
               "                time.sleep(3 * attempt)\n"
               "\n"
               "    def remote_same(self, local_path, remote_path, size, local_sha=None, full=True):\n"
               "        \"\"\"远端文件与本地是否逐字节一致。优先整文件 sha256，大文件退回头/中/尾比对。\"\"\"\n"
               "        if full:\n"
               "            try:\n"
               "                h = hashlib.sha256()\n"
               "                with self.sftp.open(remote_path, \"rb\") as f:\n"
               "                    while True:\n"
               "                        chunk = f.read(CHUNK)\n"
               "                        if not chunk:\n"
               "                            break\n"
               "                        h.update(chunk)\n"
               "                want = local_sha or sha256_file(local_path)\n"
               "                return h.hexdigest() == want\n"
               "            except Exception:  # noqa: BLE001\n"
               "                pass\n"
               "        return self.remote_parts_same(local_path, remote_path)\n"
               "\n"
               "    def remote_parts_same(self, local_path, remote_path, n=64 << 10):\n"
               "        \"\"\"兜底比对：头/中/尾各 n 字节一致即视为相同（整读大文件易被服务端掐断）。\"\"\"\n"
               "        try:\n"
               "            with open(local_path, \"rb\") as lf:\n"
               "                head = lf.read(n)\n"
               "                lf.seek(-n, os.SEEK_END)\n"
               "                tail = lf.read(n)\n"
               "                lf.seek(max(0, os.path.getsize(local_path) // 2 - n // 2))\n"
               "                mid = lf.read(n)\n"
               "            with self.sftp.open(remote_path, \"rb\") as rf:\n"
               "                rh = rf.read(n)\n"
               "                rf.seek(-n, os.SEEK_END)\n"
               "                rt = rf.read(n)\n"
               "                rf.seek(max(0, os.path.getsize(local_path) // 2 - n // 2))\n"
               "                rm = rf.read(n)\n"
               "            return head == rh and tail == rt and mid == rm\n"
               "        except Exception:  # noqa: BLE001\n"
               "            return False\n"
               "\n"
               "    def remote_prefix_same(self, local_path, remote_path, offset):\n"
               "        \"\"\"续传前校验远端已存在的前 offset 字节是否与本地一致。\"\"\"\n"
               "        try:\n"
               "            rh = hashlib.sha256()\n"
               "            with self.sftp.open(remote_path, \"rb\") as rf:\n"
               "                left = offset\n"
               "                while left > 0:\n"
               "                    chunk = rf.read(min(CHUNK, left))\n"
               "                    if not chunk:\n"
               "                        return False\n"
               "                    rh.update(chunk)\n"
               "                    left -= len(chunk)\n"
               "            lh = hashlib.sha256()\n"
               "            with open(local_path, \"rb\") as lf:\n"
               "                left = offset\n"
               "                while left > 0:\n"
               "                    chunk = lf.read(min(CHUNK, left))\n"
               "                    if not chunk:\n"
               "                        break\n"
               "                    lh.update(chunk)\n"
               "                    left -= len(chunk)\n"
               "            return rh.hexdigest() == lh.hexdigest()\n"
               "        except Exception:  # noqa: BLE001\n"
               "            return False\n"
               "\n"
               "\n"
               "def region_files(code):\n",
               'deploy:新增校验方法')

    norm = sub(norm,
               "            st_size = remote.upload(local, remote_path, local_size)\n",
               "            st_size = remote.upload(local, remote_path, local_size, local_sha)\n",
               'deploy:调用点')

    save(path, norm, eol)
    return path


def patch_check():
    path = os.path.join(ROOT, 'reports', '_n47_r27_online_check.py')
    norm, eol = load(path)

    norm = sub(norm,
               "INJ_CF = re.compile(\n"
               "    rb'<script type=\"module\" src=\"https://static\\.cloudflareinsights\\.com/beacon\\.min\\.js/[^\"]*\"[^\"]*></script>\\n?')\n",
               "INJ_CF = re.compile(\n"
               "    rb'<script type=\"module\" src=\"https://static\\.cloudflareinsights\\.com/beacon\\.min\\.js/[^\"]*\".*?</script>\\r?\\n?',\n"
               "    re.DOTALL)\n",
               'check:beacon 正则')

    norm = sub(norm,
               "FAKE_CF = (b'<script type=\"module\" '\n"
               "           b'src=\"https://static.cloudflareinsights.com/beacon.min.js/v1.2\"></script>\\n')\n",
               "FAKE_CF = (b'<script type=\"module\" '\n"
               "           b'src=\"https://static.cloudflareinsights.com/beacon.min.js/vce7018\" '\n"
               "           b'integrity=\"sha512-UKNk8GbxkABxKcX\" '\n"
               "           b'data-cf-beacon=\\'{\"version\":\"2024.11.0\",\"token\":\"vce7018\"}\\' '\n"
               "           b'crossorigin=\"anonymous\"></script>\\r\\n')\n",
               'check:自测夹具')

    save(path, norm, eol)
    return path


def main():
    p1 = patch_deploy()
    p2 = patch_check()
    print('已打补丁: %s' % p1)
    print('已打补丁: %s' % p2)
    print('补丁条目: %s' % ', '.join(PATCHED))
    return 0


if __name__ == '__main__':
    sys.exit(main())
