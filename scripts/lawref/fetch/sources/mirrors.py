"""镜像来源：devnors（得若）法规库。

按 省 → 市 → 列表页 爬取「标题 → 详情页」索引；详情页正文静态抓取即可，失败再走浏览器。
用法见 CLI `laws mirrors`：build-index / search / source-of / fetch / diff。
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from lawref.fetch import browser, net

BASE = "https://www.devnors.com"
PROVINCE_URL = f"{BASE}/laws/cn/local"
LINK = re.compile(r'<a[^>]+href="(/law/[^"]+)"[^>]*>(.*?)</a>', re.S)
TITLE = re.compile(r'<span class="block text-sm font-medium text-slate-900">([^<]+)</span>')
TAG = re.compile(r"<[^>]+>")
STATUS = re.compile(r"(现行有效|已修改|尚未施行|已废止|已被修改|失效)")


def clean(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", raw))).strip()


async def _get(url: str) -> str:
    try:
        async with net.session().get(url, headers={"User-Agent": "Mozilla/5.0"}) as r:
            r.raise_for_status()
            return await r.text(errors="ignore")
    except Exception:
        rendered = await browser.render_html(url)
        if not rendered:
            raise
        return rendered


def kind_of(title: str) -> str:
    """按标题粗判：含「条例」多为地方性法规，其余按地方政府规章。"""
    return "地方性法规" if "条例" in title else "地方政府规章"


@dataclass
class MirrorEntry:
    url: str
    status: str = ""          # 现行有效 / 已修改 / 尚未施行……
    region: str = ""          # 市名（从列表页归类）


@dataclass
class MirrorIndex:
    """标题 → 条目。"""
    entries: dict[str, MirrorEntry] = field(default_factory=dict)

    def search(self, keyword: str) -> list[tuple[str, MirrorEntry]]:
        kw = keyword.lower()
        return sorted((t, e) for t, e in self.entries.items() if kw in t.lower())

    def to_json(self) -> dict:
        return {t: {"url": e.url, "status": e.status, "region": e.region}
                for t, e in self.entries.items()}

    @classmethod
    def from_json(cls, data: dict) -> "MirrorIndex":
        return cls({t: MirrorEntry(**v) for t, v in data.items()})


def _parse_list(page: str) -> list[tuple[str, str, str]]:
    """列表页里每条：(标题, 详情页路径, 状态)。"""
    out = []
    for url, inner in LINK.findall(page):
        m = TITLE.search(inner)
        if not m:
            continue
        text = clean(inner)
        s = STATUS.search(text)
        out.append((m.group(1).strip(), url, s.group(1) if s else ""))
    return out


async def build_index(regions: list[str] | None = None, cities: list[str] | None = None,
                      max_pages: int = 5, limit: int = 8) -> MirrorIndex:
    """region 传中文省名（如 安徽），cities 传中文市名（如 合肥）；都为空则全量。"""
    import asyncio

    index = MirrorIndex()
    prov_html = await _get(PROVINCE_URL)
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
        city_items = list(city_slugs.items())
        sem = asyncio.Semaphore(limit)

        async def one(city: str, cslug: str):
            async with sem:
                last = ""
                for n in range(max_pages):
                    page_url = f"{BASE}/laws/cn/{slug}/{cslug}" + (f"/{n + 1}" if n else "")
                    try:
                        page = await _get(page_url)
                    except Exception:
                        break
                    found = _parse_list(page)
                    if not found or page == last:
                        break
                    last = page
                    for title, path, status in found:
                        index.entries.setdefault(
                            title, MirrorEntry(BASE + path, status, city))

        await asyncio.gather(*(one(c, cs) for c, cs in city_items if cities in (None, []) or c in cities))
    return index


async def fetch_text(path_or_slug: str) -> str:
    url = path_or_slug if path_or_slug.startswith("http") else f"{BASE}{path_or_slug}"
    return clean(await _get(url))
