from dataclasses import replace

from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app
from saleai.services import ratelimit
from saleai.services.ratelimit import MESSAGE, RateLimiter

UUID_A = "8f6c1b52-3c1e-4e0a-9d3e-111111111111"
UUID_B = "8f6c1b52-3c1e-4e0a-9d3e-222222222222"


def test_rate_limit_keeps_buckets_bounded_and_recovers(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 3)
    monkeypatch.setattr(ratelimit, "monotonic", lambda: now[0])
    limiter = RateLimiter(3)
    assert limiter.allow("a", "first") and limiter.allow("a", "second")
    assert not limiter.allow("a", "new") and not limiter.allow("b", None)
    assert len(limiter._hits) == 3
    now[0] = 55
    assert limiter.allow("a", "first")
    now[0] = 61
    assert limiter.allow("b", None)
    assert not limiter.allow("other", None) and len(limiter._hits) == 3
    now[0] = 116
    assert limiter.allow("other", None)


def make(tmp_path, limit):
    return TestClient(create_app(replace(settings, db_path=tmp_path / "p.sqlite3", rate_limit_per_minute=limit)))


def test_intent_rate_limited_per_anon_id(tmp_path):
    with make(tmp_path, 3) as client:
        body = {"text": "Tìm áo sơ mi trắng", "anon_id": UUID_A}
        assert [client.post("/shop/intent", json=body).status_code for _ in range(3)] == [200] * 3
        blocked = client.post("/shop/intent", json=body)
        assert blocked.status_code == 429
        assert blocked.json() == {"detail": MESSAGE}
        # anon_id khác vẫn còn lượt; endpoint khác ngoài danh sách (health, profile) không bị đếm.
        assert client.post("/shop/intent", json={**body, "anon_id": UUID_B}).status_code == 200
        assert client.get("/health").status_code == 200


def test_ip_bucket_stops_rotating_anon_ids(tmp_path):
    with make(tmp_path, 1) as client:
        codes = [client.post("/shop/intent", json={"text": "áo", "anon_id": f"{i:08d}-0000-0000-0000-000000000000"})
                 .status_code for i in range(6)]
        assert codes[:4] == [200] * 4 and codes[4] == 429


def test_transcribe_and_ocr_limited_by_ip(tmp_path):
    with make(tmp_path, 1) as client:
        codes = [client.post("/shop/transcribe").status_code for _ in range(5)]
        assert codes[-1] == 429 and 429 not in codes[:4]
        assert client.post("/shop/ocr/size-chart").status_code == 429


def test_window_and_disabled():
    limiter = RateLimiter(2)
    assert limiter.allow("1.1.1.1", None) and limiter.allow("1.1.1.1", None)
    assert limiter.allow("1.1.1.1", "x") and limiter.allow("1.1.1.1", "x")
    assert not limiter.allow("1.1.1.1", "x")
    assert RateLimiter(0).allow("1.1.1.1", "x")


def test_profile_and_marketplaces_are_limited(tmp_path):
    with make(tmp_path, 1) as client:
        profile = {"anon_id": UUID_A, "measurements": {"chest_cm": 92}}
        codes = [client.put("/shop/profile", json=profile).status_code for _ in range(2)]
        assert codes == [200, 429]
    with make(tmp_path, 1) as client:
        codes = [client.get("/shop/profile", params={"anon_id": UUID_A}).status_code for _ in range(5)]
        assert codes[-1] == 429
    with make(tmp_path, 1) as client:
        codes = [client.post("/shop/marketplaces/prepare", json={}).status_code for _ in range(5)]
        assert codes[-1] == 429


def test_delete_accepts_legacy_non_uuid_id_but_get_requires_uuid(tmp_path):
    with make(tmp_path, 30) as client:
        assert client.delete("/shop/profile", params={"anon_id": "demo-anon-0001"}).json() == {"deleted": True}
        assert client.delete("/shop/profile", params={"anon_id": "x" * 65}).status_code == 422
        assert client.delete("/shop/profile", params={"anon_id": ""}).status_code == 422
        assert client.get("/shop/profile", params={"anon_id": "demo-anon-0001"}).status_code == 422


def test_cors_dev_default_and_exact_origins(tmp_path):
    lan = {"Origin": "http://192.168.1.5:3000", "Access-Control-Request-Method": "POST"}
    site = {"Origin": "https://saleai.vercel.app", "Access-Control-Request-Method": "POST"}
    with make(tmp_path, 30) as client:
        assert "access-control-allow-origin" not in client.options("/shop/intent", headers=lan).headers
        local = {**lan, "Origin": "http://localhost:3000"}
        allowed = client.options("/shop/intent", headers=local)
        assert allowed.headers["access-control-allow-origin"] == local["Origin"]
        assert allowed.headers["access-control-allow-credentials"] == "true"
        foreign_port = {**lan, "Origin": "http://localhost:3001"}
        assert "access-control-allow-origin" not in client.options("/shop/intent", headers=foreign_port).headers
        assert "access-control-allow-origin" not in client.options("/shop/intent", headers=site).headers
    config = replace(settings, db_path=tmp_path / "c.sqlite3", cors_origins="https://saleai.vercel.app/, https://b.example")
    with TestClient(create_app(config)) as client:
        ok = client.options("/shop/intent", headers=site)
        assert ok.headers["access-control-allow-origin"] == "https://saleai.vercel.app"
        assert ok.headers["access-control-allow-credentials"] == "true"
        assert "access-control-allow-origin" not in client.options("/shop/intent", headers=lan).headers
        local = {**lan, "Origin": "http://localhost:3000"}
        assert "access-control-allow-origin" not in client.options("/shop/intent", headers=local).headers
