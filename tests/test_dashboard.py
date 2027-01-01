from dashboard.data import simulate_release


def test_healthy_promotes_all_steps() -> None:
    r = simulate_release("healthy", seed=42)
    assert r["final_status"] == "PROMOTED"
    assert r["steps_promoted"] == 4
    assert [d["action"] for d in r["decisions"]] == ["PROMOTE"] * 4


def test_failing_rolls_back_first_step() -> None:
    r = simulate_release("failing", seed=42)
    assert r["final_status"] == "ROLLED_BACK"
    assert r["decisions"][0]["weight"] == 5
    assert r["decisions"][0]["action"] == "ROLLBACK"


def test_degraded_not_promoted() -> None:
    assert simulate_release("degraded", seed=42)["final_status"] in {"HELD", "ROLLED_BACK"}


def test_determinism() -> None:
    a = simulate_release("degraded", seed=123, service="payments", version="v3")
    b = simulate_release("degraded", seed=123, service="payments", version="v3")
    assert a == b


def test_error_budget_non_negative() -> None:
    for s in ("healthy", "degraded", "failing"):
        assert simulate_release(s, seed=42)["error_budget_consumed_pct"] >= 0.0


def test_weights_subset() -> None:
    for s in ("healthy", "degraded", "failing"):
        weights = [d["weight"] for d in simulate_release(s, seed=42)["decisions"]]
        assert weights and set(weights).issubset({5, 25, 50, 100})
