"""Site/API version watch: alert once after the grace period, then 'back to normal'."""

from app.services.deploy_watch import BUILD_META, MISMATCH_GRACE_SECONDS, WatchState, evaluate


def test_alerts_once_after_grace_and_when_recovered() -> None:
    s = WatchState()
    assert evaluate(s, "aaaaaaa", "aaaaaaa", 0) is None
    assert evaluate(s, "aaaaaaa", "bbbbbbbcafe", 100) is None  # just published: give it time
    assert evaluate(s, "aaaaaaa", "bbbbbbb", 100 + MISMATCH_GRACE_SECONDS - 1) is None
    msg = evaluate(s, "aaaaaaa", "bbbbbbb", 100 + MISMATCH_GRACE_SECONDS + 60)
    assert msg and "site está na versão bbbbbbb e a API na aaaaaaa há 31 min" in msg and "Manual Deploy" in msg
    assert evaluate(s, "aaaaaaa", "bbbbbbb", 100 + MISMATCH_GRACE_SECONDS + 600) is None  # only once
    back = evaluate(s, "bbbbbbb", "bbbbbbb", 100 + MISMATCH_GRACE_SECONDS + 1200)
    assert back and back.startswith("✅")
    assert evaluate(s, "bbbbbbb", "bbbbbbb", 100 + MISMATCH_GRACE_SECONDS + 1800) is None


def test_ignores_local_and_unreachable_site() -> None:
    s = WatchState()
    assert evaluate(s, "local", "bbbbbbb", 10**6) is None
    assert evaluate(s, "aaaaaaa", None, 10**6) is None and s.mismatch_since is None


def test_reads_the_build_stamp_from_the_page() -> None:
    html = '<head><meta name="pulse-build" content="4146012"></head>'
    assert BUILD_META.search(html).group(1) == "4146012"
