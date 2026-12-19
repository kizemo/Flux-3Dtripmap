"""生成河南版 data_hn/spots.json：
  数据源：roam 官方 A 级景区名录（河南 162 条）+ china-scenic-atlas 4A（河南 57 条）+ 手工补充未评级地标。
  - 坐标：来源为 GCJ-02，统一 gcj2wgs 转 WGS84（与 OSM/Esri 底图一致）
  - 车程：郑州中心（113.6600, 34.7550）出发，公路里程≈直线*1.25、均速 90km/h、+10 分钟缓冲
  - 层级：A ≤60min / B 60–120 / C 120–210 / D >210
"""
import json
import math
import os
import re

B = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(B)
ATTR = os.path.join(B, "cache", "attractions")
OUT = os.path.join(ROOT, "regions", "henan", "spots.json")
EXTRA = os.path.join(B, "extra_hn_spots.json")   # 手工补充知名景区（WGS84 近似坐标，非来源转换）
ORIGIN = {"name": "郑州市中心（二七广场）", "lat": 34.7550, "lon": 113.6600}


def gcj2wgs(lng, lat):
    a = 6378245.0
    ee = 0.00669342162296594323

    def tlat(x, y):
        r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        r += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
        return r

    def tlon(x, y):
        r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
        return r

    dlat = tlat(lng - 105.0, lat - 35.0)
    dlon = tlon(lng - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - ee * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (a / sqrtmagic * math.cos(radlat) * math.pi)
    return round(lng * 2 - (lng + dlon), 5), round(lat * 2 - (lat + dlat), 5)


def hav_km(lon1, lat1, lon2, lat2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def drive_min(lon, lat):
    km = hav_km(ORIGIN["lon"], ORIGIN["lat"], lon, lat)
    return max(10, int(round(km * 1.25 / 90.0 * 60.0 + 10.0)))


def tier_of(m):
    if m <= 60:
        return "A"
    if m <= 120:
        return "B"
    if m <= 210:
        return "C"
    return "D"


CITY_SHORT = {
    "郑州市": "郑州", "开封市": "开封", "洛阳市": "洛阳", "平顶山市": "平顶山", "安阳市": "安阳",
    "鹤壁市": "鹤壁", "新乡市": "新乡", "焦作市": "焦作", "濮阳市": "濮阳", "许昌市": "许昌",
    "漯河市": "漯河", "三门峡市": "三门峡", "南阳市": "南阳", "商丘市": "商丘", "信阳市": "信阳",
    "周口市": "周口", "驻马店市": "驻马店", "济源市": "济源",
}

NAME_OVERRIDES = {
    "中原大佛景区": "中原大佛",
    "中国西峡恐龙遗迹园": "西峡恐龙遗迹园",
    "云台山景区": "云台山",
    "信阳市鸡公山景区": "鸡公山",
    "周口市太昊伏羲陵文化旅游区": "太昊陵",
    "商丘市芒砀山汉文化旅游景区": "芒砀山",
    "太行大峡谷景区": "太行大峡谷",
    "尧山风景区": "尧山",
    "嵩山少林景区": "少林寺",
    "开封市清明上河园景区": "清明上河园",
    "新乡市八里沟景区": "八里沟",
    "新乡市宝泉旅游区": "宝泉",
    "殷墟宫殿宗庙遗址": "殷墟",
    "洛阳市白云山景区": "白云山",
    "洛阳市龙潭大峡谷景区": "龙潭大峡谷",
    "洛阳市龙门石窟景区": "龙门石窟",
    "神农山景区": "神农山",
    "红旗渠景区": "红旗渠",
    "老君山景区": "老君山",
    "老界岭旅游度假风景区": "老界岭",
    "青天河景区": "青天河",
    "驻马店市嵖岈山旅游景区": "嵖岈山",
    "鸡冠洞景区": "鸡冠洞",
    "河南省洛阳市白马寺": "白马寺",
    "灵宝市函谷关历史文化旅游区": "函谷关",
    "黄河小浪底水利枢纽风景区": "小浪底",
    "开封龙亭公园": "龙亭",
    "开封市铁塔公园": "铁塔公园",
    "三门峡市虢国博物馆": "虢国博物馆",
    "周口市关帝庙景区": "周口关帝庙",
    "周口野生动物世界": "周口野生动物园",
    "开封市清明上河园景区": "清明上河园",
    "贾湖遗址博物馆": "贾湖遗址",
    "賈湖遺址": "贾湖遗址",
    "平頂山博物館": "平顶山博物馆",
    "中國文字博物館": "中国文字博物馆",
    "北宋东京城遗址": "北宋东京城遗址",
    "道口镇街道": "道口古镇",
    "滑县道口古镇": "道口古镇",
    "滑县森林公园": "龙虎森林公园",  # 官方/当地别称「龙虎省级森林公园」（滑县林场），避免剥成纯通用名「森林公园」
    "许昌灞陵桥景区": "灞陵桥",
    "许慎墓": "许慎墓",
    "社旗山陕会馆": "社旗山陕会馆",
    "汤阴岳飞庙": "岳飞庙",
    "影?" : "影",
}

SKIP_ROAM = {
    "殷墟王陵遗址",  # 与殷墟同一遗址区，合并
    "文化艺术中心", "樱花园", "南海公园", "博爱公园", "宁城公园", "龙泉湖公园景区",
    "袁家山(吕祖庙))", "天中山文化园景区",
}

# 手工补充：未评级/游憩地标（坐标为 WGS84）
MANUAL = [
    dict(name="只有河南·戏剧幻城", city="郑州", area="中牟县", lon=113.935, lat=34.758, level=None, tag="文化演艺",
         spot="建业打造的沉浸式戏剧聚落群，56 个格子空间上演多场河南主题剧目，夯土墙与麦田景观极具视觉冲击。",
         tips="位于郑州国际文化创意产业园，距市区约 40 分钟车程；建议预留 4–6 小时并提前在线购票选场次。"),
    dict(name="建业电影小镇", city="郑州", area="中牟县", lon=113.895, lat=34.785, level=None, tag="主题乐园",
         spot="以民国电影场景为主题的沉浸式电影小镇，适合拍照与观演。",
         tips="与只有河南·戏剧幻城、方特同处中牟文旅片区，可串游一日。"),
    dict(name="郑州黄河风景名胜区", city="郑州", area="惠济区", lon=113.526, lat=34.950, level="4A", tag="山水自然",
         spot="黄河中下游分界处一带的滨河风景区，炎黄二帝巨型塑像与五龙峰是标志性景点。",
         tips="沿黄河大堤自驾或乘公交直达；春季踏青与秋季观河最佳。"),
    dict(name="商丘古城", city="商丘", area="睢阳区", lon=115.605, lat=34.385, level=None, tag="人文古迹",
         spot="保存完好的明清古城格局，城墙、护城河与八卦城水系环绕，城内古迹众多。",
         tips="与应天书院、阏伯台同城可串游；傍晚登城墙看落日。"),
    dict(name="浚县古城", city="鹤壁", area="浚县", lon=114.555, lat=35.665, level=None, tag="人文古迹",
         spot="大运河畔的历史文化名城，古城墙与大伾山、浮丘山南北相望，正月古庙会闻名中原。",
         tips="农历正月古庙会人潮最盛；平日游览更从容。"),
    dict(name="曹丞相府", city="许昌", area="魏都区", lon=113.826, lat=34.035, level=None, tag="人文古迹",
         spot="以三国曹魏文化为主题的景区，展示曹操在许昌的丞相府历史。",
         tips="与灞陵桥、春秋楼同城，适合三国主题一日游。"),
    dict(name="老子故里", city="周口", area="鹿邑县", lon=115.480, lat=33.860, level=None, tag="人文古迹",
         spot="老子出生地，太清宫与老君台是核心古迹，道教文化氛围浓厚。",
         tips="位于鹿邑县城东；初一十五香客较多。"),
    dict(name="桐柏山淮源", city="南阳", area="桐柏县", lon=113.400, lat=32.350, level=None, tag="山水自然",
         spot="千里淮河发源地，太白顶与云台禅寺所在的山水景区。",
         tips="山区弯道多，自驾注意结冰季路况。"),
    dict(name="五龙口", city="济源", area="五龙口镇", lon=112.990, lat=35.120, level=None, tag="山水自然",
         spot="太行山南麓的猕猴自然保护区与峡谷风光，温泉资源丰富。",
         tips="与王屋山同属济源太行山线路，可安排两日游。"),
    dict(name="济渎庙", city="济源", area="济水街道", lon=112.600, lat=35.100, level=None, tag="人文古迹",
         spot="祭祀古济水的皇家庙宇，保存有河南最古老的木结构建筑之一。",
         tips="位于济源市区北侧，可与王屋山同线游览。"),
    dict(name="西九华山", city="信阳", area="固始县", lon=115.800, lat=31.780, level=None, tag="山水自然",
         spot="豫皖交界的山林景区，竹海、茶园与峡谷瀑布交错。",
         tips="与固始根亲文化景点可串游，春季采茶季最佳。"),
    dict(name="灵山风景区", city="信阳", area="罗山县", lon=114.223, lat=31.897, level=None, tag="山水自然",
         spot="豫南名山与千年灵山寺所在地，山峦叠翠、香火兴盛。",
         tips="距信阳市区约 1 小时车程，适合与鸡公山组合。"),
]

TOP_EN = {
    "少林寺": "Shaolin Temple", "龙门石窟": "Longmen Grottoes", "云台山": "Yuntai Mountain",
    "清明上河园": "Millennium City Park", "殷墟": "Yinxu Ruins", "红旗渠": "Red Flag Canal",
    "太行大峡谷": "Taihang Grand Canyon", "老君山": "Laojun Mountain", "白云山": "Baiyun Mountain",
    "龙潭大峡谷": "Longtan Grand Canyon", "嵖岈山": "Chaya Mountain", "八里沟": "Baligou",
    "宝泉": "Baoquan", "鸡公山": "Jigong Mountain", "芒砀山": "Mangdang Mountain",
    "太昊陵": "Taihao Mausoleum", "尧山": "Yaoshan", "中原大佛": "Spring Temple Buddha",
    "王屋山": "Wangwu Mountain", "关林": "Guanlin Temple", "白马寺": "White Horse Temple",
    "小浪底": "Xiaolangdi Dam", "函谷关": "Hangu Pass", "南湾湖": "Nanwan Lake",
    "南湾水库": "Nanwan Lake", "郑州黄河风景名胜区": "Zhengzhou Yellow River Scenic Area",
    "只有河南·戏剧幻城": "Unique Henan", "商丘古城": "Shangqiu Ancient City",
    "浚县古城": "Xunxian Ancient City", "洛邑古城": "Luoyi Ancient City",
    "老界岭": "Laojieling", "神农山": "Shennong Mountain", "青天河": "Qingtian River",
    "鸡冠洞": "Jiguan Cave", "重渡沟": "Chongdugou", "万仙山": "Wanxian Mountain",
    "宝天曼": "Baotianman", "内乡县衙": "Neixiang County Government Office",
}

SUFFIXES = ["文化旅游区", "旅游度假风景区", "旅游景区", "风景名胜区", "生态旅游区", "旅游区", "风景区", "景区"]
CITY_PREFIX = [c + "市" for c in CITY_SHORT.values()] + ["河南省"]


def clean_name(raw, city_short, area=""):
    n = NAME_OVERRIDES.get(raw, raw)
    n = n.strip()
    for c in CITY_PREFIX:
        if n.startswith(c) and len(n) > len(c) + 1:
            n = n[len(c):]
            break
    if city_short and n.startswith(city_short) and len(n) > len(city_short) + 2 and n not in ("郑州黄河风景名胜区",):
        rest = n[len(city_short):]
        if not rest.startswith("市"):
            n = rest
    for suf in SUFFIXES:
        if n.endswith(suf) and len(n) > len(suf) + 1:
            n = n[:-len(suf)]
            break
    if area and len(area) >= 3 and n.startswith(area) and len(n) > len(area) + 1:
        # 区县前缀（如 滑县道口古镇）——仅当剥离后仍有 >=2 字
        n = n[len(area):]
    return n


def norm_key(name):
    s = re.sub(r"[\s·•\-—（）()《》\"'“”‘’]", "", name)
    for suf in ["旅游景区", "文化旅游区", "旅游区", "风景区", "景区", "博物馆", "遗址公园", "国家森林公园"]:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            s = s[:-len(suf)]
    return s


STOP = {"中", "小", "大", "山"}


def guess_tag(name, atlas_cat=None):
    if atlas_cat in ("文化遗产",):
        return "人文古迹"
    if any(k in name for k in ("峡谷", "山", "峰", "谷", "瀑布", "湖", "河", "水库", "沟", "洞", "岭", "森林", "湿地", "湾", "源")):
        return "山水自然"
    if any(k in name for k in ("寺", "庙", "宫", "陵", "遗址", "故城", "书院", "会馆", "衙", "殿", "博物馆", "纪念馆", "塔", "观", "祠", "关", "城墙", "古城", "古镇", "庄园", "陵园", "庙会", "城址", "窑")):
        return "人文古迹"
    if any(k in name for k in ("方特", "欢乐世界", "动物", "海洋", "园", "幻城", "小镇", "电影", "园博园")):
        return "主题乐园"
    return "风景名胜"


def main():
    r = json.load(open(os.path.join(ATTR, "roam_attractions_henan.json"), encoding="utf-8"))
    a = json.load(open(os.path.join(ATTR, "atlas_spots-4a_henan.json"), encoding="utf-8"))
    rl = r if isinstance(r, list) else r.get("rows") or r.get("data") or r.get("spots")
    al = a if isinstance(a, list) else a.get("rows") or a.get("data") or a.get("spots")

    records = []
    seen_keys = {}

    def add(rec, near_only=False):
        k = norm_key(rec["name"])
        # 名称包含去重 / 同城 2.5km 内同名近名去重
        # near_only=True（手工补充景区）：只认同名，或「同城 8km 内」的包含关系，
        # 避免「古灵山」被信阳「灵山」这类跨城子串误杀
        for i, old in enumerate(records):
            ok = norm_key(old["name"])
            same = rec["city"] == old["city"]
            d = hav_km(rec["lon"], rec["lat"], old["lon"], old["lat"]) if same else 1e9
            if near_only:
                # 包含关系需两侧都 ≥3 字（norm_key 剥掉「博物馆」后「洛阳博物馆」会变成 2 字「洛阳」，
                # 不能再与同城其它「洛阳…」条目做子串判重）
                if k == ok or (same and d < 8.0 and len(k) >= 3 and len(ok) >= 3 and (k in ok or ok in k)):
                    if _lv_rank(rec["level"]) > _lv_rank(old["level"]):
                        rec["_had_level"] = "1"
                        records[i] = rec
                    return False
                continue
            if k == ok or (len(k) >= 2 and len(ok) >= 2 and (k in ok or ok in k)):
                if len(records[i].get("_had_level", 0)) and _lv_rank(rec["level"]) > _lv_rank(old["level"]):
                    # 高等级覆盖低等级，但保留高等级坐标
                    rec["_had_level"] = "1"
                    records[i] = rec
                return False
            if same and d < 2.5 and (k[:2] in ok or ok[:2] in k):
                if _lv_rank(rec["level"]) > _lv_rank(old["level"]):
                    records[i] = rec
                return False
        rec["_had_level"] = "1"
        records.append(rec)
        return True

    for x in rl:
        raw = x.get("name", "")
        if not raw or raw in SKIP_ROAM:
            continue
        city = CITY_SHORT.get(x.get("city", ""), x.get("city", "").replace("市", ""))
        if city not in CITY_SHORT.values():
            continue
        area = x.get("district", "") or ""
        nm = clean_name(raw, city, area)
        lng, lat = gcj2wgs(float(x["lng"]), float(x["lat"]))
        lv = x.get("level")
        level = {5: "5A", 4: "4A", 3: "3A", 2: "2A", 1: "1A"}.get(lv, None)
        add(dict(name=nm, raw=raw, city=city, area=area, lon=lng, lat=lat, level=level,
                 lvConf="high", tag=guess_tag(nm), source="roam"))

    for x in al:
        raw = x.get("name", "")
        if not raw:
            continue
        city = (x.get("city") or "").replace("市", "")
        if city not in CITY_SHORT.values():
            continue
        nm = clean_name(raw, city)
        # atlas 坐标为 GCJ-02
        lng, lat = gcj2wgs(float(x["lng"]), float(x["lat"]))
        level = "4A" if str(x.get("level", "")).upper().startswith("4A") else None
        add(dict(name=nm, raw=raw, city=city, area="", lon=lng, lat=lat, level=level,
                 lvConf="medium", tag=guess_tag(nm, x.get("category")),
                 desc=(x.get("desc") or "").strip(), source="atlas"))

    for m in MANUAL:
        nm = clean_name(m["name"], m["city"])
        add(dict(name=nm, raw=m["name"], city=m["city"], area=m["area"], lon=m["lon"], lat=m["lat"],
                 level=m["level"], lvConf="high" if m["level"] else "low", tag=m["tag"],
                 desc=m["spot"], tips=m["tips"], source="manual"))

    # 手工补充知名景区（build_hn/extra_hn_spots.json）：坐标已是 WGS84 近似值，不再做 GCJ→WGS 转换；
    # 名称直接用原名（不做 clean_name，避免「南阳府衙」被剥成「府衙」；运行时显示名由 app.js NAME_FIX 兜底）
    extra_list = json.load(open(EXTRA, encoding="utf-8")) if os.path.exists(EXTRA) else []
    for x in extra_list:
        nm = x["name"]
        add(dict(name=nm, raw=nm, city=x["city"], area=x.get("area", ""), lon=x["lon"], lat=x["lat"],
                 level=x.get("level"), lvConf="high" if x.get("level") else "low",
                 tag=x.get("tag") or guess_tag(nm), desc=x.get("spot", ""), tips=x.get("tips", ""),
                 source="extra"), near_only=True)

    # 最终整形
    spots = []
    seen_ids = set()
    for i, rec in enumerate(records):
        m = drive_min(rec["lon"], rec["lat"])
        tier = tier_of(m)
        nm = rec["name"]
        base = TOP_EN.get(nm)
        en = base or nm
        slug = en.lower().replace(" ", "-").replace("·", "-") if base else None
        if slug:
            sid = "hn-" + re.sub(r"[^a-z0-9\-]", "", slug)
        else:
            sid = "hn-%03d" % (i + 1)
        while sid in seen_ids:
            sid += "x"
        seen_ids.add(sid)
        area = rec.get("area") or ""
        desc = rec.get("desc") or ""
        tag = rec.get("tag") or "风景名胜"
        if not desc:
            lv_txt = rec["level"] + "级旅游景区" if rec["level"] else "当地代表性景点"
            desc = f"{nm}位于{rec['city']}{area or ''}，是{lv_txt}，以{tag}特色著称。"
        tips = rec.get("tips") or f"建议自驾或乘高铁至{rec['city']}后转景区交通；节假日提前线上预约购票，春秋两季气候最宜出游。"
        area_field = area
        if not area_field:
            area_field = rec["city"]
        if not rec["level"]:
            area_field = f"未评级（{area_field}）"
        spots.append({
            "id": sid, "name": nm, "en": en,
            "lat": rec["lat"], "lon": rec["lon"],
            "city": rec["city"], "level": rec["level"], "area": area_field,
            "lvConf": rec["lvConf"], "tier": tier, "driveMin": m,
            "tag": tag, "spot": desc, "tips": tips,
            "q": [nm, f"{nm} {rec['city']}", f"{nm} 旅游攻略"],
            "_raw": rec.get("raw", ""), "_source": rec.get("source", ""),
        })
    # 去掉内部字段
    for s in spots:
        s.pop("_raw", None)
        s.pop("_source", None)
    spots.sort(key=lambda s: (s["driveMin"], s["name"]))
    tiers = {
        "A": {"name": "近程 · ≤1h", "color": "#f4a261", "height": 3.4, "desc": "郑州及近郊，半日可达"},
        "B": {"name": "中程 · 1–2h", "color": "#2a9d8f", "height": 2.6, "desc": "开封·洛阳·新乡·许昌等环郑城市"},
        "C": {"name": "远程 · 2–3.5h", "color": "#4d8fce", "height": 2.0, "desc": "安阳·三门峡·南阳·商丘·信阳"},
        "D": {"name": "极限 · 3.5h+", "color": "#9a6fb8", "height": 1.5, "desc": "豫南/豫东南远端（固始·商城等）"},
    }
    out = {
        "meta": {
            "origin": {"name": ORIGIN["name"], "lat": ORIGIN["lat"], "lon": ORIGIN["lon"]},
            "note": "driveMin 为郑州市中心出发、单程自驾的估算分钟数（直线里程×1.25 折算公路里程，均速 90km/h，+10min 出入城缓冲），非实时路况。",
            "merge": {
                "generatedBy": "build_hn/make_spots_hn.py",
                "sources": ["roam 官方 A 级景区名录（河南）", "china-scenic-atlas 4A（河南，GCJ→WGS）", "手工补充未评级地标", "手工补充知名景区/博物馆（build_hn/extra_hn_spots.json，WGS84 近似坐标，等级未逐一联网核验）"],
                "total": len(spots),
                "levels": {k: sum(1 for s in spots if (s["level"] or "无") == k) for k in ("5A", "4A", "3A", "2A", "1A", "无")},
                "cities": len(set(s["city"] for s in spots)),
                "driveModel": {"a": 10.0, "b": 0.8333, "note": "min = 10 + havKm(郑州)*1.25/90*60"},
                "coordNote": "所有坐标统一为 WGS84（来源 GCJ-02 已转换）",
            },
        },
        "tiers": tiers,
        "spots": spots,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    cnt = Counter(s["city"] for s in spots)
    lvc = Counter(s["level"] or "无" for s in spots)
    tc = Counter(s["tier"] for s in spots)
    print(f"[spots] total={len(spots)} cities={len(cnt)} levels={dict(lvc)} tiers={dict(tc)}", flush=True)
    print("[spots] per city:", dict(cnt), flush=True)
    print("[spots] 5A:", [s["name"] for s in spots if s["level"] == "5A"], flush=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("SPOTS_DONE", flush=True)


def _lv_rank(lv):
    return {"5A": 5, "4A": 4, "3A": 3, "2A": 2, "1A": 1}.get(lv, 0)


if __name__ == "__main__":
    main()
