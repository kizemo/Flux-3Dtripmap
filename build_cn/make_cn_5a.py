# -*- coding: utf-8 -*-
"""生成全国 5A 名录资产（N4）：build_cn/cache/n4/final_5a.json → regions/cn/assets/5a_spots.json

用法：
    python build_cn/make_cn_5a.py

输入（cache 不入库）：
    build_cn/cache/n4/final_5a.json  359 条 {mctName, provName, prov, year, lon, lat, coordSrc}
输出：
    regions/cn/assets/5a_spots.json  入库资产，供 build_cn/merge_cn_spots.py 合并使用
"""
import io
import json
import os
import re
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "build_cn", "cache", "n4", "final_5a.json")
OUT = os.path.join(ROOT, "regions", "cn", "assets", "5a_spots.json")

# 省级行政区全称 → 省会 / 基准城市坐标（用于新 5A 站点的车程估算基准）
CAPITAL = {
    "beijing": ("北京", 116.4074, 39.9042), "tianjin": ("天津", 117.2009, 39.0842),
    "hebei": ("石家庄", 114.5149, 38.0428), "shanxi": ("太原", 112.5489, 37.8706),
    "neimenggu": ("呼和浩特", 111.7492, 40.8424), "liaoning": ("沈阳", 123.4315, 41.8057),
    "jilin": ("长春", 125.3235, 43.8171), "heilongjiang": ("哈尔滨", 126.5349, 45.8038),
    "sh": ("上海", 121.4737, 31.2304), "jiangsu": ("南京", 118.7969, 32.0603),
    "zhejiang": ("杭州", 120.1551, 30.2741), "anhui": ("合肥", 117.283, 31.861),
    "fujian": ("福州", 119.2965, 26.0745), "jiangxi": ("南昌", 115.8921, 28.6765),
    "shandong": ("济南", 117.1201, 36.6512), "henan": ("郑州", 113.6254, 34.7466),
    "hubei": ("武汉", 114.3054, 30.5931), "hunan": ("长沙", 112.9388, 28.2282),
    "guangdong": ("广州", 113.2644, 23.1291), "guangxi": ("南宁", 108.3665, 22.817),
    "hainan": ("海口", 110.3312, 20.0311), "chongqing": ("重庆", 106.5048, 29.5332),
    "sichuan": ("成都", 104.0657, 30.657), "guizhou": ("贵阳", 106.6302, 26.6477),
    "yunnan": ("昆明", 102.7123, 25.0406), "xizang": ("拉萨", 91.1322, 29.6604),
    "shaanxi": ("西安", 108.948, 34.2632), "gansu": ("兰州", 103.8236, 36.0581),
    "qinghai": ("西宁", 101.7782, 36.6171), "ningxia": ("银川", 106.2325, 38.4864),
    "xinjiang": ("乌鲁木齐", 87.6177, 43.7928),
}
# 已有基准点沿用 N1 口径
FIXED_REF = {
    "sh": ("上海市中心（人民广场）", 121.4737, 31.2304),
    "henan": ("郑州市中心（二七广场）", 113.6254, 34.7466),
}
PROV_SHORT = {
    "beijing": "北京", "tianjin": "天津", "hebei": "河北", "shanxi": "山西", "neimenggu": "内蒙古",
    "liaoning": "辽宁", "jilin": "吉林", "heilongjiang": "黑龙江", "sh": "上海", "jiangsu": "江苏",
    "zhejiang": "浙江", "anhui": "安徽", "fujian": "福建", "jiangxi": "江西", "shandong": "山东",
    "henan": "河南", "hubei": "湖北", "hunan": "湖南", "guangdong": "广东", "guangxi": "广西",
    "hainan": "海南", "chongqing": "重庆", "sichuan": "四川", "guizhou": "贵州", "yunnan": "云南",
    "xizang": "西藏", "shaanxi": "陕西", "gansu": "甘肃", "qinghai": "青海", "ningxia": "宁夏",
    "xinjiang": "新疆",
}
ETHNIC = ["蒙古", "维吾尔", "哈萨克", "柯尔克孜", "锡伯", "布依", "土家", "傈僳", "仡佬", "朝鲜", "哈尼",
          "纳西", "拉祜", "藏", "回", "满", "壮", "苗", "侗", "彝", "黎", "傣", "白", "羌", "佤", "瑶", "畲", "水"]
ETHNIC_RE = re.compile("(?:" + "|".join(ETHNIC) + r")(?:族|自治州)")
ADMIN_PRE = re.compile(r"^([\u4e00-\u9fff]{2,12}?)(市|地区|自治州|盟|县)")
STATE_PRE = re.compile(r"^([\u4e00-\u9fff]{2,5}?州)")
AUTONOMOUS = {"延边", "恩施", "湘西", "阿坝", "甘孜", "凉山", "黔东南", "黔西南", "黔南", "迪庆", "大理",
              "文山", "西双版纳", "临夏", "甘南", "海北", "海西", "海南", "黄南", "果洛", "玉树", "昌吉",
              "伊犁", "巴音郭楞", "博尔塔拉", "克孜勒苏", "红河", "德宏", "怒江", "楚雄"}
