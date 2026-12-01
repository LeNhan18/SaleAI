import logging

from sqlalchemy import event
from sqlmodel import Session

from saleai.services.profiles import ProfileRecord

ANON = "00000000-0000-4000-8000-000000000001"


def test_read_only_db_put_hides_bound_profile_data(client, caplog):
    engine = client.app.state.engine

    @event.listens_for(engine, "checkout")
    def read_only(connection, *_):
        connection.execute("PRAGMA query_only=ON")

    with caplog.at_level(logging.INFO, logger="sqlalchemy.engine.Engine"):
        result = client.put("/shop/profile", json={"anon_id": ANON, "measurements": {"chest_cm": 91.2345}})

    assert result.status_code == 503
    assert engine.hide_parameters
    assert all(marker not in result.text + caplog.text for marker in [ANON, "91.2345", "chest_cm"])


def test_unreadable_profile_returns_safe_error_and_can_be_deleted(client):
    with Session(client.app.state.engine) as session:
        session.add(ProfileRecord(anon_id=ANON, payload='{"measurements":{"chest_cm":"private-marker"}}'))
        session.commit()

    result = client.get("/shop/profile", params={"anon_id": ANON})
    assert result.status_code == 503
    assert all(marker not in result.text for marker in ["private-marker", ANON, "chest_cm"])
    assert client.delete("/shop/profile", params={"anon_id": ANON}).status_code == 200
    assert client.get("/shop/profile", params={"anon_id": ANON}).status_code == 404
