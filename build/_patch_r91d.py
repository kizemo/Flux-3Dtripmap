# -*- coding: utf-8 -*-
"""r91d 补丁：修复「在 DOM 标签上右键拖动不转水平角」的真 bug。

根因（r91 门禁 verify_iso 唯一 FAIL：right-drag rotates heading）：
  1) `.lbl` 标签层是 pointer-events:auto（app.css），位于 canvas#gl **之上**。
     装饰性标签（山名 / 海拔 / 水系 / 边缘名）没有任何指针处理，于是落在它们身上的
     pointerdown 事件冒泡不到 canvas#gl ⇒ 画布收不到按下 ⇒ 右键拖动不转水平角。
     这与 2026-12-15 的 wheel 兜底是同一个根因（DOM 标签层不该吞地图交互）。
  2) 图钉标签虽然把 pointerdown 转发给了画布，但 `if (e.button !== 0) return;`
     只转发左键 ⇒ 右键落在图钉标签上同样不转（app.js:1510）。

修法：
  · app.css：装饰性标签（.lbl.peakname / .lbl.peak / .lbl.watername / .lbl.edge）改
    pointer-events:none ⇒ 指针直接落到画布，交互恢复。
  · app.js：图钉标签的 pointerdown 转发所有鼠标键（0 / 2），但**只有左键抬手**才算
    「点中标签 ⇒ 选中景点」，右键拖动不会被误判成点击；并补上 contextmenu 拦截
    （画布上早已 preventDefault，标签上原先会弹浏览器原生菜单）。

用法：python build\\_patch_r91d.py   （幂等：已打过则直接退出）
"""
import io
import os
import shutil
import sys

BUILD = os.path.dirname(os.path.abspath(__file__))
APP_JS = os.path.join(BUILD, "app.js")
APP_CSS = os.path.join(BUILD, "app.css")
MARK = "r91d"

JS_OLD = """    d.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      e.preventDefault();
      dragStartLabel = p.spot.id;
      onCanvasPointerDown(e);
    });
    d.addEventListener('click', e => e.stopPropagation());"""

JS_NEW = """    d.addEventListener('pointerdown', e => {
      // 2026-12-18 r91d：原先只转发左键（if (e.button !== 0) return），于是「右键拖动压在
      //   图钉标签上」时画布收不到按下 ⇒ 水平角不转（r91 门禁 verify_iso 判据红）。
      //   现在左键 / 右键都转发给画布；中键（button 1）不参与地图交互。
      if (e.button === 1) return;
      e.preventDefault();
      // 只有「左键抬手」才算点中标签⇒选中该景点；右键拖动是转水平角，不能被误判成点击。
      dragStartLabel = e.button === 0 ? p.spot.id : null;
      onCanvasPointerDown(e);
    });
    // 2026-12-18 r91d：画布上早已 preventDefault 掉 contextmenu，标签上原先没有 ⇒
    //   在图钉标签上右键会弹浏览器原生菜单，与「右键拖动转角」互相打架。
    d.addEventListener('contextmenu', e => e.preventDefault());
    d.addEventListener('click', e => e.stopPropagation());"""

CSS_ANCHOR = "  text-shadow:0 1px 3px rgba(0,0,0,.85)}"
CSS_NEW = CSS_ANCHOR + """

/* 2026-12-18 r91d：装饰性标签（山名 / 海拔 / 水系 / 边缘名）不再吞指针事件。
   根因同 2026-12-15 的 wheel 兜底：DOM 标签层在画布之上，pointerdown 落在标签上时
   事件冒泡不到 canvas#gl ⇒ 「在标签上右键拖动转水平角」整个失效（r91 门禁 verify_iso 判据红）。
   只有图钉标签需要可点（点它＝选中该景点），它自己会把事件转发给画布。 */
.lbl.peakname,.lbl.peak,.lbl.watername,.lbl.edge{pointer-events:none}"""


def read(p):
    return io.open(p, encoding="utf-8").read()


def write(p, s):
    io.open(p, "w", encoding="utf-8").write(s)


def main():
    js = read(APP_JS)
    css = read(APP_CSS)
    if MARK in js and MARK in css:
        print("!! 已打过 r91d 补丁，幂等退出")
        return 0
    if js.count(JS_OLD) != 1:
        print("!! app.js 锚点不唯一/不存在，命中 %d 次" % js.count(JS_OLD))
        return 1
    if css.count(CSS_ANCHOR) != 1:
        print("!! app.css 锚点不唯一/不存在，命中 %d 次" % css.count(CSS_ANCHOR))
        return 1

    shutil.copyfile(APP_JS, os.path.join(BUILD, "_app_r91d_backup.js"))
    shutil.copyfile(APP_CSS, os.path.join(BUILD, "_app_r91d_backup.css"))

    write(APP_JS, js.replace(JS_OLD, JS_NEW))
    write(APP_CSS, css.replace(CSS_ANCHOR, CSS_NEW))
    print("OK app.js %d -> %d bytes" % (len(js), len(read(APP_JS))))
    print("OK app.css %d -> %d bytes" % (len(css), len(read(APP_CSS))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
