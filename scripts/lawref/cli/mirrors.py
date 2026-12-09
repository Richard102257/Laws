"""`laws mirrors`：从镜像站（devnors）按标题找法规并抓正文，或与仓库做差集。"""
import asyncio
import json
from pathlib import Path

import click

from lawref.fetch import net
from lawref.fetch.sources.mirrors import BASE, MirrorIndex, build_index, fetch_text


def _cache_path() -> Path:
    return Path.home() / ".lawref" / "mirrors-devnors.json"


def _load() -> MirrorIndex:
    path = _cache_path()
    if not path.exists():
        return MirrorIndex()
    return MirrorIndex.from_json(json.loads(path.read_text(encoding="utf-8")))


def _save(index: MirrorIndex) -> None:
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")


@click.group()
def mirrors():
    """在镜像站里搜索/抓取法规。"""


@mirrors.command("build-index")
@click.option("--region", "regions", multiple=True, help="中文省名，可多个；不传则全部 31 省")
@click.option("--city", "cities", multiple=True, help="中文市名，可多个")
@click.option("--max-pages", default=5, show_default=True, help="每个市最多翻几页")
@click.option("--limit", default=8, show_default=True, help="并发数")
def build_index_cmd(regions, cities, max_pages, limit):
    """爬取镜像站索引（标题 → 详情页）。"""

    async def run():
        async with net.client(limit=limit):
            return await build_index(list(regions), list(cities) or None, max_pages, limit)

    index = asyncio.run(run())
    _save(index)
    click.echo(f"索引 {len(index.entries)} 条，已保存 {_cache_path()}")


@mirrors.command("search")
@click.argument("keyword")
def search_cmd(keyword):
    """在本地索引里按关键词找法规。"""
    for title, entry in _load().search(keyword):
        click.echo(f"{title}\t{entry.status or '-'}\t{entry.url}")


@mirrors.command("source-of")
@click.argument("title")
def source_of(title):
    """按完整标题查镜像站链接（找不到则提示）。"""
    hits = _load().search(title)
    exact = [(t, e) for t, e in hits if t.startswith(title[:12])]
    for t, entry in (exact or hits):
        click.echo(f"{t}\t{entry.url}")
    if not (exact or hits):
        click.echo("未找到", err=True)
        raise SystemExit(1)


@mirrors.command("fetch")
@click.argument("target")
@click.option("--save", is_flag=True, help="把正文存到 __cache__/mirrors/")
def fetch_cmd(target, save):
    """抓详情页正文（URL 或 /law/... 路径）。"""

    async def run():
        async with net.client(limit=4):
            return await fetch_text(target)

    text = asyncio.run(run())
    click.echo(text)
    if save:
        from lawref.paths import CACHE_DIR

        out = CACHE_DIR / "mirrors" / (target.rsplit("/", 1)[-1] + ".txt")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        click.echo(f"\n已存 {out}", err=True)


@mirrors.command("diff")
@click.option("--region", "regions", multiple=True, help="只看这些市的条目")
@click.option("--valid-only", is_flag=True, help="只看标注「现行有效」的")
@click.option("--kind", type=click.Choice(["all", "rule", "local"]), default="all",
              help="rule=地方政府规章（我们的目标），local=地方性法规（条例）")
def diff_cmd(regions, valid_only, kind):
    """和仓库比对：镜像站有、仓库没有的（疑似缺失/被清理）。"""
    from lawref.fetch.pipeline import known_laws
    from lawref.fetch.sources.mirrors import kind_of
    from lawref.text import short_title

    repo = set(known_laws())
    for title, entry in sorted(_load().entries.items()):
        if regions and entry.region not in regions:
            continue
        if valid_only and "现行有效" not in entry.status:
            continue
        if kind != "all" and kind_of(title) != ("地方性法规" if kind == "local" else "地方政府规章"):
            continue
        if short_title(title) in repo:
            continue
        click.echo(f"{entry.region}\t{title}\t{entry.status or '-'}\t{entry.url}")
