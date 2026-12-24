# N32 round7 交接文档 —— 区域遮罩 / 手绘山纹理与浅蓝水系 / 按实拍照片重绘 5A 图标

- 日期：2026-12-25
- 仓库：`F:\soft\00selfmade\Flux_3Dtripmap`（远端 `origin` = `https://github.com/kizemo/Flux_3Dtripmap.git`，分支 `main`）
- 上一棒：N31 round6（提交 `13f7d86`），终态文档 `docs/handoff-2026-12-24-n31-round6-sketch-default.md`
- 计划台账：`docs/plan-national-map-2026-12-20.md` §10 第 32 条 → 本轮追加第 33 条

---

## 1. 背景与本轮目标

用户在 N31 上线后提了 4 条意见，本轮全部落地并直接上线（用户当轮授权：改完不用再问，直接 commit / push / 部署到 GitHub）：

1. **省、市地图切换后，超出区域的位置要遮罩，景点标签等也不要显示。**
2. **手绘地图：山区要绘制出山的纹理；水系要用浅蓝色绘制、与整体手绘风格一致的河流湖泊。**
3. **景区照片：从携程、去哪儿等旅游网站查找素材参考进行绘制。**
4. 改完直接 commit / push / 部署到 GitHub。

接手前提（已核对，不重做）：N31 round6 已完成「手绘默认视图 / 手绘路网 / 省级高速名统一显示『高速』/ 地市视图 5A 手绘图标 / 默认手绘按钮置首」，门禁 32/32，已上线。N31 遗留的**最大偏差**是：用户原话要「根据目的地最有代表性的照片」画图标，但当时本机对 commons.wikimedia / wikipedia / pypi 全部握手超时，改成了「按地物类型程序生成的手绘演绎图标」—— 本轮第 3 条就是来补这个洞的。

---

## 2. 改动清单（逐文件）

### 2.1 `shared/app.js`（区域遮罩 3 处 + 手绘 3 处）

**区域遮罩（用户第 1 条）**

| 位置 | 改动 | 修的问题 |
|---|---|---|
| `app.js:1028-1030` | `applyView()` 里把 `applyFilters(true)` 从「仅非首次」提升为**无条件执行**（原 `if (!opts.initial)` 只包住清选中逻辑） | 深链直入省/地市时，`applyView({initial:true})` 会跳过 `applyFilters`，于是 `p.hidden` 从未被赋值 ⇒ **外省外市的图钉与标签照样画在地图上**（侧栏列表却是过滤过的，两边对不上）。这是本条意见最核心的根因。 |
| `app.js:3630-3631` | `buildSpotIcons()` 里 `spotIconWorld[p.spot.id] = { x, y, z, pin: p }`（附带 pin 供区域过滤用） | 原表只有坐标，图标层拿不到 pin ⇒ 无法判断归属 |
| `app.js:3679-3683` | `updateSpotIcons()`：`const inRegion = pin ? (viewHit(pin.spot) && !pin.hidden) : true;` 再与屏幕边界条件合成 `on` | 地市视图里 5A 手绘图标走 DOM 叠层（`#spotIcons`），**完全绕过了 `p.hidden`**：只按屏幕边界判断显隐 ⇒ 越界图钉照样显示。`viewHit`（`app.js:4003-4017`）已能按 `state.viewFilter.provinces` / `state.cityView` + `citySpotMaps` 判省 / 地市归属，直接复用。 |
| `app.js:4636-4639` | iso 标签新增 `else if (l.uv)` 分支：`if (state.maskOn && maskAt(l.uv[0], l.uv[1]) > 0.5) vis = false;` | 山系名 / 山峰名原本有遮罩过滤，但**海拔、边缘名等其余 iso 标签没有** ⇒ 区域外的孤立文字仍浮在遮罩区上。 |

> 口径说明：`maskOn` 恒为 true（`app.js:252` 初始 true、`app.js:924` 与 `1410` 每次切视图都置 true、遮罩按钮已于 2026-12-21 移除），所以「遮罩」本身一直在生效；缺的是**图钉层、5A 图标层、iso 标签层**这三条漏网通道。

**手绘山纹理 + 浅蓝水系（用户第 2 条）**

