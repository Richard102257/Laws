"""`laws mirrors`：从镜像站（devnors）按标题找法规并抓正文。"""
import json
from pathlib import Path

import click

from lawref.fetch.sources.mirrors import BASE, MirrorIndex, build_index, fetch_text


def _cache_path() -> Path:
    return Path.home() / ".lawref" / "mirrors-devnors.json"


def _load() -> MirrorIndex:
    path = _cache_path()
    if not path.exists():
        return MirrorIndex()
    data = json.loads(path.read_text(encoding="utf-8"))
    return MirrorIndex(entries=data)


def _save(index: MirrorIndex) -> None:
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index.entries, ensure_ascii=False, indent=1), encoding="utf-8")


@click.group()
def mirrors():
    """在镜像站里搜索/抓取法规。"""


@mirrors.command("build-index")
@click.option("--region", "regions", multiple=True, help="中文省名，可多个；不传则全部")
@click.option("--city", "cities", multiple=True, help="中文市名，可多个")
@click.option("--max-pages", default=5, show_default=True, help="每个市最多翻几页")
def build_index_cmd(regions, cities, max_pages):
    """爬取镜像站索引（标题 → 详情页）。"""
    import asyncio

    from lawref.fetch import net

    async def run():
        async with net.client(limit=8):
            return await build_index(list(regions), list(cities) or None, max_pages)

    index = asyncio.run(run())
    _save(index)
    click.echo(f"索引 {len(index.entries)} 条，已保存 {_cache_path()}")


@mirrors.command("search")
@click.argument("keyword")
def search_cmd(keyword):
    """在本地索引里按关键词找法规。"""
    for title, url in _load().search(keyword):
        click.echo(f"{title}\t{url}")


@mirrors.command("fetch")
@click.argument("target")
@click.option("--save", is_flag=True, help="把正文存到 __cache__/mirrors/")
def fetch_cmd(target, save):
    """抓详情页正文（URL 或 /law/... 路径）。"""
    import asyncio

    from lawref.fetch import net

    async def run():
        async with net.client(limit=8):
            return await fetch_text(target)

    text = asyncio.run(run())
    click.echo(text)
    if save:
        from lawref.paths import CACHE_DIR

        out = CACHE_DIR / "mirrors" / (target.rsplit("/", 1)[-1] + ".txt")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        click.echo(f"\n已存 {out}", err=True)


@mirrors.command("source-of")
@click.argument("title")
def source_of(title):
    """按完整标题查镜像站链接（找不到则提示）。"""
    hits = _load().search(title)
    exact = [(t, u) for t, u in hits if t.startswith(title[:12])]
    for t, u in (exact or hits):
        click.echo(f"{t}\t{u}")
    if not (exact or hits):
        click.echo("未找到", err=True)
        raise SystemExit(1)
