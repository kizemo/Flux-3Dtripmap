# -*- coding: utf-8 -*-
"""N48 round30 第二轮修正（首轮 13 步门禁里窄屏探针 63/73、10 条 FAIL）。

三类失败，逐条处置：
  ① R2（1280 / 1024）：顶栏内容总宽约 1317px > 视口，原来 overflow:visible
     ⇒ 右侧「来源说明」等按钮直接掉出屏幕（真实产品 bug）。
     修：#topbar base 规则加 overflow-x:auto / overflow-y:hidden，
        宽屏留一条细滚动条作可发现性提示（≤900 段仍是触摸滚动 + 隐藏滚动条）。
  ② R6（宽屏）：判据点取的是整屏 35%/65%，命中的是地图标签 .lbl（属地图内容）
     与左下图层栏 ⇒ 判据本身取错了点。
     修（产品）：图层栏在 ≤1400 自动收起（1400 以下 280px 宽的图层栏会压住地图左中）。
     修（探针）：判定点改为「地图内容区中心（扣掉侧栏与顶栏）」+ 中央 ±12% 五点；
        命中 .lbl / 画布算通过，只有命中 UI 面板才算遮挡。
  ③ R5（窄屏）：量详情抽屉时 CSS 过渡未走完（transform 还在 translateY(20px)）⇒ 量出 1px 高。
     修（探针）：先摘 hidden → 等 450ms → 再量 → 还原 → 再等 150ms。

本脚本幂等：补丁锚点命中不到（已打过）时直接跳过。
行尾：仓库文件为 CRLF，脚本内部统一按 LF 匹配、再按原行尾写回。
"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def patch(path, old, new, tag):
    s = read(path)
    if tag in s:
        print('%s：%s 已打过，跳过' % (path, tag))
        return
    nl = '\r\n' if '\r\n' in s else '\n'
    f = s.replace('\r\n', '\n')
    n = f.count(old)
    assert n == 1, '%s 锚点命中 %d 次（期望 1）' % (path, n)
    f = f.replace(old, new)
    write(path, f.replace('\n', nl))
    print('%s：%s 已应用' % (path, tag))


# ------------------------------------------------------------------ 1. app.css 顶栏
CSS_OLD = """#topbar{position:absolute;top:0;left:0;right:0;height:56px;display:flex;align-items:center;gap:14px;
  padding:0 16px;background:linear-gradient(180deg,rgba(7,15,24,.92),rgba(7,15,24,.35) 70%,transparent);
  z-index:30;pointer-events:none}"""
CSS_NEW = """#topbar{position:absolute;top:0;left:0;right:0;height:56px;display:flex;align-items:center;gap:14px;
  padding:0 16px;background:linear-gradient(180deg,rgba(7,15,24,.92),rgba(7,15,24,.35) 70%,transparent);
  z-index:30;pointer-events:none;
  /* N48 fix2：顶栏内容总宽（约 1317px）超出视口时按横向滚动处理 ——
     原来 overflow:visible，1024/1280 宽时右侧「来源说明」等按钮直接掉出屏幕看不见。
     宽屏留一条细滚动条作可发现性提示；≤900 段仍是触摸滚动 + 隐藏滚动条。 */
  overflow-x:auto;overflow-y:hidden;scrollbar-width:thin;-ms-overflow-style:none}
#topbar::-webkit-scrollbar{height:6px}
#topbar::-webkit-scrollbar-thumb{background:rgba(255,255,255,.18);border-radius:3px}"""
patch(os.path.join('shared', 'app.css'), CSS_OLD, CSS_NEW, 'N48 fix2：顶栏内容总宽')


# ------------------------------------------------------------------ 2. app.js 图层栏阈值
JS_OLD = """  const NARROW_MAX = 900;
  let narrowState = null;
  function syncNarrowLayout(){
    const narrow = window.innerWidth <= NARROW_MAX;
    if(narrow === narrowState) return;              // 同一档位内不重复改状态（不覆盖用户的手动开合）
    narrowState = narrow;
    const lg = document.getElementById('legend');
    if(narrow){
      if(!sidebar.classList.contains('collapsed')){ sidebar.classList.add('collapsed'); sideToggle.textContent = '›'; }
      if(lg && !lg.classList.contains('collapsed')) lg.classList.add('collapsed');
    }else{
      if(sidebar.classList.contains('collapsed')){ sidebar.classList.remove('collapsed'); sideToggle.textContent = '‹'; }
      if(lg && lg.classList.contains('collapsed')) lg.classList.remove('collapsed');
    }
    setTimeout(onResize, 60);                      // 抽屉状态变了 → 画布尺寸要重算
  }"""
JS_NEW = """  const NARROW_MAX = 900;          // 侧栏：≤900 改抽屉并默认收起
  const LEGEND_MAX = 1400;         // 图层栏：≤1400 时 280px 宽的图层栏会压住地图左中，默认收起
  let narrowState = null, legendState = null;
  function syncNarrowLayout(){
    const narrow = window.innerWidth <= NARROW_MAX;
    if(narrow !== narrowState){                    // 同一档位内不重复改状态（不覆盖用户的手动开合）
      narrowState = narrow;
      if(narrow){
        if(!sidebar.classList.contains('collapsed')){ sidebar.classList.add('collapsed'); sideToggle.textContent = '›'; }
      }else{
        if(sidebar.classList.contains('collapsed')){ sidebar.classList.remove('collapsed'); sideToggle.textContent = '‹'; }
      }
      setTimeout(onResize, 60);                    // 抽屉状态变了 → 画布尺寸要重算
    }
    const lg = document.getElementById('legend');
    const legendFolded = window.innerWidth <= LEGEND_MAX;
    if(lg && legendFolded !== legendState){
      legendState = legendFolded;
      const fold = document.getElementById('lgFold');
      if(legendFolded){
        if(!lg.classList.contains('collapsed')) lg.classList.add('collapsed');
        if(fold) fold.textContent = '▾';
      }else{
        if(lg.classList.contains('collapsed')) lg.classList.remove('collapsed');
        if(fold) fold.textContent = '▴';
      }
      setTimeout(onResize, 60);
    }
  }"""
patch(os.path.join('shared', 'app.js'), JS_OLD, JS_NEW, 'LEGEND_MAX = 1400')

print('N48 FIX2 OK')
