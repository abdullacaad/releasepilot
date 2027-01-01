from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app

STEP = {"min_samples": 1, "max_error_rate": 0.002, "max_p95_ms": 300}
BODY = {
    "service": "checkout",
    "version": "v2",
    "stable_version": "v1",
    "steps": [{"weight": 10, **STEP}, {"weight": 100, **STEP}],
}
GOOD = {"version": "v2", "requests": 1000, "errors": 0, "p95_ms": 120}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("RELEASEPILOT_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def create(client: TestClient) -> str:
    response = client.post("/releases", json=BODY)
    assert response.status_code == 201
    return f"/releases/{response.json()['id']}"


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_create_list_get(client: TestClient) -> None:
    url = create(client)
    assert client.get(url).json()["status"] == "PENDING"
    assert len(client.get("/releases").json()) == 1
    assert client.get("/releases/missing").status_code == 404


def test_full_promotion_needs_fresh_samples_per_step(client: TestClient) -> None:
    url = create(client)
    assert client.post(f"{url}/samples", json=GOOD).status_code == 201
    assert client.post(f"{url}/evaluate").json()["release"]["status"] == "PROMOTING"
    # Samples from the first step must not promote the second one.
    assert client.post(f"{url}/evaluate").json()["decision"]["action"] == "HOLD"
    client.post(f"{url}/samples", json=GOOD)
    assert client.post(f"{url}/evaluate").json()["release"]["status"] == "PROMOTED"
    assert client.post(f"{url}/evaluate").status_code == 409


def test_bad_canary_rolls_back_and_counts(client: TestClient) -> None:
    url = create(client)
    client.post(f"{url}/samples", json={**GOOD, "errors": 100})
    assert client.post(f"{url}/evaluate").json()["release"]["status"] == "ROLLED_BACK"
    text = client.get("/metrics").text
    assert "releasepilot_releases_total 1" in text
    assert 'releasepilot_decisions_total{action="ROLLBACK"} 1' in text


def test_manual_rollback(client: TestClient) -> None:
    url = create(client)
    assert client.post(f"{url}/rollback").json()["release"]["status"] == "ROLLED_BACK"
    assert client.post(f"{url}/samples", json=GOOD).status_code == 409


def test_validation(client: TestClient) -> None:
    url = create(client)
    assert client.post(f"{url}/samples", json={**GOOD, "errors": 2000}).status_code == 422
    assert client.post(f"{url}/samples", json={**GOOD, "version": "v9"}).status_code == 422
    assert client.post("/releases", json={**BODY, "version": "v1"}).status_code == 422
