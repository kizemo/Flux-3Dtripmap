# -*- coding: utf-8 -*-
"""2026-12-16 补丁 c：修 cleanName 的两个缺陷。
1) 「黄山风景区」被剥成「风景区」——剥行政名前缀后只剩通用后缀时不得剥离；
2) 通用后缀正则未锚定结尾，可能误伤名字中段的「景区」等词。
做法：整块替换 cleanName 定义（正则定位，断言恰好命中 1 次）。"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "build", "app.js")
app = io.open(APP, encoding="utf-8").read()

NEW = r'''/* 景区名精简（2026-12-16 需求 4，补丁 c 修订）：去掉行政区前缀与通用后缀，**只用于显示**；
   搜索与携程 query 仍用原始 s.name。
   · 带行政后缀的完整行政名（*省 / *市 / *区 / *县）无条件剥离；
   · 裸城市名 / 省份简称（上海 / 苏州 / 浙江 …）只有在剥离后**还剩实义内容**时才剥，
     判据：剥完再去掉通用后缀仍 ≥2 字，且剩余部分不是「乐园 / 公园 / 博物馆」这类纯通用设施词
     ⇒ 「上海迪士尼乐园」→「迪士尼乐园」，但「上海博物馆」「黄山风景区」保留城市名；
   · 通用后缀锚定结尾，可叠加剥多轮，剥完不足 2 个字就回退原名。 */
const PROVINCES = ['浙江省', '江苏省', '安徽省', '上海市', '山东省', '河南省', '湖北省', '江西省',
                   '福建省', '湖南省', '河北省', '山西省', '陕西省', '四川省', '广东省', '辽宁省'];
const NAME_SUFFIX = /(国家级|省级|市级|国家)?(旅游度假区|风景旅游区|风景名胜区|旅游景区|风景区|景区|旅游区|度假区|国家森林公园|森林公园|国家湿地公园|湿地公园|国家地质公园|地质公园|国家矿山公园|矿山公园|国家水利风景区|水利风景区|国家考古遗址公园|考古遗址公园|遗址公园|生态旅游区|国家生态旅游示范区|文化产业园|度假村|保护区)$/;
const GENERIC_ONLY = /^(乐园|公园|中心|大厦|广场|景区|风景区|度假区|度假村|旅游区|保护区|旅游景区|风景旅游区|风景名胜区|旅游度假区|生态旅游区|文化产业园|海洋公园|动物园|植物园|游乐园|影视城|步行街|历史文化街区|遗址公园|森林公园|湿地公园|地质公园|矿山公园|水利风景区|考古遗址公园|国家森林公园|国家湿地公园|国家地质公园|国家矿山公园|国家水利风景区|国家考古遗址公园|国家生态旅游示范区|观光厅|展示馆|陈列馆|规划馆|科技馆|美术馆|纪念馆|博物馆|图书馆|体育馆|体育场|滑雪场|高尔夫球场|度假酒店|温泉|水世界|古城|古镇|古城墙|城墙|老街|街区|新区|开发区|高新区|保税区|自贸区|大学|学院|医院|车站|码头|机场|港口)$/;
function cleanName(s) {
  const raw = (s && s.name) || '';
  let n = raw.replace(/[（(].*?[)）]/g, '').trim();
  if (!n) return raw;
  const fullAdmin = [];
  if (s && s.area && /[省市区县]$/.test(s.area)) fullAdmin.push(s.area);
  PROVINCES.forEach(p => fullAdmin.push(p));
  fullAdmin.sort((a, b) => b.length - a.length);
  const bare = [];
  if (s && s.city) bare.push(s.city);
  if (s && s.area) bare.push(s.area.replace(/[省市区县]$/, ''));
  PROVINCES.forEach(p => bare.push(p.replace(/[省市区县]$/, '')));
  const bareCity = bare.filter(a => a && a.length >= 2).sort((a, b) => b.length - a.length);
  const canStrip = rem => {
    const r = rem.trim();
    if (!r || GENERIC_ONLY.test(r)) return false;
    return r.replace(NAME_SUFFIX, '').trim().length >= 2;
  };
  let g = 0;
  while (g++ < 6) {
    let hit = false;
    for (const a of fullAdmin) if (n.length > a.length && n.startsWith(a)) { n = n.slice(a.length); hit = true; break; }
    if (!hit) break;
  }
  g = 0;
  while (g++ < 6) {
    let hit = false;
    for (const a of bareCity) {
      if (n.length > a.length && n.startsWith(a) && canStrip(n.slice(a.length))) { n = n.slice(a.length); hit = true; break; }
    }
    if (!hit) break;
  }
  g = 0;
  while (g++ < 4) {
    const t = n.replace(NAME_SUFFIX, '').trim();
    if (t === n || t.length < 2) break;
    n = t;
  }
  n = n.trim();
  return n.length >= 2 ? n : raw;
}
const shortName = s => cleanName(s);'''

pat = re.compile(r"/\* 景区名精简（2026-12-16 需求 4）.*?const shortName = s => cleanName\(s\);", re.S)
new, cnt = pat.subn(lambda m: NEW, app)
if cnt != 1:
    print("!! cleanName 块命中 %d 次（应为 1），未写盘" % cnt)
    sys.exit(1)

io.open(APP, "w", encoding="utf-8", newline="").write(new)
print("ok  cleanName 已替换；app.js %d B" % os.path.getsize(APP))
