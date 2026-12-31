# -*- coding: utf-8 -*-
"""N48 round30：窄屏 / 手机端排版修复（控制栏与景点信息栏不再遮挡地图）。

根因（shared/app.css 现状）：
  ① #topbar 单行 flex（不换行、不滚动）—— 按钮总宽远超窄屏，溢���屏幕外；
  ② #detail 固定 352px 钉在右上 —— 窄屏直接压住地图；
  ③ #legend 钉在左下 —— 与导览条 / 详情面板打架；
  ④ 唯一的断点只有 @media (max-width:980px)，980px 以下与手机端完全没有布局规则。

改法：分级断点 1180 / 980 / 900 / 640 / 420，每档各自安排
  「顶栏怎么排（滚动不换行）· 面板贴哪边（侧栏抽屉 / 详情底部抽屉）· 地图留多少」；
  另加 JS 一处：窄屏进入时侧栏与图层栏默认收起（app.js syncNarrowLayout），
  切回宽屏自动恢复 —— 这是「不挡地图」的关键。

本脚本幂等：带锚点校验，重复执行不会重复插入。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(path, s):
    with io.open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def nl_of(s):
    return '\r\n' if '\r\n' in s else '\n'


# ------------------------------------------------------------------ 1. app.css
CSS = """
/* ================= N48：窄屏 / 手机端排版（控制栏与详情面板不再压住地图） =================
   ① #topbar 原本是单行 flex（不换行、不滚动），1600 宽就排满，窄屏时按钮整串掉出屏幕；
   ② #detail 固定 352px 钉在右上，窄屏直接压住地图；
   ③ #legend 钉在左下，与底部导览条 / 详情面板互相打架；
   ④ 全文件只有 @media (max-width:980px) 一个断点，980px 以下与手机端没有任何布局规则。
   改法：分级断点 1180 / 980 / 900 / 640 / 420 —— 顶栏改单行横向滚动（按钮不丢），
   侧栏改覆盖式抽屉，详情面板改底部抽屉，图层栏贴左上并默认只留标题条。 */
