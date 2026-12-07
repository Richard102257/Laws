"""采集策略算法：来源阶梯 × 通道阶梯，按「失败类型」决定下一步。

设计原则（对齐业内成熟做法）：

1. **来源优先级**：官方原文 > 官方镜像 > 目录摘要 > 网页档案 > 人工；
2. **通道成本递增**：静态 HTTP → 带 cookie 的静态 → 无头浏览器 → 有头浏览器（cookie 持久化）→ 人工；
3. **失败分流**：
   - 网络抖动/超时 → 原地重试、退避；
   - 限流 429 → 暂停该域名，走带 cookie 的静态；
   - WAF 403/405/412/521 → 先 cookie，再升浏览器；
   - JS 挑战/空壳 → 直接上浏览器（无头先行，不行有头）；
   - 404/死链 → **不换通道，直接换源**（换站往往比换协议有效）。
4. **预算控制**：每条记录有最大尝试次数与总耗时，超限标记人工，不做无限重试。

策略是纯逻辑，不发起网络请求，便于单测覆盖各种失败组合。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import os

from lawref.fetch import browser


class Transport(str, Enum):
    STATIC = "静态HTTP"
    STATIC_COOKIE = "静态HTTP+Cookie"
    HEADLESS = "无头浏览器"
    HEADED = "有头浏览器"
    MANUAL = "人工"

    @property
    def cost(self) -> float:
        return COST[self]


class SourceTier(str, Enum):
    LOCAL_ORIGINAL = "地方站原文"
    MOJ_MIRROR = "司法部镜像"
    CATALOG_SNIPPET = "国家规章库摘要"
    WAYBACK = "网页档案馆"
    MANUAL = "人工补录"


# 通道成本（相对值，用于排序与预算）
COST = {
    Transport.STATIC: 1.0,
    Transport.STATIC_COOKIE: 1.2,
    Transport.HEADLESS: 6.0,
    Transport.HEADED: 20.0,
    Transport.MANUAL: 100_000.0,
}

# 来源阶梯（越靠前越权威、越省）
SOURCE_LADDER = [
    SourceTier.LOCAL_ORIGINAL,
    SourceTier.MOJ_MIRROR,
    SourceTier.CATALOG_SNIPPET,
    SourceTier.WAYBACK,
    SourceTier.MANUAL,
]

# 失败类型 → 通道升级路径
ESCALATION: dict[str, list[Transport]] = {
    "network": [Transport.STATIC, Transport.STATIC_COOKIE, Transport.HEADLESS, Transport.HEADED],
    "http_429": [Transport.STATIC, Transport.STATIC_COOKIE, Transport.HEADLESS, Transport.HEADED],
    "waf": [Transport.STATIC_COOKIE, Transport.HEADLESS, Transport.HEADED],
    "challenge": [Transport.HEADLESS, Transport.HEADED],
    "empty": [Transport.STATIC_COOKIE, Transport.HEADLESS, Transport.HEADED],
    "parse_error": [Transport.STATIC, Transport.STATIC_COOKIE, Transport.HEADLESS, Transport.HEADED],
    # 死链：换源，不换通道
    "dead_link": [],
}


def classify(status: int | None, body: str | None) -> str:
    """把响应特征归到失败类型，驱动升级路径。"""
    text = (body or "").lower()
    if status in (404, 410) or "页面不存在" in text or "页面找不到了" in text:
        return "dead_link"
    if status in (403, 405, 412, 521):
        return "waf"
    if status == 429:
        return "http_429"
    if any(k in text for k in ("environment checking", "wafdirection", "browserschallenge",
                               "环境与安全性检查", "waf")):
        return "challenge"
    if not text.strip() or len(text) < 200:
        return "empty"
    return "ok"


def next_transport(current: Transport, reason: str) -> Transport | None:
    """同来源下，按失败类型选下一个通道；None 表示该换来源了。"""
    path = ESCALATION.get(reason, [])
    if not path:
        return None
    try:
        i = path.index(current)
    except ValueError:
        # 当前通道不在路径里（例如带 cookie 失败后），取路径首项
        return path[0]
    return path[i + 1] if i + 1 < len(path) else None


def next_source(current: SourceTier) -> SourceTier | None:
    i = SOURCE_LADDER.index(current)
    return SOURCE_LADDER[i + 1] if i + 1 < len(SOURCE_LADDER) else None


def wayback_url(url: str, snapshot: str = "2023") -> str:
    return f"https://web.archive.org/web/{snapshot}/{url}"


def prefer_headed() -> bool:
    """有头是否默认可用：macOS 直接用；Linux 看 DISPLAY/WAYLAND；可被环境变量关掉。"""
    return browser._headed_available()


@dataclass
class Step:
    source: SourceTier
    transport: Transport
    url: str
    reason: str = ""


@dataclass
class Plan:
    """一次抓取的展开计划：按 (来源优先级, 通道成本) 排序。"""
    steps: list[Step] = field(default_factory=list)

    def add_source(self, tier: SourceTier, urls: list[str]) -> None:
        transports = [Transport.STATIC, Transport.STATIC_COOKIE]
        if prefer_headed():
            transports += [Transport.HEADLESS, Transport.HEADED]
        else:
            transports += [Transport.HEADLESS]
        for url in urls:
            for t in transports:
                self.steps.append(Step(tier, t, url))

    def sorted(self) -> list[Step]:
        return sorted(self.steps, key=lambda s: (SOURCE_LADDER.index(s.source), s.transport.cost))


def budget_ok(attempts: int, spent: float, max_attempts: int, max_seconds: float) -> bool:
    return attempts < max_attempts and spent < max_seconds


def env_mode() -> str:
    return os.environ.get("LAWS_BROWSER_MODE", "auto").lower()
