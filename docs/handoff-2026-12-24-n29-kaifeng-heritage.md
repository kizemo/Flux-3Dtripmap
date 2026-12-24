# handoff-2026-12-24-n29-kaifeng-heritage.md

## 1. 本轮变更概述

**N29：开封古迹景点补充（手绘视图前的数据层补全）。**

用户反馈：开封缺少古迹景点「繁塔」「朱仙镇」，并嘱检查是否有其他缺失。
本轮在 `regions/cn/spots.json` 中新增 12 处开封古迹/古镇/文博景点，并同步更新地市归属、门禁与文档。

- **新增资产**：`regions/cn/assets/kaifeng_heritage.json`
- **新增脚本**：
  - `build_cn/make_cn_kf_heritage.py`：按国保/省保/开封文旅局公开线路整理 12 条
  - `build_cn/merge_kf_heritage.py`：追加式并入全国 `spots.json`（幂等）
- **新增门禁**：`reports/n29_probe.mjs`（15/15 PASS）
- **数据影响**：
  - 全国总站点：`7797 → 7809`
  - 河南视图可见：`337 → 349`
  - 开封地市视图可见：`20 → 32`

## 2. 新增景点明细

| id | 名称 | 坐标 (lon, lat) | 区域 | 车程 | tag | 等级 |
|---|---|---|---|---|---|---|
| hn-kf-fanta | 繁塔 | 114.35879, 34.77062 | 禹王台区 | 63 | 人文古迹 | 无 |
| hn-kf-zhuxianzhen | 朱仙镇 | 114.26150, 34.61555 | 祥符区 | 58 | 人文古迹 | 无 |
| hn-kf-yuefeimiao | 朱仙镇岳飞庙 | 114.25849, 34.61387 | 祥符区 | 58 | 人文古迹 | 无 |
| hn-kf-qingzhensi | 朱仙镇清真寺 | 114.25854, 34.60708 | 祥符区 | 59 | 人文古迹 | 无 |
| hn-kf-zhouqiao | 州桥及汴河遗址 | 114.34511, 34.79124 | 鼓楼区 | 63 | 人文古迹 | 无 |
| hn-kf-museum | 开封博物馆 | 114.24798, 34.80446 | 示范区 | 62 | 文化演艺 | 无 |
| hn-kf-tiexi | 镇河铁犀 | 114.38910, 34.82499 | 龙亭区 | 64 | 人文古迹 | 无 |
| hn-kf-dongdasi | 开封东大寺 | 114.35810, 34.79476 | 顺河回族区 | 64 | 人文古迹 | 无 |
| hn-kf-liuqingxia | 刘青霞故居 | 114.35560, 34.79838 | 顺河回族区 | 64 | 人文古迹 | 无 |
| hn-kf-shuanglongxiang | 双龙巷 | 114.35829, 34.80226 | 顺河回族区 | 64 | 人文古迹 | 无 |
| hn-kf-gulou | 开封鼓楼 | 114.34845, 34.79146 | 鼓楼区 | 63 | 人文古迹 | 无 |
| hn-kf-daliangmen | 大梁门 | 114.32643, 34.80193 | 龙亭区 | 62 | 人文古迹 | 无 |

来源：
- 开封市全国重点文物保护单位名录（24 处 27 项）：繁塔、州桥及汴河遗址、刘青霞故居等
- 开封市文化广电和旅游局官方线路：铁塔—繁塔—禹王台—延庆观—山陕甘会馆等
- 河南省文物局公开文章
- OSM 坐标（Overpass API 查询），保留 5 位小数

> 注意：朱仙镇是古镇本身，与既有 4A「朱仙镇启封故园」区分开；繁塔与「开宝寺琉璃塔（铁塔）」是两座不同的宋代佛塔；州桥遗址已单独设馆对外开放。

## 3. 生成/合并流程