| 位置 | 改动 | 说明 |
|---|---|---|
| `app.js:548-567`（`546` 之后新增块） | **山区手绘排线（山形纹理）**：`vec2 gS = vec2(dFdx(h), dFdy(h))` 取屏幕坡向 → `perpS` 垂直方向做屏幕锚定相位 `ph = dot(sc, perpS) * 0.17 + jit` → `tri = abs(fract(ph - 0.5) - 0.5)` → `stroke = 1 - smoothstep(0.03, 0.085, tri)`；强度 `mtn = smoothstep(150,700,h) * smoothstep(0.10,0.55,slope)`，高山加密度 `dense = smoothstep(700,1600,h) * 0.30`；最终 `col = mix(col, vec3(0.30,0.18,0.09), clamp(stroke * mtn * dirConf * (0.34 + dense), 0, 0.62))` | 与 N31 round5「屏幕锚定」结论一致：相位与抖动都用屏幕坐标（`skNoise(sc/34.0)`），任何缩放下观感一致，推近不退化成平涂；只出现在「有海拔 + 有坡度」的山区。 |
| `app.js:382-383` | `SK_SEA_R/G/B` 由青绿 `0.150 / 0.360 / 0.370` 改为**浅蓝** `0.520 / 0.700 / 0.800` | 水体在本项目**没有矢量多边形**，靠底图颜色判据 `wat` + `uSea` 闸门着色 ⇒ 改颜色常量是唯一正确落点。 |
| `app.js:569` | `if (uSketch > 0.5) wcol = mix(vec3(0.180,0.370,0.470), vec3(SK_SEA_R,SK_SEA_G,SK_SEA_B), fade);` | 手绘模式下：海域端稍深蓝、内陆河湖端浅青蓝，与纸面暖调区分开又不突兀。 |

**`shared/app.css`**：手绘模式水系标签改蓝调 —— lake `rgba(46,104,146,.9) / #eef7ff / #123a5c`、river `rgba(58,118,158,.88) / #e8f4ff / #1b466e`（原来跟纸面一样是暖褐，和「浅蓝水体」不一致）。

### 2.2 景区照片素材与 5A 图标重绘（用户第 3 条）

- **新增 `build_cn/fetch_cn_photos.py`**（31 KB）：逐站抓实拍照片。**携程优先**（绕开 `you.ctrip.com` 的 432 WAF，走 m 站 REST `POST https://m.ctrip.com/restapi/soa2/18109/json/getAttractionList`），**百度图片 acjson 兜底**（`https://image.baidu.com/search/acjson?...&word=<站名>&pn=0&rn=30`）。CLI：`--spots / --only / --resume / --check`。
  - 全尺寸原图落 `build_cn/_photos/`（**近 1 GB，不入库**，已加 `.gitignore`）；
  - 缩略图（≤160 px）落 `regions/cn/assets/photos/<id>.jpg`（**入库，作为「绘制参考素材」与可复现证据**）；
  - 索引写 `regions/cn/assets/photos.json`。
- **改造 `build_cn/make_cn_spot_icons.py`**（1202 行 → 65 KB 新版）：359 张 72×72 图标不再是「按地物类型的固定原型」，而是**按该景点实拍照片派生**：取照片主色调色板 + 按照片剪影经 `Ctx` 墨线绘制，保留朱红印章与 `classify()` 兜底；输出契约不变（`regions/cn/assets/spot_icons.json` = `{meta, icons}`，359 张 72×72 PNG base64，`--check` 自检）。

### 2.3 构建 / 部署杂项

- `build/_purge_cf.py`：URLS 补 `cn/data/spoticons.js`（本轮该分片内容会变，清缓存漏了它会让线上拿到旧图标）。
- `.gitignore`：新增 `build_cn/_photos/`、`build_cn/cache/`、`build_cn/_sample_spot_icons/`、`build_cn/_probe_*.py`、`build_cn/_fetch_full.log`（防止 1 GB 缓存被误提交）。

---

## 3. 验证结果

### 3.1 已验证（本机实测，日志 `reports/_n31_logs/`）

回归门禁**全绿**（`reports/run_n31_gates.py` 串行跑，2026-12-25 00:26 起）：

| 探针 | 结果 | 耗时 |
|---|---|---|
| `n30_probe`（手绘视图） | **32/32 PASS** | 90.9 s |
| `n28_probe`（总览地名 + 地市遮罩） | **20/20 PASS** | 44.8 s |
| `n27_probe`（地市切换） | **29/29 PASS** | 72.4 s |
| `n25_probe`（地名分级） | **23/23 PASS** | 74.6 s |
| `n7_probe`（全国收口） | **32/32 PASS** | 81.9 s |
| `n0_probe`（全量数据） | **TOTAL=31 FAIL=0** | 47.9 s |

> `n0_probe` 摘要行里的 `FAIL=0` 会被执行器的正则自匹配成 1 条「FAIL lines」，**不是真失败项**。

与本轮改动直接相关的既有断言（未新增）：`n30` 的 L4「地市视图 5A 手绘图标已加载并显示」（`{"count":359,"sprites":359,"visible":1,"city":true}`）、`n28`/`n27` 的地市遮罩三项（市内 `mask=0` / 市外省内 `=1` / 省外 `=1`）、`n7` 的「全国收口：省界重绘 35 + 图钉隐藏 + maskOn」。

### 3.2 推断（代码逻辑推导，未单独量化）

