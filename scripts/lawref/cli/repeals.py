"""`laws repeals`：从公告文本/链接里抽取被废止的法规，与数据库比对并标记失效。

两类用法：

- `laws repeals <文件|目录|URL>...`：扫描给定的公告（markdown/html/txt 或链接）；
- `laws repeals --catalog`：扫国家规章库目录里「废止/失效」类公告，看有没有漏收的。

默认只报告；加 `--apply` 才写库（把目标法规最新版本的 valid_to 设为该决定生效日，
并在同库存在该决定时建立 abolishes 关系）。
"""
import asyncio
import html
import json
import re
import sys
from pathlib import Path

import click

from lawref.cli.db import all_databases
from lawref.db import Database, Relationship
from lawref.db.analysis import (
    _normalize_name,
    effective_date,
    extract_abolished_law_names,
    extract_decision_abolished_names,
)
from lawref.db.models import Law
from lawref.fetch import net
from lawref.paths import MAIN_DB, ROOT
from lawref.repo import dlc_packs

REPEAL_TITLE = re.compile(r"(废止|失效|清理|宣布无效)")
HTML_TAGS = re.compile(r"<[^>]+>")


def strip_html(raw: str) -> str:
    text = re.sub(r"<script.*?</script>", "", raw, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", "", text, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(HTML_TAGS.sub(" ", text))).strip()


def read_input(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    return strip_html(raw) if path.suffix.lower() in (".html", ".htm") else raw


async def read_url(url: str) -> str:
    import tempfile

    tmp = Path(tempfile.mkdtemp()) / "page.html"
    await net.download(url, tmp, headers={"User-Agent": "Mozilla/5.0"})
    return strip_html(tmp.read_text(encoding="utf-8", errors="ignore"))


def load_contents(sources: list[str]) -> list[tuple[str, str]]:
    """返回 [(来源说明, 正文)]。支持本地路径（文件或目录，目录递归 *.md/*.html/*.txt）和 http(s) 链接。"""
    out = []
    for src in sources:
        if src.startswith(("http://", "https://")):
            out.append((src, asyncio.run(read_url(src))))
            continue
        p = Path(src)
        if not p.exists():
            raise click.BadParameter(f"找不到：{src}")
        files = [p] if p.is_file() else sorted(
            f for f in p.rglob("*") if f.suffix.lower() in (".md", ".html", ".htm", ".txt"))
        for f in files:
            out.append((str(f), read_input(f)))
    return out


def collect_names(source: str, content: str) -> tuple[list[str], str | None]:
    """抽被废止的法规名和生效日。两种写法都扫：决定式名单 + 正文「同时废止」。"""
    names = extract_decision_abolished_names(content) + extract_abolished_law_names(content)
    return list(dict.fromkeys(names)), effective_date(content, None)


class Index:
    """跨库查找法规：名称归一化后匹配，取发布日期最新的版本。"""

    def __init__(self, databases: list[Path]):
        self.entries: dict[str, list[tuple[Database, Law]]] = {}
        for path in databases:
            with Database(path) as db:
                for law in Law.select():
                    self.entries.setdefault(_normalize_name(law.name), []).append((db, law))

    def find(self, name: str) -> tuple[Database, Law] | None:
        hits = self.entries.get(_normalize_name(name)) or []
        if not hits:
            return None
        return max(hits, key=lambda x: x[1].publish or "")


def show(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def process(index: Index, source: str, content: str, apply_: bool = False) -> list[dict]:
    """解析一份公告并比对/写库，返回结果行。"""
    names, date = collect_names(source, content)
    rows = []
    for name in names:
        hit = index.find(name)
        if hit is None:
            rows.append({"source": source, "name": name, "date": date, "status": "库里没有"})
            continue
        db, law = hit
        changed = bool(date) and law.valid_to != date
        rows.append({
            "source": source, "name": name, "date": date,
            "status": "需更新" if changed else "已一致",
            "law": law.name, "publish": law.publish, "valid_to": law.valid_to,
            "pack": show(db.sqlite_file),
        })
        if apply_ and changed:
            law.valid_to = date
            law.save()
            print(f"✅ {law.name}({law.publish}) 失效于 {date}")
    return rows


@click.command()
@click.argument("sources", nargs=-1)
@click.option("--apply", "apply_", is_flag=True, help="把比对结果写库（设置失效日、建立 abolishes 关系）")
@click.option("--catalog", is_flag=True, help="改为扫国家规章库目录里的废止/失效类公告（只报告，不写库）")
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@click.option("--mirror", is_flag=True, help="同时列出镜像站「现行有效」但仓库没有的条目（疑似缺漏）")
def repeals(sources, apply_, catalog, as_json, mirror):
    """扫描废止/失效公告并与数据库比对；--apply 时才标记失效。"""
    if catalog:
        return _catalog()
    if mirror:
        _mirror_diff()
        if not sources:
            return None

    databases = all_databases()
    index = Index(databases)
    rows = []
    for source, content in load_contents(list(sources)):
        rows += process(index, source, content, apply_)
    if as_json:
        click.echo(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            extra = f"{r.get('law')}({r.get('publish')}) 现至 {r.get('valid_to')} @ {r.get('pack')}" \
                if r["status"] != "库里没有" else ""
            click.echo(f"{r['status']:6s} {r['name'][:36]:38s} {r.get('date') or '-':12s} {extra}")
    return None


def _mirror_diff() -> None:
    """镜像站「现行有效」但仓库没有的条目（可能缺漏，需人工核对）。"""
    from lawref.cli.mirrors import _cache_path, _load

    path = _cache_path()
    if not path.exists():
        click.echo(f"镜像索引不存在，请先运行 laws mirrors build-index（{path}）", err=True)
        return
    from lawref.text import short_title

    repo = {_normalize_name(k) for k in __import__("lawref.fetch.pipeline", fromlist=["known_laws"]).known_laws()}
    from lawref.fetch.sources.mirrors import kind_of

    hits = [(t, e) for t, e in sorted(_load().entries.items())
            if "现行有效" in e.status and kind_of(t) == "地方政府规章"
            and short_title(t) not in repo]
    click.echo(f"镜像「现行有效」而仓库缺失：{len(hits)} 条")
    for title, entry in hits[:200]:
        click.echo(f"{entry.region}\t{title}\t{entry.url}")
    if len(hits) > 200:
        click.echo(f"…… 其余 {len(hits) - 200} 条略")


def _catalog() -> None:
    """扫国家规章库：标题像「废止/失效…决定」且仓库未收录的，列出来提醒（只报告）。"""
    from lawref.fetch.pipeline import is_known, known_laws
    from lawref.fetch.sources.gov_local import GovLocalRegulationProvider, REGION_TO_PROVINCE

    async def run() -> list[dict]:
        provider = GovLocalRegulationProvider()
        known = known_laws()
        found = []
        async with net.client(limit=4):
            for region in REGION_TO_PROVINCE:
                page = 1
                while True:
                    result = await provider.search(page, region=region)
                    if not result.items:
                        break
                    for item in result.items:
                        if REPEAL_TITLE.search(item.title) and not is_known(item, known):
                            found.append({"region": region, "title": item.title,
                                          "publish": item.publication_date, "url": item.file_link})
                    if len(result.items) < 50:
                        break
                    page += 1
        return found

    items = asyncio.run(run())
    click.echo(f"发现 {len(items)} 条未收录的废止/失效类公告")
    for it in items:
        click.echo(f"{it['region']} {it['title'][:40]} {it['publish']} {it['url']}")


def main():
    repeals()


if __name__ == "__main__":
    main()
