"""省下地市归组：地市识别、分组排序与地市地图渲染。"""
import re
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from lawref.cities import assign, cities_of, group_laws, short_city  # noqa: E402
from lawref.chinamap import render_province_map  # noqa: E402


class L:
    def __init__(self, name):
        self.name = name


class CityGroupTest(unittest.TestCase):

    def test_short_city(self):
        self.assertEqual(short_city("南京市"), "南京")
        self.assertEqual(short_city("延边朝鲜族自治州"), "延边")
        self.assertEqual(short_city("大兴安岭地区"), "大兴安岭")
        self.assertEqual(short_city("内蒙古自治区"), "内蒙古自治区")

    def test_assign_prefecture_and_province(self):
        self.assertEqual(assign("南京市优化营商环境办法", "江苏"), "南京市")
        self.assertEqual(assign("江苏省专利条例", "江苏"), "__province__")
        self.assertEqual(assign("中国（江苏）自由贸易试验区条例", "江苏"),
                         "__province__")
        self.assertEqual(assign("广西壮族自治区专利条例", "广西"), "__province__")
        self.assertEqual(assign("银川市城市绿化管理条例", "宁夏"), "银川市")
        self.assertEqual(assign("云冈石窟保护条例", "山西"), "__other__")

    def test_municipality_has_no_city_level(self):
        for name in ("北京市中小企业发展条例", "浦东新区条例"):
            self.assertEqual(assign(name, "北京" if name.startswith("北京") else "上海"),
                             "__province__")

    def test_group_order_and_counts(self):
        laws = [L("南京市甲条例"), L("南京市乙条例"), L("无锡市丙条例"),
                L("江苏省丁条例"), L("云冈石窟保护条例")]
        groups, province_count, other_count = group_laws(laws, "江苏")
        keys = [name for name, _ in groups]
        self.assertEqual(keys[0], "__province__")
        self.assertEqual(keys[-1], "__other__")
        self.assertEqual(province_count, 1)
        self.assertEqual(other_count, 1)
        self.assertEqual(len(groups[1][1]), 2)

    def test_cities_of_matches_data_file(self):
        cities = cities_of("江苏")
        self.assertEqual(len(cities), 13)
        self.assertIn("南京市", cities)
        self.assertNotIn("昆山市", cities)


class ProvinceMapTest(unittest.TestCase):

    def test_render_province_map(self):
        counts = {"南京市": 150, "无锡市": 130}
        svg = render_province_map("江苏", counts, ids={"南京市": "city-01"})
        self.assertIn("cn-map--province", svg)
        names = re.findall(r'data-name="([^"]+)" data-count="(\d+)"', svg)
        self.assertEqual(dict(names)["南京市"], "150")
        self.assertIn('href="#city-01"', svg)
        self.assertNotIn("nan", svg.lower())

    def test_municipality_has_no_map(self):
        self.assertEqual(render_province_map("北京", {}), "")
        self.assertEqual(render_province_map("不存在", {}), "")


if __name__ == "__main__":
    unittest.main()
