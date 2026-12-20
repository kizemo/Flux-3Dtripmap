# -*- coding: utf-8 -*-
"""N2 全国山系数据：合并河南 9 条已有山系 + 全国主要山系，生成 regions/cn/assets/ranges.json。

用法：python build_cn/make_cn_ranges.py
- 不改 regions/henan/assets/ranges.json（旧河南图仍用）。
- 每条字段：name / alias / lon / lat / peak / elev / city / desc + provs（省份代码数组）+ rank（1 全国级 / 2 省级 / 3 地方级）。
- 输出报告 reports/n2_ranges_report.json（条数、rank 分布、省份覆盖、校验结果）。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HENAN = os.path.join(ROOT, "regions", "henan", "assets", "ranges.json")
OUT = os.path.join(ROOT, "regions", "cn", "assets", "ranges.json")
REPORT = os.path.join(ROOT, "reports", "n2_ranges_report.json")
SPOTS = os.path.join(ROOT, "regions", "cn", "spots.json")
VIEWS = os.path.join(ROOT, "regions", "cn", "views.json")

# 河南 9 条：保留原坐标/文案，补 provs（跨省山系列全）与 rank
HENAN_META = {
    "嵩山": {"provs": ["henan"], "rank": 2},
    "太行山": {"provs": ["henan", "shanxi", "hebei"], "rank": 1},
    "伏牛山": {"provs": ["henan"], "rank": 2},
    "桐柏山": {"provs": ["henan", "hubei"], "rank": 2},
    "大别山": {"provs": ["henan", "anhui", "hubei"], "rank": 2},
    "崤山": {"provs": ["henan", "shanxi"], "rank": 3},
    "熊耳山": {"provs": ["henan"], "rank": 3},
    "外方山": {"provs": ["henan"], "rank": 3},
    "小秦岭": {"provs": ["henan", "shaanxi"], "rank": 3},
}


def R(name, alias, lon, lat, peak, elev, city, provs, rank, desc):
    return {
        "name": name, "alias": alias, "lon": lon, "lat": lat,
        "peak": peak, "elev": elev, "city": city, "desc": desc,
        "provs": provs, "rank": rank,
    }


# 全国主要山系（不含河南 9 条；坐标为 WGS84 代表点 ≈ 山体中段 / 主峰）
NATIONAL = [
    R("喜马拉雅", "珠穆朗玛峰山脉", 86.925, 28.0, "珠穆朗玛峰", 8848, "日喀则", ["xizang"], 1,
      "世界最高山脉，位于青藏高原南缘、中国与尼泊尔印度不丹交界一线；主峰珠穆朗玛峰 8848.86 m。"),
    R("昆仑山", "昆仑山脉", 85.0, 36.0, "公格尔峰", 7649, "和田/格尔木", ["xinjiang", "xizang", "qinghai"], 1,
      "亚洲中部大山系，西起帕米尔高原，横贯新疆、西藏、青海，东延至青海东部；主峰公格尔峰 7649 m。"),
    R("天山", "天山山脉", 86.0, 42.5, "托木尔峰", 7443, "乌鲁木齐/阿克苏", ["xinjiang"], 1,
      "横贯新疆中部，把新疆分为南疆与北疆；主峰托木尔峰 7443 m。"),
    R("阿尔泰山", "阿尔泰山脉", 88.5, 47.5, "友谊峰", 4374, "阿勒泰", ["xinjiang"], 1,
      "新疆北部中蒙俄哈边界山脉，额尔齐斯河发源地；主峰友谊峰 4374 m。"),
    R("祁连山", "祁连山脉", 99.0, 38.5, "团结峰", 5827, "张掖/海北", ["gansu", "qinghai"], 1,
      "青藏高原东北缘与河西走廊之间的界山，冰川广布；最高峰团结峰 5827 m。"),
    R("秦岭", "秦岭山脉", 108.0, 33.9, "太白山", 3771, "西安/宝鸡", ["shaanxi", "gansu"], 1,
      "中国南北地理分界线，横贯陕西南部；主峰太白山 3771 m。"),
    R("燕山", "燕山山脉", 117.5, 40.5, "雾灵山", 2118, "承德/北京", ["hebei", "beijing", "tianjin"], 1,
      "华北北部山脉，横亘河北北部与北京、天津北缘；主峰雾灵山 2118 m。"),
    R("阴山", "阴山山脉", 110.5, 41.2, "呼和巴什格", 2364, "包头/巴彦淖尔", ["neimenggu"], 1,
      "内蒙古中部东西向山脉，是内蒙古高原与河套平原的分界；主峰呼和巴什格 2364 m。"),
    R("大兴安岭", "大兴安岭山脉", 123.5, 49.0, "黄岗梁", 2029, "呼伦贝尔", ["neimenggu", "heilongjiang"], 1,
      "内蒙古东部与黑龙江北部山脉，中国最大原始林区之一；主峰黄岗梁 2029 m。"),
    R("长白山", "长白山脉", 128.06, 42.0, "白云峰", 2691, "延边/白山", ["jilin"], 1,
      "吉林东南部中朝界山，天池所在地；主峰白云峰 2691 m。"),
    R("横断山", "横断山脉", 99.5, 29.0, "贡嘎山", 7556, "甘孜/迪庆", ["sichuan", "yunnan", "xizang"], 1,
      "青藏高原东南缘近南北走向山脉群，山高谷深、三江并流；最高峰贡嘎山 7556 m。"),
    R("中央山脉", "台湾中央山脉", 121.0, 23.7, "秀姑峦山", 3805, "花莲/南投", ["taiwan"], 1,
      "台湾岛脊梁山脊，纵贯全岛南北；最高峰秀姑峦山 3805 m。"),
    R("喀喇昆仑山", "喀喇昆仑山脉", 78.0, 35.5, "乔戈里峰", 8611, "喀什/和田", ["xinjiang", "xizang"], 2,
      "新疆西南与克什米尔交界山脉，世界第二高峰乔戈里峰（K2）8611 m。"),
    R("阿尔金山", "阿尔金山脉", 90.5, 38.5, "", 0, "巴音郭楞", ["xinjiang", "qinghai"], 2,
      "新疆东南与青海西北交界山脉，柴达木盆地北缘，与祁连山相接。"),
    R("唐古拉山", "唐古拉山脉", 92.0, 33.0, "格拉丹东", 6621, "那曲/格尔木", ["xizang", "qinghai"], 2,
      "青藏高原腹地、青海与西藏界山，长江源区格拉丹东雪山 6621 m。"),
    R("冈底斯山", "冈底斯山脉", 86.5, 31.0, "冷布岗日", 7095, "阿里/日喀则", ["xizang"], 2,
      "西藏南部东西向山脉，雅鲁藏布江与印度河分水岭一带；主峰冷布岗日 7095 m。"),
    R("念青唐古拉山", "念青唐古拉山脉", 90.5, 30.4, "念青唐古拉峰", 7162, "拉萨/那曲", ["xizang"], 2,
      "西藏中东部山脉，与纳木错、羊八井相邻；主峰念青唐古拉峰 7162 m。"),
    R("巴颜喀拉山", "巴颜喀拉山脉", 97.0, 34.0, "年保玉则", 5369, "果洛", ["qinghai"], 2,
      "青海中部山脉，长江与黄河分水岭；年保玉则峰约 5369 m。"),
    R("阿尼玛卿山", "阿尼玛卿雪山", 99.4, 34.8, "玛卿岗日", 6282, "果洛", ["qinghai"], 2,
      "青海东南部黄河源区雪山；主峰玛卿岗日 6282 m。"),
    R("岷山", "岷山山脉", 103.8, 33.0, "雪宝顶", 5588, "阿坝/陇南", ["sichuan", "gansu"], 2,
      "四川北部与甘肃南部界山，九寨沟、黄龙所在地；主峰雪宝顶 5588 m。"),
    R("邛崃山", "邛崃山脉", 102.9, 31.0, "四姑娘山", 6250, "阿坝", ["sichuan"], 2,
      "四川西部山脉，大渡河与岷江分水岭；主峰四姑娘山幺妹峰 6250 m。"),
    R("大雪山", "大雪山脉", 101.8, 30.0, "贡嘎山", 7556, "甘孜", ["sichuan"], 2,
      "四川西部横断山系主要山脉，贡嘎山为其主峰（7556 m）。"),
    R("大巴山", "大巴山脉", 109.5, 32.0, "大神农架", 3106, "巴中/安康/十堰",
      ["sichuan", "chongqing", "shaanxi", "hubei"], 2,
      "川陕渝鄂界山，神农架位于其东段；主峰大神农架 3106 m。"),
    R("贺兰山", "贺兰山脉", 105.9, 38.8, "敖包疙瘩", 3556, "银川/阿拉善", ["ningxia", "neimenggu"], 2,
      "宁夏西北与内蒙古界山，宁夏平原的天然屏障；主峰敖包疙瘩 3556 m。"),
    R("六盘山", "六盘山脉", 106.2, 35.6, "米缸山", 2942, "固原", ["ningxia", "gansu"], 2,
      "宁夏南部与甘肃东部界山，古丝绸之路要道；主峰米缸山 2942 m。"),
    R("吕梁山", "吕梁山脉", 111.2, 37.5, "关帝山", 2831, "吕梁", ["shanxi"], 2,
      "山西西部南北向山脉，黄河与汾河分水岭；主峰关帝山 2831 m。"),
    R("五台山", "五台山", 113.6, 39.0, "叶斗峰", 3061, "忻州", ["shanxi"], 2,
      "山西东北部佛教名山，主峰叶斗峰 3061 m，为华北最高峰。"),
    R("泰山", "泰山", 117.1, 36.25, "玉皇顶", 1533, "泰安", ["shandong"], 2,
      "五岳之首，位于山东中部；主峰玉皇顶 1533 m。"),
    R("武夷山", "武夷山脉", 117.8, 27.7, "黄岗山", 2161, "南平/上饶", ["fujian", "jiangxi"], 2,
      "福建与江西界山，世界文化与自然双遗产；主峰黄岗山 2161 m。"),
    R("南岭", "南岭山脉", 112.5, 25.0, "石坑崆", 1902, "韶关/郴州/桂林",
      ["guangdong", "guangxi", "hunan", "jiangxi"], 2,
      "湖南、江西、广东、广西交界山地的总称，长江与珠江水系分水岭；主峰石坑崆 1902 m。"),
    R("罗霄山", "罗霄山脉", 114.0, 26.5, "酃峰", 2122, "吉安/株洲", ["jiangxi", "hunan"], 2,
      "江西与湖南界山，井冈山位于其北段；主峰酃峰 2122 m。"),
    R("雪峰山", "雪峰山脉", 110.5, 27.5, "苏宝顶", 1934, "怀化/邵阳", ["hunan"], 2,
      "湖南西部南北向山脉，资水与沅水分水岭；主峰苏宝顶 1934 m。"),
    R("武陵山", "武陵山脉", 108.8, 29.0, "梵净山", 2572, "铜仁/恩施",
      ["hunan", "hubei", "guizhou", "chongqing"], 2,
      "渝鄂湘黔交界山地，梵净山属其南段；最高峰梵净山 2572 m。"),
    R("大娄山", "大娄山脉", 107.0, 28.5, "金佛山", 2238, "遵义/重庆", ["guizhou", "chongqing"], 2,
      "贵州北部与重庆南部界山，川黔交通要道；主峰金佛山 2238 m。"),
    R("乌蒙山", "乌蒙山脉", 104.5, 26.5, "韭菜坪", 2901, "毕节/昭通", ["guizhou", "yunnan"], 2,
      "云贵高原乌蒙山系，贵州最高峰韭菜坪 2901 m 位于其区域。"),
    R("苗岭", "苗岭山脉", 108.0, 26.2, "雷公山", 2179, "黔东南", ["guizhou"], 2,
      "贵州南部东西向山脉，长江与珠江水系分水岭；主峰雷公山 2179 m。"),
    R("黄山", "黄山山脉", 118.17, 30.13, "莲花峰", 1865, "黄山", ["anhui"], 2,
      "安徽南部山脉，世界文化与自然双遗产；主峰莲花峰 1865 m。"),
    R("庐山", "庐山", 115.98, 29.57, "汉阳峰", 1474, "九江", ["jiangxi"], 2,
      "江西九江南部名山，鄱阳湖之滨；主峰汉阳峰 1474 m。"),
    R("峨眉山", "峨眉山", 103.33, 29.52, "万佛顶", 3099, "乐山", ["sichuan"], 2,
      "四川盆地西南缘名山，世界文化与自然双遗产；最高峰万佛顶 3099 m。"),
    R("巫山", "巫山山脉", 110.0, 31.0, "", 0, "重庆/宜昌", ["chongqing", "hubei"], 2,
      "重庆与湖北交界山脉，长江三峡中的巫峡穿行其间。"),
    R("五指山", "五指山脉", 109.5, 18.9, "二峰", 1867, "五指山", ["hainan"], 2,
      "海南岛中南部山脉，海南岛最高峰；主峰五指山二峰 1867 m。"),
    R("小兴安岭", "小兴安岭山脉", 128.0, 48.0, "平顶山", 1429, "伊春", ["heilongjiang"], 2,
      "黑龙江北部山脉，与大兴安岭隔嫩江相望；主峰平顶山 1429 m。"),
    R("天目山", "天目山脉", 119.4, 30.4, "龙王山", 1587, "杭州/宣城", ["zhejiang", "anhui"], 3,
      "浙江西北与安徽东南界山，东/西天目山所在地；最高峰龙王山 1587 m。"),
    R("雁荡山", "雁荡山脉", 121.0, 28.3, "百岗尖", 1108, "温州", ["zhejiang"], 3,
      "浙江东南沿海山脉，以流纹岩地貌与瀑布景观著称；主峰百岗尖 1108 m。"),
    R("井冈山", "井冈山", 114.1, 26.6, "五指峰", 1586, "吉安", ["jiangxi"], 3,
      "江西西南部罗霄山中段，中国第一个农村革命根据地；主峰五指峰约 1586 m。"),
    R("华山", "华山", 110.087, 34.477, "南峰", 2155, "渭南", ["shaanxi"], 3,
      "五岳之西岳，秦岭东段北麓花岗岩名山；主峰南峰 2155 m。"),
    R("恒山", "恒山", 113.7, 39.7, "天峰岭", 2016, "大同", ["shanxi"], 3,
      "五岳之北岳，位于山西浑源；主峰天峰岭 2016 m。"),
    R("沂蒙山", "沂蒙山", 118.0, 35.5, "龟蒙顶", 1156, "临沂", ["shandong"], 3,
      "山东中南部沂山、蒙山等山地的总称；主峰龟蒙顶 1156 m。"),
    R("中条山", "中条山脉", 111.3, 35.0, "舜王坪", 2358, "运城", ["shanxi"], 3,
      "山西南部黄河与涑水河之间的山脉；主峰舜王坪 2358 m。"),
    R("云台山", "云台山", 119.2, 34.7, "玉女峰", 625, "连云港", ["jiangsu"], 3,
      "江苏连云港近海山地，江苏最高峰玉女峰 625 m。"),
]


def main():
    with open(HENAN, "r", encoding="utf-8") as f:
        hobj = json.load(f)
    hlist = hobj.get("ranges", []) if isinstance(hobj, dict) else hobj
    henan = []
    for r in hlist:
        meta = HENAN_META.get(r.get("name"))
        if not meta:
            sys.exit("!! 河南山系未配置 provs/rank: %s" % r.get("name"))
        item = dict(r)
        item["provs"] = list(meta["provs"])
        item["rank"] = meta["rank"]
        henan.append(item)

    # 合并去重（按 name；河南条目优先保留原坐标与文案）
    merged = []
    seen = set()
    for r in henan + NATIONAL:
        nm = r.get("name")
        if not nm:
            sys.exit("!! 山系缺少 name: %r" % (r,))
        if nm in seen:
            print("[skip] 重名山系: %s" % nm)
            continue
        seen.add(nm)
        merged.append(r)

    # 校验 provs 代码：必须能在 spots.prov 或 views filter.provinces 中找到
    known = set()
    if os.path.exists(SPOTS):
        with open(SPOTS, "r", encoding="utf-8") as f:
            so = json.load(f)
        for s in so.get("spots", []):
            if s.get("prov"):
                known.add(s["prov"])
    if os.path.exists(VIEWS):
        with open(VIEWS, "r", encoding="utf-8") as f:
            vo = json.load(f)
        for v in vo:
            flt = v.get("filter") or {}
            for p in flt.get("provinces") or []:
                known.add(p)
    bad = []
    for r in merged:
        if not r.get("provs"):
            bad.append((r["name"], "empty provs"))
        for p in r.get("provs") or []:
            if p not in known:
                bad.append((r["name"], p))
    if bad:
        print("!! 未知省份代码:", bad)
        print("!! 已知省份代码:", sorted(known))

    out_obj = {
        "meta": {
            "generatedBy": "build_cn/make_cn_ranges.py（N2，2026-12-20）",
            "note": "全国主要山系：河南 9 条（源自 regions/henan/assets/ranges.json）+ 全国主要山系；"
                    "坐标为 WGS84 代表点（山体中段或主峰）；provs = 省份代码数组，rank = 1 全国级 / 2 省级 / 3 地方级。",
            "total": len(merged),
            "henan": len(henan),
            "national": len(merged) - len(henan),
            "rankCounts": {str(k): sum(1 for r in merged if r.get("rank") == k) for k in (1, 2, 3)},
        },
        "ranges": merged,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, ensure_ascii=False, indent=2)

    prov_cov = {}
    for r in merged:
        for p in r.get("provs") or []:
            prov_cov[p] = prov_cov.get(p, 0) + 1
    report = {
        "at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "out": OUT,
        "bytes": os.path.getsize(OUT),
        "total": len(merged),
        "henan": len(henan),
        "national": len(merged) - len(henan),
        "rankCounts": out_obj["meta"]["rankCounts"],
        "provCounts": dict(sorted(prov_cov.items())),
        "unknownProvs": bad,
        "knownProvCount": len(known),
    }
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    print("[ranges] total=%d henan=%d national=%d ranks=%s" %
          (len(merged), len(henan), len(merged) - len(henan), out_obj["meta"]["rankCounts"]))
    print("[ranges] output %s (%.1f KB)" % (OUT, os.path.getsize(OUT) / 1024))
    if bad:
        sys.exit("!! 省份代码校验失败")


if __name__ == "__main__":
    main()
