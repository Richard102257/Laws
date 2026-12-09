"""镜像来源：devnors（得若）法规库。

按 省 → 市 → 列表页 爬取「标题 → 详情页」索引；详情页正文用静态抓取即可。
用法见 CLI `laws mirrors`：build-index / search / fetch。
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from lawref.fetch import browser, net

BASE = "https://www.devnors.com"
PROVINCE_URL = f"{BASE}/laws/cn/local"
LINK = re.compile(r'<a[^>]+href="(/law/[^"]+)"[^>]*>(.*?)</a>', re.S)
TAG = re.compile(r"<[^>]+>")
HINT = re.compile(r"共\s*(\d+)\s*[条部]")


def clean(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", raw))).strip()


async def _get(url: str) -> str:
    try:
        async with net.session().get(url, headers={"User-Agent": "Mozilla/5.0"}) as r:
            r.raise_for_status()
            return await r.text(errors="ignore")
    except Exception:
        html = await browser.render_html(url)
        if not html:
            raise
        return html


@dataclass
class MirrorIndex:
    """标题 → 详情页 URL。"""
    entries: dict[str, str] = field(default_factory=dict)

    def search(self, keyword: str) -> list[tuple[str, str]]:
        kw = keyword.lower()
        return sorted((t, u) for t, u in self.entries.items() if kw in t.lower())


async def _pages(city_url: str):
    """某市列表页的所有分页。"""
    url = city_url
    for n in range(1, 40):
        yield url
        nxt = f"{city_url}/{n + 1}"
        # 没有下一页时会重定向回第一页或条目为空，由调用方判断
        url = nxt


async def build_index(regions: list[str] | None = None, cities: list[str] | None = None,
                      max_pages: int = 5) -> MirrorIndex:
    """reg 传中文省名（如 安徽），cities 传中文市名（如 合肥）；都为空则全量。"""
    index = MirrorIndex()
    prov_html = await _get(PROVINCE_URL)
    # 站点把导航放在 JSON-LD 里：{"name":"安徽省","url":".../laws/cn/anhui"}
    prov_slugs = {re.sub(r"[省市]$", "", name): slug for name, slug in re.findall(
        r'"name":"([^"]{1,10})","url":"(?:https://www\.devnors\.com)?/laws/cn/([a-z\-]+)"',
        prov_html)}
    targets = regions or list(prov_slugs)
    for region in targets:
        slug = prov_slugs.get(region)
        if not slug:
            continue
        prov_page = await _get(f"{BASE}/laws/cn/{slug}")
        city_slugs = {name: cslug for name, cslug in re.findall(
            rf'"name":"([^"]{{1,12}})","count":\d+,"path":"(?:https://www\.devnors\.com)?/laws/cn/{slug}/([a-z\-]+)"',
            prov_page)}
        for city in cities or list(city_slugs):
            cslug = city_slugs.get(city)
            if not cslug:
                continue
            last = ""
            n = 0
            async for page_url in _pages(f"{BASE}/laws/cn/{slug}/{cslug}"):
                if n >= max_pages:
                    break
                n += 1
                page = await _get(page_url)
                found = [(clean(t), BASE + u) for u, t in LINK.findall(page)]
                found = [(t, u) for t, u in found if t]
                if not found or page == last:
                    break
                last = page
                for t, u in found:
                    index.entries.setdefault(t, u)
    return index


async def fetch_text(path_or_slug: str) -> str:
    url = path_or_slug if path_or_slug.startswith("http") else f"{BASE}{path_or_slug}"
    return clean(await _get(url))
