from saleai.services.intent import DEMO_TEXT
from tests.api.test_shop import comparable
from tests.core.test_rank import fixture


def test_entire_four_step_demo(client):
    profile = fixture("profile")
    assert client.put("/shop/profile", json=profile).is_success
    base = {"anon_id": profile["anon_id"]}
    first = client.post("/shop/intent", json={**base, "text": DEMO_TEXT}).json()
    assert first == fixture("intent_new")
    white = client.post("/shop/search", json={**base, "intent": first["intent"]}).json()
    assert comparable(white) == comparable(fixture("search_white"))
    second = client.post(
        "/shop/intent",
        json={
            **base,
            "text": "Đổi sang xanh nhạt, giữ mọi thứ khác.",
            "current": first["intent"],
        },
    ).json()
    assert second == fixture("intent_delta")
    blue = client.post("/shop/search", json={**base, "intent": second["intent"]}).json()
    assert comparable(blue) == comparable(fixture("search_lightblue"))
    checked = client.post(
        "/shop/offers/gio-oxford-xanhnhat/recheck",
        json={
            **base,
            "intent": second["intent"],
            "size": blue["results"][0]["recommended_size"],
        },
    ).json()
    assert comparable(checked) == comparable(fixture("recheck_unchanged"))
