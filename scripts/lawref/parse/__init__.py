"""把下载的原文（Word、网页、epub）解析成仓库的 markdown。

各格式的 parser 返回 ParsedDocument（标题、题注、正文各行），content.build 整理成仓库的格式，
content.render 拼成文件内容。
"""
import shutil
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from docx import Document

from lawref.parse.base import ParsedDocument, ParseError
from lawref.parse.epub import parse_epub
from lawref.parse.html import parse_html
from lawref.parse.word import parse_word

__all__ = ["ParseError", "ParsedDocument", "parse_epub", "parse_file", "parse_html", "parse_word"]

HTML_SUFFIXES = (".htm", ".html", ".shtml")

# 下载时在多个线程里解析，LibreOffice 同一时间只能跑一个转换
_SOFFICE = threading.Lock()


def _run_converter(src: Path, dst: Path) -> None:
    """用 LibreOffice 或 macOS textutil 把 Word 文件转成普通 .docx。"""
    if shutil.which("soffice"):
        tmp = Path(tempfile.mkdtemp(prefix="lawref-word-"))
        try:
            subprocess.run(
                ["soffice", "--headless", "--convert-to", "docx", "--outdir", str(tmp), str(src)],
                check=True, capture_output=True,
            )
            made = tmp / (src.stem + ".docx")
            if made.exists():
                shutil.move(str(made), str(dst))
                return
        except (OSError, subprocess.CalledProcessError):
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    if not shutil.which("textutil"):
        raise ParseError(f"无法转换 Word 文件：{src}")
    subprocess.run(["textutil", "-convert", "docx", "-output", str(dst), str(src)],
                   check=True, capture_output=True)


def convert_to_docx(path: Path) -> Path:
    """把 .doc 转成同目录下的 .docx，已经转过的直接用。"""
    docx = path.with_suffix(".docx")
    if docx.exists():
        # 缓存里可能有内容其实是 .doc 的 .docx（下载接口没按扩展名给），不能直接用
        if zipfile.is_zipfile(docx):
            return docx
        docx.unlink()
    try:
        with _SOFFICE:
            _run_converter(path, docx)
    except (OSError, subprocess.CalledProcessError) as e:
        raise ParseError(f"无法把 .doc 转成 .docx：{e}") from e
    if not docx.exists():
        raise ParseError(f"无法把 .doc 转成 .docx：{path}")
    return docx


def parse_file(path: Path, title: str | None = None) -> ParsedDocument:
    """按扩展名选 parser。title 不传时 epub、网页取文件里的标题，Word 取文件名。"""
    suffix = path.suffix.lower()
    if suffix == ".epub":
        return parse_epub(path, title)
    if suffix in HTML_SUFFIXES:
        return parse_html(path, title)
    if suffix == ".doc":
        path = convert_to_docx(path)
    try:
        document = Document(str(path))
    except Exception as e:
        # 宏文档（.docm）等 python-docx 不支持的格式，先转成普通 docx 再解析
        fixed = path.with_name(path.stem + ".plain.docx")
        try:
            if not fixed.exists():
                with _SOFFICE:
                    _run_converter(path, fixed)
            document = Document(str(fixed))
        except Exception:
            raise ParseError(f"无法解析 Word 文件 {path.name}：{e}") from e
    return parse_word(document, title or path.stem)
