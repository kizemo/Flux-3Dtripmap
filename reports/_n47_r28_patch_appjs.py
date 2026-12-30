# -*- coding: utf-8 -*-
"""round28 补丁：区分「定位被用户拒绝」与「定位被站点服务器策略禁用」。

背景：线上根因是源站 nginx 的响应头 `Permissions-Policy: geolocation=(), microphone=(), camera=()`
      在文档层面禁用了定位接口。浏览器此时同样回 code=1，但错误消息是
      "Geolocation has been disabled in this document by permissions policy."，
      与用户点「拒绝」是两回事——旧逻辑一律提示「权限被拒绝，去浏览器设置里改允许」，
      在站点策略禁用的情况下这条指引完全无效（用户已经允许了）。

本补丁：新增 status='policy' 分支 + 独立文案与指引，旧的 denied 路径行为完全不变。

用法：py -3 -X utf8 reports/_n47_r28_patch_appjs.py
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


def main():
    path = os.path.join(ROOT, 'shared', 'app.js')
    norm, eol = load(path)

    # P1 标题常量 + 状态文案
    norm = sub(norm,
               "const GEO_TITLE_DENIED = '定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）';\n",
               "const GEO_TITLE_DENIED = '定位权限被拒绝 · 点击查看如何开启定位权限（看过指引后再点即手动选点）';\n"
               "const GEO_TITLE_POLICY = '定位被网站服务器的策略禁用 · 点击查看如何处理（可手动选点）';\n",
               'P1a 标题常量')

    norm = sub(norm,
               "  denied: '定位权限被拒绝 · 点此查看如何开启定位权限',\n",
               "  denied: '定位权限被拒绝 · 点此查看如何开启定位权限',\n"
               "  policy: '定位被网站服务器的策略禁用（不是你的浏览器设置问题）· 点此查看如何处理',\n",
               'P1b 状态文案')

    # P2 判定与文案函数
    norm = sub(norm,
               "function geoDeniedMessage() {\n"
               "  const k = geoOriginKind();\n"
               "  if (k === 'file' && geoIsChromium())\n"
               "    return '定位权限被拒绝（本地文件方式打开，浏览器不会弹授权框）· 点此查看如何开启定位权限';\n"
               "  if (k === 'insecure')\n"
               "    return '定位权限被拒绝（当前地址不是安全来源，浏览器不会弹授权框）· 点此查看如何开启定位权限';\n"
               "  return '定位权限被拒绝 · 点此查看如何重新允许定位权限';\n"
               "}\n",
               "function geoDeniedMessage() {\n"
               "  const k = geoOriginKind();\n"
               "  if (k === 'file' && geoIsChromium())\n"
               "    return '定位权限被拒绝（本地文件方式打开，浏览器不会弹授权框）· 点此查看如何开启定位权限';\n"
               "  if (k === 'insecure')\n"
               "    return '定位权限被拒绝（当前地址不是安全来源，浏览器不会弹授权框）· 点此查看如何开启定位权限';\n"
               "  return '定位权限被拒绝 · 点此查看如何重新允许定位权限';\n"
               "}\n"
               "/* N47 round28：服务器响应头 Permissions-Policy: geolocation=() 会在「文档层面」禁用定位接口，\n"
               "   浏览器同样回 code=1，但原因与「用户点拒绝」完全不同：浏览器权限已设为允许也无效、也不会弹授权框。\n"
               "   浏览器原始错误消息里会带 permissions policy，据此分流，避免给出无效的「改浏览器权限」指引。 */\n"
               "function geoPolicyBlocked(e) {\n"
               "  const m = ((e && e.message) || '').toLowerCase();\n"
               "  return m.indexOf('permissions policy') >= 0 || m.indexOf('permissions-policy') >= 0;\n"
               "}\n"
               "function geoPolicyBlockedNow() {\n"
               "  return /permissions[\\s-]?policy/i.test((state.geo && state.geo.errMsg) || '');\n"
               "}\n"
               "function geoPolicyMessage() {\n"
               "  return '定位被网站服务器的策略禁用（不是你的浏览器设置问题）· 点此查看如何处理';\n"
               "}\n",
               'P2 判定与文案')

    # P3 指引内容增加 policy 档位
    norm = sub(norm,
               "function geoGuideContent(kind, perm) {\n"
               "  const online = geoOnlineUrl(), local = geoLocalUrl(), setUrl = geoSettingsUrl();\n",
               "function geoGuideContent(kind, perm, policy) {\n"
               "  const online = geoOnlineUrl(), local = geoLocalUrl(), setUrl = geoSettingsUrl();\n"
               "  if (policy) return {\n"
               "    why: '网站服务器在响应头里声明了 Permissions-Policy: geolocation=()，浏览器因此在「文档层面」直接禁用了定位接口：即使你已在浏览器里把本站位置权限设为「允许」，定位依然会被拒绝，也不会弹出授权框。这不是你的浏览器设置问题，改系统定位服务同样无效。',\n"
               "    steps: [\n"
               "      '能联系到网站维护者时，请其把服务器响应头改成 Permissions-Policy: geolocation=(self)（只允许本站同源使用定位）。',\n"
               "      '维护者放开后刷新页面（F5），再点「定位」，浏览器会正常弹出授权框。',\n"
               "      '现在就想用：点「手动选点」，在地图上直接点一下你的位置（坐标只在本机计算与显示，不上传、不留存）。',\n"
               "      '顺手确认浏览器权限：点地址栏左侧图标 →「网站设置」→「位置」→ 允许。'\n"
               "    ],\n"
               "    extra: '诊断：错误码 ' + ((state.geo && state.geo.err) || 0) + '；浏览器原始提示：' + ((state.geo && state.geo.errMsg) || '（无）')\n"
               "  };\n",
               'P3 指引 policy 档位')

    # P4 打开指引时传入 policy，并显示浏览器原始提示
    norm = sub(norm,
               "  const kind = geoOriginKind();\n"
               "  const perm = await geoPermState();\n"
               "  const c = geoGuideContent(kind, perm);\n",
               "  const kind = geoOriginKind();\n"
               "  const perm = await geoPermState();\n"
               "  const c = geoGuideContent(kind, perm, geoPolicyBlockedNow());\n",
               'P4a 指引调用')

    norm = sub(norm,
               "  if (stEl) stEl.textContent = '来源：' + geoOriginLabel(kind) + '　·　浏览器：' + bn + '　·　定位权限：' + geoPermLabel(perm) + (state.geo.err ? '　·　错误码：' + state.geo.err : '');\n",
               "  if (stEl) stEl.textContent = '来源：' + geoOriginLabel(kind) + '　·　浏览器：' + bn + '　·　定位权限：' + geoPermLabel(perm) + (state.geo.err ? '　·　错误码：' + state.geo.err : '') + (state.geo.errMsg ? '　·　浏览器提示：' + state.geo.errMsg : '');\n",
               'P4b 指引状态行')

    # P5 geoFail 记录错误消息
    norm = sub(norm,
               "function geoFail(status, msg, errCode) {\n"
               "  geoReqId++;\n"
               "  state.geo.status = status;\n"
               "  state.geo.lon = null; state.geo.lat = null; state.geo.acc = null; state.geo.ts = 0; state.geo.manual = false; state.geo.src = '';\n"
               "  state.geo.err = errCode || 0;\n"
               "  if (status === 'denied') geoGuideShown = false;   // N47 round27：新的拒绝 ⇒ 下次点击先重新给出获取权限指引\n",
               "function geoFail(status, msg, errCode, errMsg) {\n"
               "  geoReqId++;\n"
               "  state.geo.status = status;\n"
               "  state.geo.lon = null; state.geo.lat = null; state.geo.acc = null; state.geo.ts = 0; state.geo.manual = false; state.geo.src = '';\n"
               "  state.geo.err = errCode || 0;\n"
               "  state.geo.errMsg = errMsg || '';\n"
               "  if (status === 'denied' || status === 'policy') geoGuideShown = false;   // N47 round27/28：新的拒绝 ⇒ 下次点击先重新给出获取权限指引\n",
               'P5 geoFail 错误消息')

    # P6 按钮状态同步
    norm = sub(norm,
               "  const manual = (s === 'denied' || s === 'unavailable' || s === 'timeout');\n",
               "  const manual = (s === 'denied' || s === 'policy' || s === 'unavailable' || s === 'timeout');\n",
               'P6a manual 集合')

    norm = sub(norm,
               "  const needGuide = (s === 'denied' && !geoGuideShown);   // N47 round27：被拒且还没看过指引 ⇒ 按钮仍是「定位」，首次点击弹指引\n",
               "  const needGuide = ((s === 'denied' || s === 'policy') && !geoGuideShown);   // N47 round27/28：被拒或被站点策略禁用且还没看过指引 ⇒ 按钮仍是「定位」，首次点击弹指引\n",
               'P6b needGuide')

    norm = sub(norm,
               "  if (tEl) tEl.classList.toggle('act', s === 'denied');\n",
               "  if (tEl) tEl.classList.toggle('act', s === 'denied' || s === 'policy');\n",
               'P6c toast 高亮')

    norm = sub(norm,
               "  const title = state.geoPicking ? '当前为手动选点：点击地图选择当前位置（按 Esc 取消）'\n"
               "    : needGuide ? GEO_TITLE_DENIED : (manual ? GEO_TITLE_MANUAL : (busy ? '正在定位当前位置…' : GEO_TITLE_DEFAULT));\n",
               "  const title = state.geoPicking ? '当前为手动选点：点击地图选择当前位置（按 Esc 取消）'\n"
               "    : (needGuide ? (s === 'policy' ? GEO_TITLE_POLICY : GEO_TITLE_DENIED)\n"
               "      : (manual ? GEO_TITLE_MANUAL : (busy ? '正在定位当前位置…' : GEO_TITLE_DEFAULT)));\n",
               'P6d 按钮 title')

    # P7 错误分流
    norm = sub(norm,
               "      done = true;\n"
               "      const st = code === 1 ? 'denied' : (code === 3 ? 'timeout' : 'unavailable');\n"
               "      const msg = st === 'denied' ? geoDeniedMessage()\n"
               "        : st === 'timeout' ? GEO_STATUS_TEXT.timeout : GEO_STATUS_TEXT.unavailable;\n"
               "      geoFail(st, msg, code);\n"
               "      if (st === 'denied' && fromUser) setTimeout(() => openGeoPermGuide(), 260);\n",
               "      done = true;\n"
               "      // N47 round28：被服务器响应头 Permissions-Policy 禁用时，浏览器同样回 code=1，\n"
               "      // 但原因与「用户拒绝」不同，必须分流，否则会给出无效的「去浏览器改允许」指引。\n"
               "      const policy = (code === 1) && geoPolicyBlocked(e);\n"
               "      const st = policy ? 'policy' : (code === 1 ? 'denied' : (code === 3 ? 'timeout' : 'unavailable'));\n"
               "      const msg = policy ? geoPolicyMessage()\n"
               "        : st === 'denied' ? geoDeniedMessage()\n"
               "        : st === 'timeout' ? GEO_STATUS_TEXT.timeout : GEO_STATUS_TEXT.unavailable;\n"
               "      geoFail(st, msg, code, (e && e.message) || '');\n"
               "      if ((st === 'denied' || st === 'policy') && fromUser) setTimeout(() => openGeoPermGuide(), 260);\n",
               'P7 错误分流')

    # P8 成功时清掉错误消息
    norm = sub(norm,
               "      state.geo.src = netPhase ? 'net' : 'gps';\n"
               "      state.geo.err = 0;\n",
               "      state.geo.src = netPhase ? 'net' : 'gps';\n"
               "      state.geo.err = 0;\n"
               "      state.geo.errMsg = '';\n",
               'P8 成功清错')

    # P9 按钮点击分流
    norm = sub(norm,
               "      if (s === 'denied' && !geoGuideShown) { openGeoPermGuide(); return; }\n"
               "      if (s === 'denied' || s === 'unavailable' || s === 'timeout') {\n",
               "      if ((s === 'denied' || s === 'policy') && !geoGuideShown) { openGeoPermGuide(); return; }\n"
               "      if (s === 'denied' || s === 'policy' || s === 'unavailable' || s === 'timeout') {\n",
               'P9a 按钮点击')

    norm = sub(norm,
               "  if (toastEl) toastEl.addEventListener('click', () => { if (state.geo.status === 'denied') openGeoPermGuide(); });\n",
               "  if (toastEl) toastEl.addEventListener('click', () => { if (state.geo.status === 'denied' || state.geo.status === 'policy') openGeoPermGuide(); });\n",
               'P9b toast 点击')

    save(path, norm, eol)
    print('已打补丁: %s' % path)
    print('补丁条目(%d): %s' % (len(PATCHED), ', '.join(PATCHED)))
    print('行尾: %s' % ('CRLF' if eol == '\r\n' else 'LF'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
