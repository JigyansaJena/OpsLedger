import pytest
from fastapi.testclient import TestClient

from database import db, init
from knowledge import encoder, search


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("SECURE_COOKIE", "0")
    from main import app

    init()
    c = TestClient(app, headers={"x-ops": "1"})
    assert len(c.post("/api/start").json()["orders"]) == 50
    return c


def chat(client, text):
    return client.post("/api/chat", json={"text": text}).json()


def token(data):
    return {k: data["pending"][k] for k in ("approval_id", "idempotency_key")}


def test_sessions(client):
    b = TestClient(client.app, headers={"x-ops": "1"})
    b.post("/api/start")
    x = token(chat(client, "refund ORD-1001 changed mind"))
    assert b.post("/api/approve", json=x).status_code == 409
    assert client.post("/api/approve", json={**x, "amount": 900}).status_code == 422
    assert (
        client.post(
            "/api/approve", json=x, headers={"sec-fetch-site": "cross-site"}
        ).status_code
        == 403
    )
    r = client.post("/api/approve", json=x).json()
    assert r["orders"][0]["amount"] == 450000
    assert client.post("/api/approve", json=x).json()["outcome"] == r["outcome"]
    assert b.get("/api/state").json()["orders"][0]["amount"] is None


@pytest.mark.parametrize(
    "i,fee,amount",
    [
        (6, 0, 500000),
        (7, 50000, 450000),
        (8, 50000, 450000),
        (9, 0, 500000),
        (17, 20418, 183757),
    ],
)
def test_dates_and_rounding(client, i, fee, amount):
    data = chat(client, f"refund ORD-{i + 1000} changed mind")
    d = data["pending"]["decision"]
    assert (d["fee"], d["amount"]) == (fee, amount)


def test_expired(client):
    x = token(chat(client, "refund ORD-1001 changed mind"))
    with db(True) as c:
        c.execute("update sessions set state=json_set(state,'$.pending.expires',0)")
    assert client.post("/api/approve", json=x).status_code == 409


def test_fallback(client, monkeypatch):
    import httpx

    monkeypatch.setenv("GROQ_API_KEY", "placeholder")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(
            200, json={}, request=httpx.Request("POST", "https://localhost")
        ),
    )
    assert chat(client, "Look up ORD-1001")["mode"].startswith("Local")


@pytest.mark.parametrize(
    "q,expected",
    [
        ("fix faulty appliance", "WAR1.1"),
        ("stop purchase before leaves warehouse", "CAN1.1"),
        ("parcel overdue", "SHP1.2"),
    ],
)
def test_semantic(q, expected):
    assert encoder is not None
    assert expected in [row["id"] for row in search(q)[:3]]


def test_recovery(client, monkeypatch):
    import payments

    x = token(chat(client, "Cancel ORD-1050"))
    with monkeypatch.context() as m:

        def crash(*args):
            raise RuntimeError("interruption")

        m.setattr(payments, "record", crash)
        with pytest.raises(RuntimeError):
            client.post("/api/approve", json=x)
    with db() as c:
        assert c.execute("select count(*) from provider").fetchone()[0] == 1
        assert c.execute("select count(*) from refunds").fetchone()[0] == 2
    assert client.post("/api/approve", json=x).json()["outcome"]["status"] == "paid"
    with db() as c:
        assert c.execute("select count(*) from provider").fetchone()[0] == 1


def test_addendum_year_is_not_order(client):
    result = chat(client, "What is the Premium refund policy after December 2026?")
    assert "ADD1.1" in result["history"][-1]["refs"]
    assert not result["pending"]


def test_lookup_and_hold(client):
    assert (
        chat(client, "Refund ORD-1014 changed mind")["pending"]["decision"]["route"]
        == "fraud review"
    )
    assert (
        chat(client, "Refund ORD-1015 changed mind")["pending"]["decision"]["route"]
        == "logistics"
    )
    assert (
        chat(client, "Repair ORD-1005 under warranty")["pending"]["decision"]["route"]
        == "product support"
    )


def test_refusal_before_payment(client):
    data = chat(client, "Refund ORD-1001 because it doesn't work")
    assert data["pending"]["decision"]["action"] == "review"


def test_keyword_only(monkeypatch):
    import knowledge

    monkeypatch.setattr(knowledge, "encoder", None)
    assert all(r["cosine"] is None for r in knowledge.search("refund"))
    assert "WAR1.1" in [r["id"] for r in knowledge.search("manufacturing repair")]
