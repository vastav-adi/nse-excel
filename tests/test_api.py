"""API tests with a mocked NSE client (no network access)."""
import pytest

from tests.sample_nse import SAMPLE_PAYLOAD


class FakeNSEClient:
    """Drop-in replacement for NSEClient that returns canned data."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def close(self):
        pass

    def fetch_raw(self, symbol):
        return SAMPLE_PAYLOAD


@pytest.fixture
def mock_nse(monkeypatch):
    monkeypatch.setattr("app.service.NSEClient", FakeNSEClient)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_symbols(client):
    resp = client.get("/api/v1/symbols")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_fetch_then_read_flow(client, mock_nse):
    # Trigger an on-demand fetch (mocked NSE).
    resp = client.post("/api/v1/fetch/NIFTY")
    assert resp.status_code == 200
    body = resp.json()
    assert body["rows"] == 3
    assert body["underlying_value"] == 18250.75
    snapshot_id = body["snapshot_id"]

    # Latest chain for the symbol.
    latest = client.get("/api/v1/option-chain/NIFTY/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == snapshot_id
    assert len(latest.json()["options"]) == 3

    # Snapshot detail.
    detail = client.get(f"/api/v1/snapshots/{snapshot_id}")
    assert detail.status_code == 200
    assert detail.json()["symbol"] == "NIFTY"

    # Status summary reflects the stored snapshot.
    status = client.get("/api/v1/status")
    assert status.status_code == 200
    nifty = [s for s in status.json() if s["symbol"] == "NIFTY"]
    assert nifty and nifty[0]["snapshot_count"] == 1


def test_options_filter_by_type(client, mock_nse):
    snapshot_id = client.post("/api/v1/fetch/NIFTY").json()["snapshot_id"]

    resp = client.get(
        f"/api/v1/snapshots/{snapshot_id}/options", params={"option_type": "PE"}
    )
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1  # only one PE leg in the sample
    assert all(r["option_type"] == "PE" for r in rows)


def test_latest_missing_symbol_returns_404(client):
    resp = client.get("/api/v1/option-chain/DOESNOTEXIST/latest")
    assert resp.status_code == 404


def test_snapshot_not_found(client):
    resp = client.get("/api/v1/snapshots/999999")
    assert resp.status_code == 404