```bash
# 生成新增资产
py -3 -X utf8 build_cn/make_cn_kf_heritage.py

# 追加到全国 spots.json
py -3 -X utf8 build_cn/merge_kf_heritage.py

# 重新生成地市归属（spotCity）
py -3 -X utf8 build_cn/make_cn_cities.py

# 重新打包全国产物
py -3 -X utf8 shared/build.py cn
```

合并脚本幂等：再次运行会移除所有 `srcRegion=="kf_heritage"` 的条目后再追加，不会产生重复。

## 4. 门禁与回归

- `reports/n29_probe.mjs`：15 项全部通过
  - 全国总站点 7809
  - 河南视图可见 349
  - 开封地市视图可见 32
  - 深链 `#/region=henan/city=410200` 生效
  - 新增 12 条投影均在 UI 可见区内
- 同步更新了以下硬编码总数的既有探针：
  - `reports/n1_probe.mjs`
  - `reports/n6_probe.mjs`
  - `reports/n16_probe.mjs`
  - `reports/n20_probe.mjs`
  - `reports/n21_probe.mjs`
  - `reports/online_verify.mjs`
  - `reports/check_n20.py`

## 5. 影响范围 / 提交白名单

- 数据：
  - `regions/cn/spots.json`
  - `regions/cn/assets/city_region.json`
  - `regions/cn/assets/kaifeng_heritage.json`
- 脚本：
  - `build_cn/make_cn_kf_heritage.py`
  - `build_cn/merge_kf_heritage.py`
- 门禁：
  - `reports/n29_probe.mjs`
  - `reports/n29_probe.json`
  - 多个既有探针的计数更新
- 文档：
  - 本文件 `docs/handoff-2026-12-24-n29-kaifeng-heritage.md`
  - `docs/plan-national-map-2026-12-20.md` 追加 N29 条目
- 产物：
  - `dist/cn/`（重新生成，部署时同步）
  - `app/dist/cn/`（APP 重打包时同步）
  - `app/Flux-3Dtripmap-Portable-1.0.0.0.zip`
  - `app/Flux-3Dtripmap-Setup-1.0.0.0.exe`

## 6. 已知风险

- 新增 12 条为非 A 级景区，level 留空、`lvConf=medium`，在全国总览中默认只在「近景」时显示；因全部位于开封城区或朱仙镇，实际可正常出现。
- 州桥遗址与开封府/大相国寺直线距离 <1 km，但景点主题不同，不影响展示。
- 繁塔与北宋东京城遗址直线距离仅 30 m，二者都属国保单位但主题不同，数据上分别保留。

## 7. 下一步（N30）——已完成

**N30 手绘底图视图已完成并上线**（构建 → 调参 round1-4 → 门禁 → 回归 → APP 重打包 → 部署 aiec.fun → 线上验收），本轮按白名单提交并推送。

- 终态交接：`docs/handoff-2026-12-24-n30-sketch-final.md`（实现锚点、门禁实测值、部署回执、已知差距、下一阶段候选）
- 开工交接（已加「已过时」横幅，其调参方向经核实不成立）：`docs/handoff-2026-12-24-n30-sketch-base.md`
- 门禁：`reports/n30_probe.mjs` 线上 20/20、本地 20/20；`reports/n30_style_probe.mjs` 21/21；回归 `n28` 20/20、`n27` 29/29、`n25` 23/23、`n7` 32/32、`n0` TOTAL=31 FAIL=0；线上 `reports/online_verify.mjs` 39/39
- 部署：`build/deploy_aiec.py --region cn` 上传 81 文件、远端 sha256 全 OK；`build/_purge_cf.py` 清 Cloudflare 缓存成功
- 待用户拍板：最终观感（本轮模型不能看图，图像理解结论与程序化实测冲突）
- 下一阶段候选（需授权）：手绘路网降密、3D 手绘地标模型、纸纹随镜头移动、真机 GPU 帧率复测