/* 合规说明条：宽屏显示完整长句，窄屏换成短句（长句在 390px 屏上必然溢出） */
.mn-short{display:none}
@media (max-width:1180px){
  #sidebar{width:300px}
  #sideToggle{left:312px}
  #detail{width:318px}
  #legend{left:314px;max-width:236px}
  #sidebar.collapsed ~ #legend{left:14px}
}
@media (max-width:980px){
  #sidebar{width:280px}
  #sideToggle{left:292px}
  #detail{width:300px}
  #legend{max-width:220px;left:294px}
  #sidebar.collapsed ~ #legend{left:14px}
}
@media (max-width:900px){
  /* 顶栏：单行横向滚动，按钮不再掉出屏幕（原来 flex 不换行） */
  #topbar{height:52px;gap:8px;padding:0 10px;overflow-x:auto;overflow-y:hidden;
    scrollbar-width:none;-ms-overflow-style:none;-webkit-overflow-scrolling:touch}
  #topbar::-webkit-scrollbar{display:none}
  #topbar>*{flex:0 0 auto}
  .brand{margin-right:0}
  .brand b{font-size:14px}
  .brand span{display:none}
  .tbtn{padding:6px 10px;font-size:12px}
  .sep{display:none}
  /* 侧栏：覆盖式抽屉（不挤压地图）；窄屏默认收起，由 app.js syncNarrowLayout 负责 */
  #sidebar{width:min(78vw,300px);background:var(--panel2);border-right:1px solid var(--line2)}
  #sideToggle{left:8px;top:60px}
  #sidebar.collapsed ~ #sideToggle{left:8px}
  /* 详情面板：改成底部抽屉，上半屏留给地图 */
  #detail{top:auto;left:0;right:0;bottom:0;width:auto;max-height:52vh;
    border-radius:14px 14px 0 0;border-bottom:none}
  #detail.hidden{transform:translateY(20px)}
  /* 图层栏：贴左上角，展开时限高 38vh，不挡地图中央 */
  #legend{left:44px;top:60px;bottom:auto;max-width:min(48vw,240px);max-height:38vh}
  #sidebar.collapsed ~ #legend{left:44px}
  /* 南海插图：缩到右上角 */
  #southSeaInset{width:92px;height:117px;right:8px;top:60px;bottom:auto}
  /* 导览条：收窄 */
  #tourbar{bottom:10px;gap:6px;padding:6px 10px}
  #prog{width:92px}
  #tourNow{min-width:86px;font-size:11px}
  /* 定位提示：挪到顶部，避开底部抽屉 */
  #geoToast{bottom:auto;top:62px;max-width:calc(100vw - 24px);white-space:normal;text-align:center;line-height:1.45}
  #geoToast.act{max-width:calc(100vw - 24px)}
  #geoOut{top:56px;max-width:calc(100vw - 24px);white-space:normal;text-align:center}
  /* 合规说明条：换短句并靠左，不再一条长 nowrap 顶出屏幕 */
  #mapNote{left:8px;right:auto;bottom:4px;max-width:calc(100vw - 16px);white-space:normal}
  .mn-long{display:none}
  .mn-short{display:inline}
  /* 弹窗：窄屏收边距 */
  #geoPermDlg{padding:10px!important}
  #geoPermCard{max-height:92vh!important}
  #about{padding:10px!important}
}
@media (max-width:640px){
  #topbar{height:48px}
  .brand b{font-size:13px}
  #detail{max-height:58vh}
  #tourbar{bottom:8px;padding:5px 9px;gap:5px}
  #tourNow{display:none}
  #prog{width:62px}
  #legend{max-width:min(56vw,220px);max-height:32vh}
  #southSeaInset{width:74px;height:94px}
  #mapNote{bottom:50px;font-size:9.5px}
  #geoToast{top:56px}
}
@media (max-width:420px){
  #detail{max-height:62vh}
  #legend{max-width:60vw}
  #southSeaInset{width:64px;height:82px}
  #tourbar{gap:4px;padding:5px 7px}
  .tbtn{padding:5px 8px;font-size:11.5px}
  #prog{display:none}
}
"""

css_path = os.path.join(ROOT, 'shared', 'app.css')
css = read(css_path)
if 'N48：窄屏 / 手机端排版' in css:
    print('app.css 已含 N48 段，跳过')
else:
    nl = nl_of(css)
    block = CSS.replace('\n', nl)
    if not css.endswith(('\n', '\r')):
        css += nl
    css += block
    write(css_path, css)
    print('app.css N48 段已追加（换行符 %s）' % ('CRLF' if nl == '\r\n' else 'LF'))

# ------------------------------------------------------------ 2. index_template
tpl_path = os.path.join(ROOT, 'shared', 'index_template.html')
tpl = read(tpl_path)
OLD_NOTE = ('<div id="mapNote" title="点击查看地图内容说明与数据来源">地图示意图（非测绘地图）'
            '· 个人旅行规划参考 · 定位仅在本机计算与显示，不上传、不留存 · 点击查看来源与免责说明</div>')
NEW_NOTE = ('<div id="mapNote" title="点击查看地图内容说明与数据来源">'
            '<span class="mn-long">地图示意图（非测绘地图）· 个人旅行规划参考 · '
            '定位仅在本机计算与显示，不上传、不留存 · 点击查看来源与免责说明</span>'
            '<span class="mn-short">示意地图 · 非测绘成果 · 点击看来源</span></div>')
if 'class="mn-short"' in tpl:
    print('index_template.html 已含 N48 短说明，跳过')
else:
    assert OLD_NOTE in tpl, 'mapNote 锚点未命中'
    tpl = tpl.replace(OLD_NOTE, NEW_NOTE)
    write(tpl_path, tpl)
    print('index_template.html mapNote 长/短说明已改写')

# --------------------------------------------------------------------- 3. app.js
js_path = os.path.join(ROOT, 'shared', 'app.js')
js = read(js_path)
ANCHOR = "  window.addEventListener('resize', onResize);"
JS_NEW = """  /* N48：窄屏 / 手机端排版 —— 侧栏与图层栏在窄屏默认收起（不挡地图），切回宽屏自动恢复。
     CSS 侧断点在 shared/app.css 的 N48 段（1180 / 980 / 900 / 640 / 420）。 */
  const NARROW_MAX = 900;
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
  }
  syncNarrowLayout();
  window.addEventListener('resize', syncNarrowLayout);
"""
if 'syncNarrowLayout' in js:
    print('app.js 已含 syncNarrowLayout，跳过')
else:
    assert js.count(ANCHOR) == 1, 'resize 锚点命中数异常：%d' % js.count(ANCHOR)
    nl = nl_of(js)
    js = js.replace(ANCHOR, JS_NEW.replace('\n', nl).rstrip('\r\n') + nl + ANCHOR)
    write(js_path, js)
    print('app.js syncNarrowLayout 已插入')

print('N48 RESPONSIVE PATCH OK')
