"""浏览器兜底：有的地方站正文靠 JS 渲染，或带 JS 挑战页/cookie 校验，静态下载只能拿到空壳。

两种模式：

- 无头（默认）：快，但容易被 WAF 识别；
- 有头 + 持久化配置目录：真实窗口、cookie 落盘复用，能过「环境与安全性检查」这类拦截。
  目录可用 LAWS_BROWSER_PROFILE 指定；CI/无显示环境会自动跳过。

没装 playwright、或设了 LAWS_NO_BROWSER=1 时，render_html 返回 None，调用方按普通失败处理。
"""
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# 每次失败都启一次浏览器比较慢，先等页面网络基本空闲再取 DOM
WAIT = 2.0
TIMEOUT = 30.0

# 有头模式被这些信号判定为「不可用」（无 DISPLAY / Wayland 缺失）
HEADLESS_HINTS = ("DISPLAY", "WAYLAND_DISPLAY")


def installed() -> bool:
    """有没有装 playwright（浏览器二进制另说，真跑起来才知道）。"""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


def profile_dir() -> Path:
    """有头模式的持久化用户目录：cookie/localStorage 在这里累积复用。"""
    raw = os.environ.get("LAWS_BROWSER_PROFILE")
    path = Path(raw).expanduser() if raw else Path.home() / ".lawref" / "browser-profile"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _headed_available() -> bool:
    """没有图形环境就别硬开有头浏览器（CI 里会卡住）。macOS 有窗口系统，直接可用。"""
    if os.environ.get("LAWS_BROWSER_HEADED", "").lower() in ("0", "false", "no"):
        return False
    import sys

    if sys.platform == "darwin":
        return True
    return any(os.environ.get(k) for k in HEADLESS_HINTS)


async def render_html(url: str, headers: dict | None = None, wait: float = WAIT,
                      timeout: float = TIMEOUT, headed: bool | None = None) -> str | None:
    """用 Chromium 打开 url，返回渲染后的 HTML；失败返回 None。

    headed 为空时按 LAWS_BROWSER_MODE 决定：auto=先无头后有头（有显示时），
    headless=只无头，headed=有头。
    """
    mode = os.environ.get("LAWS_BROWSER_MODE", "auto").lower()
    if headed is None:
        headed = mode == "headed" or (mode == "auto" and _headed_available())
    if not headed and mode == "headless":
        return await _render_simple(url, headers, wait, timeout, headless=True)
    if headed:
        html = await _render_simple(url, headers, wait, timeout, headless=False)
        if html:
            return html
        if mode == "headed":
            return None
    return await _render_simple(url, headers, wait, timeout, headless=True)


async def render_many(items: list[tuple[str, dict | None]]) -> dict[str, str]:
    """在同一个有头会话里依次抓取多个 url，cookie 全程复用。返回 {url: html}。"""
    if os.environ.get("LAWS_NO_BROWSER", "").lower() in ("1", "true", "yes"):
        return {}
    if not _headed_available():
        return {}
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return {}
    out: dict[str, str] = {}
    try:
        async with async_playwright() as p:
            context = await p.chromium.launch_persistent_context(
                str(profile_dir()), headless=False,
                args=["--no-sandbox", "--ignore-certificate-errors",
                      "--disable-blink-features=AutomationControlled"])
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                for url, headers in items:
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=int(TIMEOUT * 1000))
                        await page.wait_for_timeout(int(WAIT * 1000))
                        html = await page.content()
                        if html:
                            out[url] = html
                    except Exception:
                        logger.debug("browser fetch failed: %s", url, exc_info=True)
            finally:
                await context.close()
    except Exception:
        logger.debug("headed browser unavailable", exc_info=True)
    return out


async def _render_simple(url: str, headers: dict | None, wait: float, timeout: float,
                         headless: bool) -> str | None:
    if os.environ.get("LAWS_NO_BROWSER", "").lower() in ("1", "true", "yes"):
        return None
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return None

    headers = headers or {}
    extra = {k: v for k, v in headers.items() if k.lower() != "user-agent"}
    try:
        async with async_playwright() as p:
            if not headless:
                context = await p.chromium.launch_persistent_context(
                    str(profile_dir()), headless=False,
                    args=["--no-sandbox", "--ignore-certificate-errors",
                          "--disable-blink-features=AutomationControlled"])
                browser = None
            else:
                browser = await p.chromium.launch(args=["--no-sandbox"])
                context = await browser.new_context(user_agent=headers.get("User-Agent"),
                                                    extra_http_headers=extra)
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 1000))
                await page.wait_for_timeout(int(wait * 1000))
                html = await page.content()
                # 「环境与安全性检查」这类页面会先出一帧挑战，稍等再刷一次通常就放行
                low = (html or "").lower()
                if any(k in low for k in ("environment checking", "wafdirection", "browserschallenge")):
                    await page.wait_for_timeout(4000)
                    await page.reload(wait_until="domcontentloaded")
                    await page.wait_for_timeout(int(wait * 1000))
                    html = await page.content()
                return html or None
            finally:
                await context.close()
                if browser is not None:
                    await browser.close()
    except Exception:
        logger.debug("browser render failed: %s", url, exc_info=True)
        return None
