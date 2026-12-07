from lawref.fetch import strategy


def test_classify_dead_link():
    assert strategy.classify(404, "") == "dead_link"
    assert strategy.classify(None, "页面不存在") == "dead_link"


def test_classify_waf_and_challenge():
    assert strategy.classify(412, "") == "waf"
    assert strategy.classify(521, "") == "waf"
    assert strategy.classify(200, "Environment Checking") == "challenge"
    assert strategy.classify(200, "") == "empty"
    assert strategy.classify(200, "第一条 为了……" * 30) == "ok"


def test_escalation_skips_channel_for_dead_link():
    # 死链不升级通道，直接换来源
    assert strategy.next_transport(strategy.Transport.STATIC, "dead_link") is None


def test_waf_prefers_cookie_then_headless_then_headed():
    path = [strategy.Transport.STATIC_COOKIE, strategy.Transport.HEADLESS, strategy.Transport.HEADED]
    cur = strategy.Transport.STATIC
    nxt = strategy.next_transport(cur, "waf")
    assert nxt == strategy.Transport.STATIC_COOKIE
    assert strategy.next_transport(nxt, "waf") == strategy.Transport.HEADLESS
    assert strategy.next_transport(strategy.Transport.HEADLESS, "waf") == strategy.Transport.HEADED
    assert strategy.next_transport(strategy.Transport.HEADED, "waf") is None
    assert len(path) == 3


def test_challenge_goes_straight_to_browser():
    assert strategy.next_transport(strategy.Transport.STATIC, "challenge") == strategy.Transport.HEADLESS


def test_source_ladder_order():
    order = strategy.SOURCE_LADDER
    assert order[0] == strategy.SourceTier.LOCAL_ORIGINAL
    assert strategy.next_source(strategy.SourceTier.LOCAL_ORIGINAL) == strategy.SourceTier.MOJ_MIRROR
    assert strategy.next_source(strategy.SourceTier.WAYBACK) == strategy.SourceTier.MANUAL


def test_plan_sorted_by_source_then_cost():
    plan = strategy.Plan()
    plan.add_source(strategy.SourceTier.MOJ_MIRROR, ["https://moj/a"])
    plan.add_source(strategy.SourceTier.LOCAL_ORIGINAL, ["https://local/a"])
    steps = plan.sorted()
    assert steps[0].source == strategy.SourceTier.LOCAL_ORIGINAL
    # 同一来源内按通道成本升序：静态 < 带cookie < 无头 < 有头
    costs = [s.transport.cost for s in steps if s.source == strategy.SourceTier.LOCAL_ORIGINAL]
    assert costs == sorted(costs)
    assert set(costs[:2]) == {strategy.Transport.STATIC.cost, strategy.Transport.STATIC_COOKIE.cost}


def test_budget_guard():
    assert strategy.budget_ok(0, 0.0, max_attempts=5, max_seconds=60.0)
    assert not strategy.budget_ok(5, 0.0, max_attempts=5, max_seconds=60.0)
    assert not strategy.budget_ok(0, 61.0, max_attempts=5, max_seconds=60.0)


def test_wayback_url_template():
    assert strategy.wayback_url("http://x.y/z") == "https://web.archive.org/web/2023/http://x.y/z"
