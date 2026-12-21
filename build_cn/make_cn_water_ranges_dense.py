# -*- coding: utf-8 -*-
"""N15：水系 / 山系名称加密（在 N3 water_labels / N2 ranges 基础上追加）。

数据源：公开地理资料人工整理的中国境内主要河流/湖泊/山系代表点（WGS84）。
原则：
  - 只补现有资产里没有的条目（按 name 去重）；
  - 新条目 rank 默认 2（省级/地方级），只在区域视图显示，不挤占全国概览的 rank0/rank1；
  - provs 按代表点所在省填写；单省水体不需要 reps（遮罩重投影回退到单点）。
  - 保留原资产的 meta 字段与既有条目，仅追加 + 更新计数。

用法：python -X utf8 build_cn/make_cn_water_ranges_dense.py
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = os.path.join(ROOT, "regions", "cn", "assets")
WATER = os.path.join(A, "water_labels.json")
RANGES = os.path.join(A, "ranges.json")

# ---- 补充水系：name, kind(0湖/1河), lon, lat, rank, provs ----
# 精选中国境内常见、现有缺失的河流与湖泊，代表点取干流中段或湖心。
ADD_WATER = [
    # 河流（rank2 省级）
    ("红河", 1, 102.7, 23.4, 2, ["yunnan"]),
    ("南盘江", 1, 104.2, 24.5, 2, ["yunnan", "guangxi"]),
    ("北盘江", 1, 105.1, 25.6, 2, ["guizhou", "guangxi"]),
    ("右江", 1, 107.2, 23.6, 2, ["guangxi"]),
    ("左江", 1, 107.4, 22.4, 2, ["guangxi"]),
    ("西江", 1, 111.3, 23.4, 2, ["guangxi", "guangdong"]),
    ("北江", 1, 113.3, 24.6, 2, ["guangdong"]),
    ("东江", 1, 114.9, 23.6, 2, ["guangdong"]),
    ("韩江", 1, 116.5, 24.0, 2, ["guangdong", "fujian"]),
    ("九龙江", 1, 117.6, 24.3, 2, ["fujian"]),
    ("晋江", 1, 118.5, 24.8, 2, ["fujian"]),
    ("瓯江", 1, 120.2, 28.2, 2, ["zhejiang"]),
    ("灵江", 1, 121.1, 28.7, 2, ["zhejiang"]),
    ("曹娥江", 1, 120.8, 30.0, 2, ["zhejiang"]),
    ("沂河", 1, 118.4, 35.0, 2, ["shandong", "jiangsu"]),
    ("沭河", 1, 118.8, 34.8, 2, ["shandong", "jiangsu"]),
    ("大运河", 1, 117.2, 34.3, 2, ["shandong", "jiangsu"]),
    ("漳河", 1, 114.4, 36.2, 2, ["hebei", "henan"]),
    ("滹沱河", 1, 114.5, 38.3, 2, ["hebei", "shanxi"]),
    ("永定河", 1, 115.9, 39.5, 2, ["beijing", "hebei"]),
    ("潮白河", 1, 116.9, 40.0, 2, ["beijing", "tianjin", "hebei"]),
    ("嫩江", 1, 124.5, 49.2, 2, ["neimenggu", "heilongjiang", "jilin"]),
    ("牡丹江", 1, 129.6, 44.6, 2, ["heilongjiang", "jilin"]),
    ("图们江", 1, 129.0, 42.9, 2, ["jilin"]),
    ("绥芬河", 1, 131.1, 44.1, 2, ["heilongjiang"]),
    ("额尔古纳河", 1, 119.4, 50.2, 2, ["neimenggu", "heilongjiang"]),
    ("泾河", 1, 108.5, 34.6, 2, ["shaanxi", "gansu"]),
    ("洛河", 1, 109.8, 35.2, 2, ["shaanxi"]),
    ("无定河", 1, 109.7, 37.9, 2, ["shaanxi"]),
    ("洮河", 1, 103.6, 35.6, 2, ["gansu"]),
    ("湟水", 1, 102.5, 36.6, 2, ["qinghai"]),
    ("沱沱河", 1, 90.9, 34.1, 2, ["qinghai"]),
    ("通天河", 1, 95.0, 33.5, 2, ["qinghai"]),
    ("金沙江", 1, 99.2, 27.0, 2, ["sichuan", "yunnan", "xizang"]),
    ("大渡河", 1, 103.2, 29.4, 2, ["sichuan"]),
    ("安宁河", 1, 102.2, 27.2, 2, ["sichuan"]),
    ("雅砻江", 1, 101.5, 27.8, 2, ["sichuan"]),  # 已有，去重会跳过
    ("赤水河", 1, 105.8, 28.3, 2, ["guizhou", "sichuan"]),
    ("沅陵江", 1, 110.0, 28.5, 2, ["hunan"]),
    ("资水", 1, 111.5, 28.6, 2, ["hunan"]),
    ("澧水", 1, 111.4, 29.6, 2, ["hunan"]),
    ("修水", 1, 114.5, 29.0, 2, ["jiangxi"]),
    ("信江", 1, 117.2, 28.4, 2, ["jiangxi"]),
    ("饶河", 1, 117.7, 29.0, 2, ["jiangxi"]),
    ("新安江", 1, 118.6, 29.6, 2, ["anhui", "zhejiang"]),
    ("淮河", 1, 116.8, 32.9, 2, ["henan", "anhui"]),  # 已有，去重跳过
    ("涡河", 1, 116.2, 33.6, 2, ["henan", "anhui"]),
    ("颍河", 1, 115.8, 33.0, 2, ["henan", "anhui"]),
    ("沙颍河", 1, 114.7, 33.6, 2, ["henan"]),
    # 湖泊（rank2）
    ("色林错", 0, 88.6, 31.8, 2, ["xizang"]),
    ("羊卓雍措", 0, 91.2, 28.9, 2, ["xizang"]),
    ("纳木错", 0, 90.6, 30.7, 2, ["xizang"]),  # 已有
    ("扎陵湖", 0, 97.2, 34.9, 2, ["qinghai"]),
    ("鄂陵湖", 0, 97.7, 34.9, 2, ["qinghai"]),
    ("茶卡盐湖", 0, 99.1, 36.7, 2, ["qinghai"]),
    ("察尔汗盐湖", 0, 95.3, 37.0, 2, ["qinghai"]),
    ("博斯腾湖", 0, 86.6, 42.0, 2, ["xinjiang"]),  # 已有
    ("艾丁湖", 0, 89.2, 42.6, 2, ["xinjiang"]),
    ("巴伦台", 0, 86.3, 42.6, 2, ["xinjiang"]),
    ("乌伦古湖", 0, 87.4, 47.0, 2, ["xinjiang"]),  # 已有
    ("贝尔湖", 0, 117.4, 48.0, 2, ["neimenggu"]),
    ("达里诺尔", 0, 116.6, 43.3, 2, ["neimenggu"]),
    ("乌兰泡", 0, 118.4, 45.2, 2, ["neimenggu"]),
    ("向海", 0, 122.2, 44.9, 2, ["jilin"]),
    ("查干湖", 0, 124.4, 45.4, 2, ["jilin"]),
    ("兴凯湖", 0, 132.5, 45.2, 2, ["heilongjiang"]),  # 已有
    ("连环湖", 0, 124.0, 46.8, 2, ["heilongjiang"]),
    ("洪湖", 0, 113.4, 29.8, 2, ["hubei"]),
    ("梁子湖", 0, 114.5, 30.2, 2, ["hubei"]),
    ("斧头湖", 0, 114.3, 30.0, 2, ["hubei"]),
    ("升金湖", 0, 117.1, 30.4, 2, ["anhui"]),
    ("南漪湖", 0, 118.9, 31.0, 2, ["anhui"]),
    ("固城湖", 0, 118.9, 31.3, 2, ["jiangsu"]),
    ("滆湖", 0, 119.7, 31.6, 2, ["jiangsu"]),
    ("骆马湖", 0, 118.2, 34.1, 2, ["jiangsu"]),
    ("微山湖", 0, 117.0, 34.8, 2, ["shandong"]),  # 已有
    ("东平湖", 0, 116.2, 35.9, 2, ["shandong"]),  # 已有
    ("南四湖", 0, 117.0, 34.7, 2, ["shandong"]),
    ("菜子湖", 0, 117.1, 30.8, 2, ["anhui"]),
    ("鄱阳湖", 0, 116.2, 29.1, 2, ["jiangxi"]),  # 已有
    ("军山湖", 0, 116.3, 28.9, 2, ["jiangxi"]),
    ("洞庭湖", 0, 112.8, 29.3, 2, ["hunan"]),  # 已有
    ("三峡水库", 0, 110.0, 30.8, 2, ["hubei", "chongqing"]),
    ("葛洲坝水库", 0, 111.0, 30.7, 2, ["hubei"]),
    ("新安江水库", 0, 118.9, 29.6, 2, ["zhejiang"]),
    ("紧水滩水库", 0, 119.5, 28.2, 2, ["zhejiang"]),
]

# ---- 补充山系：name, lon, lat, rank, provs, peak(可选), elev(可选) ----
# 精选中国境内名山（五岳其余、道教佛教名山、知名山脉），现有缺失。
ADD_RANGES = [
    ("东岳泰山", 117.10, 36.25, 2, ["shandong"], "玉皇顶", 1533),  # 泰山已有，靠别名去重可能仍加；下做别名去重
    ("嵩山", 113.02, 34.51, 2, ["henan"], "峻极峰", 1492),
    ("北岳恒山", 113.72, 39.70, 2, ["shanxi"], "天峰岭", 2016),
    ("南岳衡山", 112.73, 27.25, 2, ["hunan"], "祝融峰", 1300),
    ("西岳华山", 110.07, 34.49, 2, ["shaanxi"], "南峰", 2155),
    ("普陀山", 122.38, 30.02, 2, ["zhejiang"], "佛顶山", 291),
    ("九华山", 117.81, 30.46, 2, ["anhui"], "十王峰", 1344),
    ("五台山", 113.58, 39.02, 2, ["shanxi"], "叶斗峰", 3061),
    ("峨眉山", 103.33, 29.52, 2, ["sichuan"], "万佛顶", 3099),
    ("武当山", 111.00, 32.40, 2, ["hubei"], "天柱峰", 1612),
    ("青城山", 103.57, 30.90, 2, ["sichuan"], "老君阁", 1260),
    ("龙虎山", 116.96, 28.10, 2, ["jiangxi"], "龙虎山", 200),
    ("三清山", 118.06, 28.90, 2, ["jiangxi"], "玉京峰", 1819),
    ("崂山", 120.62, 36.16, 2, ["shandong"], "巨峰", 1133),
    ("千山", 123.17, 41.10, 2, ["liaoning"], "仙人台", 708),
    ("医巫闾山", 121.80, 41.60, 2, ["liaoning"], "望海峰", 866),
    ("盘山", 117.37, 40.10, 2, ["tianjin"], "挂月峰", 864),
    ("苍山", 100.15, 25.70, 2, ["yunnan"], "马龙峰", 4122),
    ("玉龙雪山", 100.18, 27.10, 2, ["yunnan"], "扇子陡", 5596),
    ("梅里雪山", 98.68, 28.40, 2, ["yunnan"], "卡瓦格博", 6740),
    ("鸡足山", 100.37, 25.98, 2, ["yunnan"], "天柱峰", 3248),
    ("西山", 102.42, 25.05, 2, ["yunnan"], "美女峰", 2350),
    ("贡嘎山", 101.88, 29.60, 2, ["sichuan"], "贡嘎主峰", 7556),
    ("四姑娘山", 102.65, 31.10, 2, ["sichuan"], "幺妹峰", 6250),
    ("稻城亚丁", 100.30, 28.40, 2, ["sichuan"], "仙乃日", 6032),
    ("海螺沟", 101.95, 29.55, 2, ["sichuan"]),
    ("太白山", 107.75, 34.08, 2, ["shaanxi"], "拔仙台", 3771),
    ("终南山", 108.90, 33.90, 2, ["shaanxi"]),
    ("骊山", 109.21, 34.22, 2, ["shaanxi"]),
    # 河南原有 9 条山系已覆盖核心，新增河南山系会挤占河南视图避让空间，故不追加（云台山已有）。
    ("龙门山", 103.60, 31.20, 2, ["sichuan"]),
    ("邛崃山", 102.90, 31.00, 2, ["sichuan"]),  # 已有
    ("夹金山", 102.70, 30.90, 2, ["sichuan"]),
    ("二郎山", 102.30, 30.10, 2, ["sichuan"]),
    ("大巴山", 108.50, 32.20, 2, ["sichuan", "shaanxi"]),  # 已有
    ("神农架", 110.30, 31.45, 2, ["hubei"], "神农顶", 3106),
    ("九宫山", 114.60, 29.40, 2, ["hubei"]),
    ("清源山", 118.60, 24.95, 2, ["fujian"]),
    ("武夷山", 117.70, 27.70, 2, ["fujian", "jiangxi"]),  # 已有
    ("冠豸山", 116.75, 25.30, 2, ["fujian"]),
    ("太姥山", 120.20, 27.10, 2, ["fujian"]),
    ("罗浮山", 114.05, 23.15, 2, ["guangdong"], "飞云顶", 1281),
    ("鼎湖山", 112.55, 23.15, 2, ["guangdong"]),
    ("丹霞山", 113.75, 24.95, 2, ["guangdong"]),
    ("西樵山", 113.00, 22.95, 2, ["guangdong"]),
    ("猫儿山", 110.45, 25.90, 2, ["guangxi"], "八角寨", 2141),
    ("象山", 110.30, 25.28, 2, ["guangxi"]),
    ("桂林山水", 110.42, 25.05, 2, ["guangxi"]),
    ("五指山", 109.55, 18.90, 2, ["hainan"]),  # 已有
    ("东山岭", 110.55, 18.60, 2, ["hainan"]),
    ("鹿回头", 109.52, 18.20, 2, ["hainan"]),
    ("阿里山", 120.80, 23.50, 2, ["taiwan"]),
    ("玉山", 120.96, 23.47, 2, ["taiwan"], "玉山主峰", 3952),
    ("太鲁阁", 121.50, 24.15, 2, ["taiwan"]),
    ("日月潭", 120.91, 23.86, 2, ["taiwan"]),
    ("阳明山", 121.55, 25.15, 2, ["taiwan"]),
    ("合欢山", 121.25, 24.15, 2, ["taiwan"]),
    ("太平山", 121.55, 24.50, 2, ["taiwan"]),
]


def dedupe_key(name):
    """别名归一：去掉东南西北岳前缀、去掉重复后缀，用于跨条目去重。"""
    s = name
    for p in ("东岳", "西岳", "南岳", "北岳", "中岳"):
        if s.startswith(p):
            s = s[len(p):]
    return s


def main():
    w = json.load(open(WATER, encoding="utf-8"))
    r = json.load(open(RANGES, encoding="utf-8"))
    wnames = set(x["name"] for x in w["items"])
    rnames = set(dedupe_key(x["name"]) for x in r["ranges"])

    addw = []
    for name, kind, lon, lat, rank, provs in ADD_WATER:
        if name in wnames:
            continue
        wnames.add(name)
        addw.append({"name": name, "kind": kind, "lon": lon, "lat": lat,
                     "rank": rank, "provs": provs})
    addr = []
    for row in ADD_RANGES:
        name, lon, lat, rank, provs = row[:5]
        peak = row[5] if len(row) > 5 else None
        elev = row[6] if len(row) > 6 else None
        key = dedupe_key(name)
        if key in rnames:
            continue
        rnames.add(key)
        item = {"name": name, "lon": lon, "lat": lat, "provs": provs, "rank": rank}
        if peak:
            item["peak"] = peak
        if elev:
            item["elev"] = elev
        addr.append(item)

    w["items"].extend(addw)
    r["ranges"].extend(addr)

    # 更新 meta 计数
    wm = w["meta"]
    wm["total"] = len(w["items"])
    wm["rankCounts"] = {str(k): sum(1 for x in w["items"] if x["rank"] == k) for k in (0, 1, 2)}
    wm["kindCounts"] = {"lake": sum(1 for x in w["items"] if x["kind"] == 0),
                        "river": sum(1 for x in w["items"] if x["kind"] == 1)}
    wm["note"] += " N15 加密：追加 %d 条（省级 rank2）。" % len(addw)
    rm = r["meta"]
    rm["total"] = len(r["ranges"])
    rm["rankCounts"] = {str(k): sum(1 for x in r["ranges"] if x["rank"] == k) for k in (1, 2, 3)}
    rm["note"] += " N15 加密：追加 %d 条（名山 rank2）。" % len(addr)

    json.dump(w, open(WATER, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(r, open(RANGES, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("DONE water +%d -> %d  ranges +%d -> %d" % (
        len(addw), wm["total"], len(addr), rm["total"]))
    print("added water:", [x["name"] for x in addw])
    print("added ranges:", [x["name"] for x in addr])


if __name__ == "__main__":
    main()