DISTRICT_PRE = re.compile(r"^([\u4e00-\u9fff]{2,4}区)")
DISTRICT_BAD = ("景区", "园区", "示范区", "保护区", "度假区", "游览区", "旅游区", "名胜区", "功能区")


def state_pref(s):
    m = STATE_PRE.match(s)
    if m and m.group(1)[:-1] in AUTONOMOUS and len(s) - len(m.group(1)) >= 2:
        return m.group(1)
    return None
PROV_LEVEL_PRE = re.compile(r"^(北京|天津|河北|山西|内蒙古|辽宁|吉林|黑龙江|上海|江苏|浙江|安徽|福建|江西|山东|河南|湖北|湖南|广东|广西|海南|重庆|四川|贵州|云南|西藏|陕西|甘肃|青海|宁夏|新疆)(?:省|市|壮族自治区|回族自治区|维吾尔自治区|自治区)")
GENERIC_SUFFIX = ["文化旅游景区", "文化旅游区", "生态旅游区", "旅游风景区", "风景旅游区", "风景名胜区", "旅游景区",
                  "旅游度假区", "休闲旅游区", "旅游区", "风景区", "景区"]
TAIL_WORDS = ["旅游", "文化", "休闲", "生态"]


def haversine_km(lon1, lat1, lon2, lat2):
    import math
    r = math.pi / 180
    dlat = (lat2 - lat1) * r
    dlon = (lon2 - lon1) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def short_pref(pref):
    """把地级行政区全称缩成地图常用简称：延边朝鲜族自治州→延边、巴音郭楞蒙古自治州→巴音郭楞。"""
    p = pref
    # 去掉民族名（仅识别「XX族 / XX自治州」，避免误伤 丽水 等含民族字的地名）
    m = ETHNIC_RE.search(p)
    if m and m.start() > 0:
        p = p[: m.start()]
        return p
    for suf in ["自治州", "地区", "盟", "州", "市", "县", "区"]:
        if p.endswith(suf) and len(p) - len(suf) >= 1:
            p = p[: -len(suf)]
            break
    return p or pref


def district_pref(s):
    m = DISTRICT_PRE.match(s)
    if not m:
        return None
    cand = m.group(1)
    if cand.endswith(DISTRICT_BAD):
        return None
    rest = s[len(cand):]
    if len(rest) < 2:
        return None
    return cand


def derive_city(mctName, prov):
    """从文旅部全称提取所在城市（前缀行政区），提取不到则回退省名简称。"""
    n = re.sub(r"[（(].*?[)）]", "", mctName or "").strip()
    if n.startswith("兵团"):
        rest = n[2:]
        mm = re.match(r"(.+?市)", rest)
        if mm:
            return mm.group(1)[:-1]
        ms = re.match(r"(.{1,4}师)", rest)
        if ms:
            return ms.group(1)
        return "兵团"
    # 先去掉省级前缀（如「湖北省武汉市东湖」）
    pm = PROV_LEVEL_PRE.match(n)
    if pm:
        n = n[pm.end():]
    has_prefix = bool(ADMIN_PRE.match(n))
    # 跨省联合条目：如「黄河壶口瀑布旅游区(陕西省延安市·山西省临汾市)」，按本省取对应城市
    pairs = re.findall(r"([\u4e00-\u9fff]{2,3})省([\u4e00-\u9fff]{2,6})市", mctName or "")
    if pairs and not has_prefix:
        for pn, city in pairs:
            if pn == PROV_SHORT.get(prov):
                return city
        return pairs[0][1]
    mm = ADMIN_PRE.match(n)
    if mm:
        return short_pref(mm.group(0))
    sp = state_pref(n)
    if sp:
        return short_pref(sp)
    dp = district_pref(n)
    if dp:
        return short_pref(dp)
    return PROV_SHORT.get(prov, prov)


