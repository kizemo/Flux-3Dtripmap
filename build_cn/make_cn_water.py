# -*- coding: utf-8 -*-
"""N3 全国水系数据：生成 regions/cn/assets/water_labels.json。

用法：python build_cn/make_cn_water.py
- 不改 regions/henan/assets/water_labels.json 与 regions/sh/assets/water_labels.json（旧图仍用）。
- 条目格式（对象）：{ name, kind, lon, lat, rank, provs, reps }
  kind：0 湖泊 / 1 河流（与运行时 .lake / .river 对应）
  rank：0 地标级（全国总览常显）/ 1 省级 / 2 地方级
  provs：省份代码数组（与 views.json filter.provinces 同一套代码，上海用 sh）
  reps：跨省水体各省代表点 [[prov, lon, lat], …]（遮罩重投影用；多省条目必须覆盖 provs 全部省份）
- 坐标口径：WGS84 代表点（湖心 / 河段中点 / 省内河段代表点），资料来自公开地理资料人工整理。
- 输出报告 reports/n3_water_report.json（条数、rank/kind 分布、省份覆盖、校验结果）。
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "regions", "cn", "assets", "water_labels.json")
REPORT = os.path.join(ROOT, "reports", "n3_water_report.json")
SPOTS = os.path.join(ROOT, "regions", "cn", "spots.json")
VIEWS = os.path.join(ROOT, "regions", "cn", "views.json")


def W(name, kind, lon, lat, rank, provs, reps=None):
    return {
        "name": name, "kind": kind, "lon": round(lon, 2), "lat": round(lat, 2),
        "rank": rank, "provs": list(provs),
        "reps": [[r[0], round(r[1], 2), round(r[2], 2)] for r in (reps or [])],
    }


# ---------------- rank 0：地标级（全国总览常显）----------------
RANK0 = [
    W("长江", 1, 110.50, 30.80, 0,
      ["qinghai", "xizang", "sichuan", "yunnan", "chongqing", "hubei", "hunan",
       "jiangxi", "anhui", "jiangsu", "sh"],
      [["qinghai", 97.00, 33.00], ["xizang", 98.60, 30.60], ["sichuan", 104.60, 28.80],
       ["yunnan", 100.20, 26.60], ["chongqing", 106.55, 29.56], ["hubei", 114.30, 30.60],
       ["hunan", 113.10, 29.45], ["jiangxi", 116.00, 29.75], ["anhui", 117.05, 30.55],
       ["jiangsu", 118.80, 32.08], ["sh", 121.35, 31.33]]),
    W("黄河", 1, 110.50, 37.50, 0,
      ["qinghai", "sichuan", "gansu", "ningxia", "neimenggu", "shaanxi", "shanxi",
       "henan", "shandong"],
      [["qinghai", 98.20, 34.90], ["sichuan", 102.50, 33.50], ["gansu", 103.80, 36.10],
       ["ningxia", 106.40, 38.50], ["neimenggu", 109.80, 40.60], ["shaanxi", 110.40, 35.50],
       ["shanxi", 110.60, 36.10], ["henan", 115.60, 35.90], ["shandong", 117.00, 36.75]]),
    W("珠江", 1, 113.30, 23.10, 0,
      ["yunnan", "guizhou", "guangxi", "guangdong"],
      [["yunnan", 103.80, 25.50], ["guizhou", 104.90, 25.10],
       ["guangxi", 111.30, 23.50], ["guangdong", 113.30, 23.10]]),
    W("黑龙江", 1, 127.50, 50.20, 0,
      ["neimenggu", "heilongjiang"],
      [["neimenggu", 120.20, 50.20], ["heilongjiang", 127.50, 50.20]]),
    W("塔里木河", 1, 81.30, 40.55, 0, ["xinjiang"], [["xinjiang", 81.30, 40.55]]),
    W("雅鲁藏布江", 1, 94.60, 29.40, 0, ["xizang"], [["xizang", 94.60, 29.40]]),
    W("澜沧江", 1, 100.80, 22.00, 0,
      ["qinghai", "xizang", "yunnan"],
      [["qinghai", 95.30, 32.90], ["xizang", 97.20, 31.10], ["yunnan", 100.80, 22.00]]),
    W("鄱阳湖", 0, 116.35, 29.12, 0, ["jiangxi"], [["jiangxi", 116.35, 29.12]]),
    W("洞庭湖", 0, 112.90, 29.20, 0, ["hunan"], [["hunan", 112.90, 29.20]]),
    W("太湖", 0, 120.20, 31.20, 0,
      ["jiangsu", "zhejiang"],
      [["jiangsu", 120.25, 31.25], ["zhejiang", 120.09, 30.87]]),
    W("青海湖", 0, 100.20, 36.90, 0, ["qinghai"], [["qinghai", 100.20, 36.90]]),
]

# ---------------- rank 1：省级（省视图显示）----------------
RANK1 = [
    W("松花江", 1, 126.60, 45.80, 1,
      ["jilin", "heilongjiang", "neimenggu"],
      [["jilin", 126.55, 43.84], ["heilongjiang", 126.60, 45.80], ["neimenggu", 124.50, 49.40]]),
    W("淮河", 1, 117.30, 32.90, 1,
      ["henan", "anhui", "jiangsu"],
      [["henan", 115.30, 32.45], ["anhui", 117.30, 32.90], ["jiangsu", 119.00, 33.60]]),
    W("海河", 1, 117.20, 39.15, 1,
      ["beijing", "tianjin", "hebei", "shanxi"],
      [["beijing", 116.40, 39.90], ["tianjin", 117.20, 39.15],
       ["hebei", 114.50, 38.05], ["shanxi", 112.50, 37.85]]),
    W("辽河", 1, 122.50, 41.20, 1,
      ["liaoning", "jilin", "neimenggu"],
      [["liaoning", 122.50, 41.20], ["jilin", 124.80, 43.10], ["neimenggu", 122.30, 43.60]]),
    W("怒江", 1, 98.85, 25.85, 1,
      ["xizang", "yunnan"],
      [["xizang", 92.50, 31.50], ["yunnan", 98.85, 25.85]]),
    W("京杭大运河", 1, 116.60, 35.40, 1,
      ["beijing", "tianjin", "hebei", "shandong", "jiangsu", "zhejiang"],
      [["beijing", 116.70, 39.90], ["tianjin", 117.20, 39.10], ["hebei", 116.80, 38.30],
       ["shandong", 116.60, 35.40], ["jiangsu", 119.40, 32.40], ["zhejiang", 120.15, 30.25]]),
    W("乌苏里江", 1, 132.98, 45.77, 1, ["heilongjiang"], [["heilongjiang", 132.98, 45.77]]),
    W("鸭绿江", 1, 124.40, 40.10, 1,
      ["liaoning", "jilin"],
      [["liaoning", 124.40, 40.10], ["jilin", 126.40, 41.90]]),
    W("闽江", 1, 119.30, 26.10, 1, ["fujian"], [["fujian", 119.30, 26.10]]),
    W("钱塘江", 1, 120.15, 30.20, 1,
      ["zhejiang", "anhui"],
      [["zhejiang", 120.15, 30.20], ["anhui", 118.40, 29.70]]),
    W("湘江", 1, 112.92, 28.20, 1, ["hunan"], [["hunan", 112.92, 28.20]]),
    W("赣江", 1, 115.90, 28.60, 1, ["jiangxi"], [["jiangxi", 115.90, 28.60]]),
    W("汉江", 1, 112.10, 32.00, 1,
      ["shaanxi", "hubei"],
      [["shaanxi", 107.00, 33.10], ["hubei", 112.10, 32.00]]),
    W("渭河", 1, 108.90, 34.40, 1,
      ["gansu", "shaanxi"],
      [["gansu", 105.70, 34.60], ["shaanxi", 108.90, 34.40]]),
    W("汾河", 1, 112.50, 37.80, 1, ["shanxi"], [["shanxi", 112.50, 37.80]]),
    W("岷江", 1, 103.80, 29.60, 1, ["sichuan"], [["sichuan", 103.80, 29.60]]),
    W("嘉陵江", 1, 106.55, 29.56, 1,
      ["shaanxi", "gansu", "sichuan", "chongqing"],
      [["shaanxi", 106.50, 33.60], ["gansu", 104.90, 33.40],
       ["sichuan", 106.10, 30.80], ["chongqing", 106.55, 29.56]]),
    W("雅砻江", 1, 101.70, 26.60, 1,
      ["qinghai", "sichuan"],
      [["qinghai", 97.30, 33.60], ["sichuan", 101.70, 26.60]]),
    W("洪泽湖", 0, 118.60, 33.30, 1, ["jiangsu"], [["jiangsu", 118.60, 33.30]]),
    W("巢湖", 0, 117.55, 31.55, 1, ["anhui"], [["anhui", 117.55, 31.55]]),
    W("呼伦湖", 0, 117.35, 48.95, 1, ["neimenggu"], [["neimenggu", 117.35, 48.95]]),
    W("纳木错", 0, 90.60, 30.70, 1, ["xizang"], [["xizang", 90.60, 30.70]]),
    W("博斯腾湖", 0, 87.00, 41.95, 1, ["xinjiang"], [["xinjiang", 87.00, 41.95]]),
    W("丹江口水库", 0, 111.50, 32.55, 1,
      ["hubei", "henan"],
      [["hubei", 111.50, 32.55], ["henan", 111.49, 33.12]]),
    W("密云水库", 0, 117.05, 40.50, 1, ["beijing"], [["beijing", 117.05, 40.50]]),
]

# ---------------- rank 2：地方级（推近后显示）----------------
RANK2 = [
    W("滇池", 0, 102.65, 24.85, 2, ["yunnan"], [["yunnan", 102.65, 24.85]]),
    W("洱海", 0, 100.20, 25.75, 2, ["yunnan"], [["yunnan", 100.20, 25.75]]),
    W("抚仙湖", 0, 102.90, 24.60, 2, ["yunnan"], [["yunnan", 102.90, 24.60]]),
    W("泸沽湖", 0, 100.80, 27.70, 2, ["yunnan"], [["yunnan", 100.80, 27.70]]),
    W("白洋淀", 0, 115.95, 38.93, 2, ["hebei"], [["hebei", 115.95, 38.93]]),
    W("微山湖", 0, 117.10, 34.80, 2, ["shandong"], [["shandong", 117.10, 34.80]]),
    W("千岛湖", 0, 119.00, 29.60, 2, ["zhejiang"], [["zhejiang", 119.00, 29.60]]),
    W("镜泊湖", 0, 128.60, 43.90, 2, ["heilongjiang"], [["heilongjiang", 128.60, 43.90]]),
    W("五大连池", 0, 126.20, 48.60, 2, ["heilongjiang"], [["heilongjiang", 126.20, 48.60]]),
    W("赛里木湖", 0, 81.20, 44.60, 2, ["xinjiang"], [["xinjiang", 81.20, 44.60]]),
    W("喀纳斯湖", 0, 87.00, 48.70, 2, ["xinjiang"], [["xinjiang", 87.00, 48.70]]),
    W("艾比湖", 0, 82.80, 44.90, 2, ["xinjiang"], [["xinjiang", 82.80, 44.90]]),
    W("乌梁素海", 0, 108.80, 40.90, 2, ["neimenggu"], [["neimenggu", 108.80, 40.90]]),
    W("长白山天池", 0, 128.06, 42.00, 2, ["jilin"], [["jilin", 128.06, 42.00]]),
    W("兴凯湖", 0, 132.40, 45.00, 2, ["heilongjiang"], [["heilongjiang", 132.40, 45.00]]),
    W("高邮湖", 0, 119.40, 32.75, 2,
      ["jiangsu", "anhui"],
      [["jiangsu", 119.40, 32.75], ["anhui", 118.95, 32.70]]),
    W("东平湖", 0, 116.20, 35.95, 2, ["shandong"], [["shandong", 116.20, 35.95]]),
    W("松花湖", 0, 126.80, 43.70, 2, ["jilin"], [["jilin", 126.80, 43.70]]),
    W("乌伦古湖", 0, 87.30, 47.20, 2, ["xinjiang"], [["xinjiang", 87.30, 47.20]]),
    W("西湖", 0, 120.14, 30.24, 2, ["zhejiang"], [["zhejiang", 120.14, 30.24]]),
    W("南渡江", 1, 110.20, 19.90, 2, ["hainan"], [["hainan", 110.20, 19.90]]),
    W("浊水溪", 1, 120.65, 23.80, 2, ["taiwan"], [["taiwan", 120.65, 23.80]]),
    W("黄浦江", 1, 121.47, 31.20, 2, ["sh"], [["sh", 121.47, 31.20]]),
    W("乌江", 1, 107.40, 29.70, 2,
      ["guizhou", "chongqing"],
      [["guizhou", 108.25, 27.90], ["chongqing", 107.40, 29.70]]),
    W("沅江", 1, 111.70, 29.00, 2,
      ["guizhou", "hunan"],
      [["guizhou", 107.95, 26.60], ["hunan", 111.70, 29.00]]),
]


def main():
    items = RANK0 + RANK1 + RANK2

    # 已知省份代码（views.json filter.provinces ∪ spots.json prov）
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
    names = set()
    for w in items:
        if w["name"] in names:
            bad.append((w["name"], "duplicate name"))
        names.add(w["name"])
        if w["kind"] not in (0, 1):
            bad.append((w["name"], "bad kind %r" % w["kind"]))
        if w["rank"] not in (0, 1, 2):
            bad.append((w["name"], "bad rank %r" % w["rank"]))
        if not (73.0 <= w["lon"] <= 136.0 and 18.0 <= w["lat"] <= 54.0):
            bad.append((w["name"], "coord out of range %s,%s" % (w["lon"], w["lat"])))
        if not w["provs"]:
            bad.append((w["name"], "empty provs"))
        for p in w["provs"]:
            if p not in known:
                bad.append((w["name"], "unknown prov " + p))
        if len(w["provs"]) > 1:
            rp = set(r[0] for r in w["reps"])
            for p in w["provs"]:
                if p not in rp:
                    bad.append((w["name"], "missing rep for " + p))
        for r in w["reps"]:
            if len(r) != 3 or r[0] not in w["provs"]:
                bad.append((w["name"], "bad rep " + str(r)))

    rank_counts = {str(k): sum(1 for w in items if w["rank"] == k) for k in (0, 1, 2)}
    kind_counts = {"lake": sum(1 for w in items if w["kind"] == 0),
                   "river": sum(1 for w in items if w["kind"] == 1)}
    prov_cov = {}
    for w in items:
        for p in w["provs"]:
            prov_cov[p] = prov_cov.get(p, 0) + 1

    out_obj = {
        "meta": {
            "generatedBy": "build_cn/make_cn_water.py（N3，2026-12-20）",
            "note": "全国主要水系名称（湖泊 kind=0 / 河流 kind=1）：WGS84 代表点，公开地理资料人工整理；"
                    "rank 0 地标级（全国总览常显）/ 1 省级 / 2 地方级；provs = 省份代码数组；"
                    "reps = 跨省水体各省代表点 [[prov, lon, lat], …]（遮罩重投影用）。",
            "total": len(items),
            "rankCounts": rank_counts,
            "kindCounts": kind_counts,
        },
        "items": items,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, ensure_ascii=False, indent=1)

    report = {
        "at": datetime.datetime.now().isoformat(timespec="seconds"),
        "out": OUT,
        "bytes": os.path.getsize(OUT),
        "total": len(items),
        "rankCounts": rank_counts,
        "kindCounts": kind_counts,
        "provCounts": dict(sorted(prov_cov.items())),
        "unknownOrBad": bad,
        "knownProvCount": len(known),
    }
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    print("[water] total=%d ranks=%s kinds=%s provs=%d" %
          (len(items), rank_counts, kind_counts, len(prov_cov)))
    print("[water] output %s (%.1f KB)" % (OUT, os.path.getsize(OUT) / 1024))
    if bad:
        print("!! 校验失败:", bad)
        sys.exit("!! 水系数据校验失败")


if __name__ == "__main__":
    main()
