from resilience.failover import Evidence, decide
from resilience.retry import CircuitBreaker, RetryBudget


def test_failover_branches():
    assert decide(Evidence(0.1, 1, 5, True))[0] == "stay"
    assert decide(Evidence(0.1, 4, 5, False))[0] == "fence-first"
    assert decide(Evidence(3.0, 4, 5, True))[0] == "needs-approval"
    assert decide(Evidence(0.2, 4, 5, True))[0] == "promote"
    assert decide(Evidence(3.0, 4, 5, True), accept_data_loss=True)[0] == "promote"
    assert decide(Evidence(0, 0, 0, True))[0] == "stay"


def test_retry_budget_caps_amplification():
    b = RetryBudget(ratio=0.1, floor=0)
    for _ in range(100):
        b.on_request()
    allowed = sum(b.allow_retry() for _ in range(1000))
    assert allowed <= 10


def test_breaker_opens_and_recovers():
    c = CircuitBreaker(failures=3, cooldown_s=30)
    for t in range(3):
        c.record(False, t)
    assert not c.allow(10) and c.allow(40)
    c.record(True, 41)
    assert c.allow(42)