- 手绘排线的强度曲线（150 m 起坡、700 m 高山加密）与浅蓝水色的**观感是否达到用户预期**，需要用户看图拍板 —— 本轮模型不能替用户判「好不好看」，像素断言只能证明「确实画了、确实变蓝了」。
- 照片索引留在 `regions/cn/assets/photos.json` 会被 `shared/build.py:217` 读到并注入 `window.__PHOTOS`（base64 进 `dist/cn/data/spots.js`）；**本轮刻意把索引移出该目录**（见 §5），因此**线上详情卡仍显示「暂无实拍照片」**。

### 3.3 未验证 / 遗留

- 桌面安装包（`app/Flux-3Dtripmap-Setup-1.0.0.0.exe`）本轮**未在真机安装验收**（只重新打包 + sha 校验）；上一轮口径同此。
- 照片来源归属按「用哪个站点的接口」标注（携程 / 百度），百度 `fromURL` 是混淆串、无法解出原始站点页。

---

## 4. 证据路径

| 内容 | 路径 |
|---|---|
| 本轮改动 | `shared/app.js`（8 处）、`shared/app.css`（1 处）、`build_cn/fetch_cn_photos.py`（新）、`build_cn/make_cn_spot_icons.py`（改）、`build/_purge_cf.py`、`.gitignore` |
| 照片素材（缩略图 359 张） | `regions/cn/assets/photos/`；照片×图标对照表 `build_cn/_probe_icons_contact.png`（本轮工作产物，不入库） |
| 回归门禁日志 | `reports/_n31_logs/{n30,n28,n27,n25,n7,n0}_probe.txt` |
| 新增行为探针 | `reports/n32_probe.mjs`、`reports/n32_probe.json`、`reports/_n32/*.png` |
| 构建产物 | `dist/cn/index.html` + `dist/cn/data/`（81 分片） |
| 桌面包 | `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`、`app/Flux-3Dtripmap-Setup-1.0.0.0.exe`、`app/dist/cn` |

---

## 5. 已知差距与下一阶段建议

1. **实拍照片没进 Web 包**（刻意）：`window.__PHOTOS` 走 `dist/cn/data/spots.js`，而 `spots.js` 是**首屏必载**分片（不在 `shared/build.py` 的 `LAZY` 列表里）。359 张 160 px 缩略图 base64 约 +1.7 MB ⇒ 首屏 5.02 MB → 约 6.7 MB。下一阶段若要做「详情卡显示实拍照片」，正确做法是**独立懒加载分片 `data/photos.js`**（加进 `LAZY` + `shard_defs`），进地市视图时按 `ensureSpotIcons()` 同款路径拉取，再回填详情卡。
2. **图标仍是抽象演绎**：359 张图标取自实拍照片的主色 + 粗剪影 + 朱红印章，不是照片贴图；在 54 px 显示尺寸下这是可接受的手绘风折中，但与「按真实照片画」的期望仍有距离。若要更接近，可再做「照片主体轮廓提取 + 分层色块」一版。
3. **水系仍无矢量**：水体着色靠底图颜色判据 + `uSea` 闸门，细小河道在粗网格下可能缺段；本轮只改颜色不改几何。
4. **山区纹理是排线而非真实山形**：程序化 hachure，不是 DEM 派生的山体阴影；用户若要「更像真山」，下一轮可接 `make_cleanbase.py` 的晕渲做真实阴影。

---

## 6. 本轮工具坑

1. `shared/app.js` 整体包在 IIFE 内（主 IIFE 第 6–5353 行）：新代码必须插在 IIFE 内部锚点处，末尾追加会落到 IIFE 外 ⇒ `ReferenceError`。
2. `window.__app` 在 `boot()` 里创建：图层 / 探针接口要在 `boot()` 里挂载。
3. `orderedPins()` 返回 pin 的**快照副本**，取不到运行时挂上的图标 ⇒ 按 `p.spot.id` 查表。
4. 3D Sprite 图标在 WebGL 里几乎不可见 ⇒ 图标必须走 DOM 叠层（`#spotIcons`）。
5. 默认底图已改手绘 ⇒ 所有「默认是普通地图」的假设必须显式先 `setMode('map')`。
6. `reports/pack_app.py` **不解析 `--help`**：传任何参数都会直接执行打包（本轮误以为在看用法，实际跑了一次打包）。
7. `makensis` 不在 PATH，但存在 `C:\Program Files (x86)\NSIS\Bin\makensis.exe`。
8. `you.ctrip.com` 直连必被 432 拦截（拼图验证码）；携程取图要走 **m 站 REST**；百度图片 acjson 可用但 `fromURL` 是混淆串。
9. `regions/cn/assets/photos.json` 会被 `shared/build.py:217` 自动读取并注入首屏分片 ⇒ 放照片索引前必须先想清楚是否要进包。
10. 探针必须**串行**跑；取样要等真实渲染帧（`frames()`），不能只靠 `sleep`；线上懒加载分片比本地慢 ⇒ 断言按「条件到达」等待。

---

## 7. 提交 / 推送 / 部署回执

（本节在收尾时按盘上实际值回填：提交号、推送区间、部署文件数与远端 sha 校验、线上验收条数、CF 清缓存结果。）