def display_name(mctName, prov, city, provName):
    """去掉行政区前缀与通用后缀，得到地图短名。"""
    raw = mctName or ""
    par = re.search(r"[（(](.*?)[)）]", raw)
    n = re.sub(r"[（(].*?[)）]", "", raw).strip()
    if n.startswith("兵团"):
        n = re.sub(r"^兵团(?:.+?市|第?[^团]*?师|第[^团]+团)", "", n)
    else:
        pm = PROV_LEVEL_PRE.match(n)
        if pm and len(n) - pm.end() >= 2:
            n = n[pm.end():]
        for _ in range(3):
            mm = ADMIN_PRE.match(n)
            if mm and len(n) - len(mm.group(0)) >= 2:
                n = n[len(mm.group(0)):]
                continue
            sp = state_pref(n)
            if sp:
                n = n[len(sp):]
                continue
            dp = district_pref(n)
            if dp:
                n = n[len(dp):]
                continue
            break
    changed = True
    while changed:
        changed = False
        for suf in GENERIC_SUFFIX:
            if n.endswith(suf) and len(n) - len(suf) >= 2:
                n = n[: -len(suf)]
                changed = True
        for suf in TAIL_WORDS:
            if n.endswith(suf) and len(n) - len(suf) >= 2:
                n = n[: -len(suf)]
                changed = True
    if city and len(n) - len(city) >= 2 and n.startswith(city):
        n = n[len(city):]
    if "汉文化旅游" in raw and n.endswith("汉") and len(n) > 2:
        n = n[:-1]
    # 主体名被括号包住（如「宁德市（白水洋•鸳鸯溪）旅游景区」）时回退用括号内容
    if par and par.group(1).strip() and (len(n) < 2 or n in ("景区", "旅游", "风景区", "旅游景区", "景区旅游")):
        n = par.group(1).strip()
    return n or mctName


def main():
    raw = json.load(io.open(SRC, encoding="utf-8"))
    raw = [r for r in raw if r.get("lon") is not None and r.get("lat") is not None]
    assert len(raw) == 359, "expected 359, got %d" % len(raw)
    spots = []
    for i, r in enumerate(raw, 1):
        prov = r["prov"]
        prov_name = r["provName"]
        mct = r["mctName"]
        city = derive_city(mct, prov)
        name = display_name(mct, prov, city, prov_name)
        ref_name, ref_lon, ref_lat = FIXED_REF.get(prov) or (
            "所在省省会（%s）" % CAPITAL[prov][0], CAPITAL[prov][1], CAPITAL[prov][2])
        km = haversine_km(ref_lon, ref_lat, float(r["lon"]), float(r["lat"]))
        drive_min = max(5, int(round(km * 1.25 / 70.0 * 60.0)))
        spots.append({
            "id": "cn5a-%03d" % i,
            "name": name,
            "mctName": mct,
            "prov": prov,
            "provName": prov_name,
            "city": city,
            "year": str(r.get("year") or ""),
            "lon": round(float(r["lon"]), 6),
            "lat": round(float(r["lat"]), 6),
            "coordSrc": r.get("coordSrc") or "",
            "driveRef": ref_name,
            "driveMin": drive_min,
        })
    # 短名重复检查
    dupn = {k: v for k, v in Counter(s["name"] for s in spots).items() if v > 1}
    if dupn:
        for s in spots:
            if s["name"] in dupn:
                s["name"] = "%s（%s）" % (s["name"], PROV_SHORT.get(s["prov"], s["prov"]))
        dupn2 = {k: v for k, v in Counter(s["name"] for s in spots).items() if v > 1}
        if dupn2:
            for s in spots:
                if s["name"] in dupn2:
                    s["name"] = "%s·%s" % (s["city"], s["name"])
            dupn3 = {k: v for k, v in Counter(s["name"] for s in spots).items() if v > 1}
            if dupn3:
                raise SystemExit("duplicate display names remain: %s" % dupn3)
    cs = Counter(s["coordSrc"].split(":")[0] for s in spots)
    doc = {
        "meta": {
            "source": "中华人民共和国文化和旅游部 数据服务（rural?type=10 · 全国5A级旅游景区名录）",
            "sourceUrl": "https://sjfw.mct.gov.cn/site/dataservice/rural?type=10",
            "dataAsOf": "2025-03-11",
            "count": len(spots),
            "generatedBy": "build_cn/make_cn_5a.py",
            "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "coordSources": dict(cs),
            "coordNote": "坐标优先 Airmole/sight（官方名录镜像，318 条）→ tuansuwu/china-5a-scenic-areas（Wikipedia/OSM/Wikidata 坐标，373 条）→ 手动校核（乔家大院 Wikipedia；天山天池采用 Airmole 坐标，tuansuwu 该条约为 80.13E 坐标疑误）",
            "driveNote": "driveMin 为景点相对所属基准点的估算单程车程：sh/henan 沿用 N1 基准（人民广场/二七广场），其余各省以省会为基准，直线距离 ×1.25 / 70km·h⁻¹ 估算；tier 由 merge_cn_spots.py 统一重算。",
        },
        "spots": spots,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    print("[5a] count=%d bytes=%d coordSources=%s cities=%d" % (
        len(spots), os.path.getsize(OUT), dict(cs), len({s["city"] for s in spots})))
    print("sample:", [(s["id"], s["name"], s["city"], s["prov"], s["driveMin"]) for s in spots[:6]])
    print("city samples:", sorted({s["city"] for s in spots})[:40])
    prov = Counter(s["prov"] for s in spots)
    print("byProv:", dict(prov))


if __name__ == "__main__":
    main()
