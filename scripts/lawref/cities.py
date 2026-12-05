"""把地方性法规按「制定它的地市」归组。

 DLC 里每个省的地方法规都平铺在同一个目录里，既有省人大/省政府制定的，也有
 各市人大/市政府制定的。查询页要按地市二级分类，只能从法规名里认地市：

 - 名字以省名（含全称、自治区）开头的是省级法规；
 - 名字以某个地市名（去掉「市/自治州/地区/盟」等后缀的短名）开头的是该市法规；
 - 剩下的放进「未标注」，不猜。

地市清单来自 scripts/make_cities_geo.py 生成的 cities_geo.json。
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "cities_geo.json"

# 省份简称 → 行政区全称
PROVINCE_FULL = {
    "北京": "北京市", "天津": "天津市", "上海": "上海市", "重庆": "重庆市",
    "河北": "河北省", "山西": "山西省", "辽宁": "辽宁省", "吉林": "吉林省",
    "黑龙江": "黑龙江省", "江苏": "江苏省", "浙江": "浙江省", "安徽": "安徽省",
    "福建": "福建省", "江西": "江西省", "山东": "山东省", "河南": "河南省",
    "湖北": "湖北省", "湖南": "湖南省", "广东": "广东省", "海南": "海南省",
    "四川": "四川省", "贵州": "贵州省", "云南": "云南省", "陕西": "陕西省",
    "甘肃": "甘肃省", "青海": "青海省",
    "内蒙古": "内蒙古自治区", "广西": "广西壮族自治区",
    "西藏": "西藏自治区", "宁夏": "宁夏回族自治区", "新疆": "新疆维吾尔自治区",
}

MUNICIPALITIES = {"北京", "天津", "上海", "重庆"}

# 地市名去掉这些后缀得到短名；长的在前，先匹配长后缀
CITY_SUFFIXES = (
    "藏族羌族自治州", "蒙古族藏族自治州", "藏族苗族自治州", "土家族苗族自治州",
    "布依族苗族自治州", "苗族侗族自治州", "傣族景颇族自治州", "哈尼族彝族自治州",
    "壮族苗族自治州", "彝族自治州", "藏族自治州", "回族自治州", "蒙古自治州",
    "哈萨克自治州", "柯尔克孜自治州", "傈僳族自治州", "白族自治州", "自治州",
    "地区", "盟", "林区", "市",
)

_LEADING_JUNK = re.compile(r"^[「“‘『《【（(\s]+")

# 自治州去掉后缀后可能还带着民族名（如「延边朝鲜族自治州」），一并去掉
ETHNIC_GROUPS = (
    "维吾尔族", "蒙古族", "回族", "藏族", "苗族", "彝族", "壮族", "布依族",
    "朝鲜族", "满族", "侗族", "瑶族", "白族", "土家族", "哈尼族", "哈萨克族",
    "傣族", "黎族", "傈僳族", "佤族", "畲族", "高山族", "拉祜族", "水族",
    "东乡族", "纳西族", "景颇族", "柯尔克孜族", "土族", "达斡尔族", "仫佬族",
    "羌族", "布朗族", "撒拉族", "毛南族", "仡佬族", "锡伯族", "阿昌族", "普米族",
    "塔吉克族", "怒族", "乌孜别克族", "俄罗斯族", "鄂温克族", "德昂族", "保安族",
    "裕固族", "京族", "塔塔尔族", "独龙族", "鄂伦春族", "赫哲族", "门巴族",
    "珞巴族", "基诺族",
)


def short_city(name: str) -> str:
    """「延边朝鲜族自治州」→「延边」；「大兴安岭地区」→「大兴安岭」。"""
    for suffix in sorted(CITY_SUFFIXES, key=len, reverse=True):
        if suffix == "自治州":
            continue  # 留到下面连民族名一起去掉，如「延边朝鲜族自治州」
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    if name.endswith("自治州") and len(name) > len("自治州"):
        base = name[: -len("自治州")]
        base = re.sub(rf"(?:{'|'.join(ETHNIC_GROUPS)})$", "", base)
        return base or name
    return name


@lru_cache(maxsize=1)
def _index() -> dict[str, list[tuple[str, str]]]:
    """省份 → [(短名, 全名)]，短名长的排在前面，便于最长匹配。"""
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    index: dict[str, list[tuple[str, str]]] = {}
    for province, block in raw.items():
        pairs = []
        for city in block["cities"]:
            full = city["name"]
            short = "" if block.get("municipality") else short_city(full)
            if short:
                pairs.append((short, full))
        pairs.sort(key=lambda pair: (-len(pair[0]), pair[1]))
        index[province] = pairs
    return index


def cities_of(province: str) -> list[str]:
    """这个省的地市全名，按地图上的顺序（即数据文件里的顺序）。"""
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    block = raw.get(province)
    return [city["name"] for city in block["cities"]] if block else []


def assign(name: str, province: str) -> str:
    """法规名 → 地市全名；省级法规返回「__province__」，认不出返回「__other__」。"""
    if province in MUNICIPALITIES:
        return "__province__"
    core = _LEADING_JUNK.sub("", (name or "").strip())
    full_name = PROVINCE_FULL.get(province)
    if full_name and core.startswith(full_name):
        return "__province__"
    # 「河北省」「广西壮族自治区」「宁夏回族自治区」这类不带「省」的写法
    if core.startswith(province + "省") or core.startswith(province + "自治区"):
        return "__province__"
    # 中国（X）自由贸易试验区、X 自贸区一类的省级事项
    if core.startswith("中国（") or core.startswith("中国("):
        return "__province__"
    pairs = _index().get(province, [])
    for short, full in pairs:
        if core.startswith(short):
            return full
    head = core[:10]
    for short, full in pairs:
        if short in head:
            return full
    return "__other__"


def group_laws(laws, province: str) -> tuple[list[tuple[str, list]], int, int]:
    """把一个省的法规按地市分组。

    返回 (分组列表, 省级法规数, 未标注数)。分组列表按数量从多到少排列，
    第一项固定是「省级」，最后一项固定是「未标注」（数量为 0 时不出现）。
    """
    buckets: dict[str, list] = {}
    for law in laws:
        buckets.setdefault(assign(law.name, province), []).append(law)
    province_laws = buckets.pop("__province__", [])
    other_laws = buckets.pop("__other__", [])
    groups = sorted(buckets.items(), key=lambda item: (-len(item[1]), item[0]))
    if province_laws:
        groups.insert(0, ("__province__", province_laws))
    if other_laws:
        groups.append(("__other__", other_laws))
    return groups, len(province_laws), len(other_laws)


LABEL_OVERRIDES = {"__province__": "省级", "__other__": "未标注"}
