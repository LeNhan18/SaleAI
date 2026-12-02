import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import event
from sqlmodel import Session

from saleai.schemas.shop import Measurements, Profile
from saleai.services import profiles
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


def test_profile_update_and_delete_remove_old_payload_from_sqlite_pages(client):
    path = client.app.state.settings.db_path
    first = {"anon_id": ANON, "region": "saleai-private-region-original", "measurements": {"chest_cm": 91.2345}}
    response = client.put("/shop/profile", json=first)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert first["region"].encode() in path.read_bytes()
    second = {**first, "region": "saleai-private-region-updated"}
    assert client.put("/shop/profile", json=second).status_code == 200
    assert first["region"].encode() not in path.read_bytes()
    read = client.get("/shop/profile", params={"anon_id": ANON})
    assert read.status_code == 200 and read.headers["Cache-Control"] == "no-store"
    deleted = client.delete("/shop/profile", params={"anon_id": ANON})
    assert deleted.status_code == 200 and deleted.headers["Cache-Control"] == "no-store"
    assert second["region"].encode() not in path.read_bytes()
    assert ANON.encode() not in path.read_bytes()


def test_secure_delete_is_enabled_on_each_new_database_connection(client):
    engine = client.app.state.engine
    for _ in range(2):
        engine.dispose()
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA secure_delete").scalar() == 1


def test_two_first_saves_of_the_same_profile_complete_atomically(client):
    engine = client.app.state.engine
    both_inserting = Barrier(2)

    def synchronize_insert(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT INTO PROFILERECORD"):
            both_inserting.wait(timeout=3)

    candidates = [
        Profile(anon_id=ANON, region=region, measurements=Measurements(chest_cm=chest))
        for region, chest in [("first", 90), ("second", 95)]
    ]
    event.listen(engine, "before_cursor_execute", synchronize_insert)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda profile: profiles.put(engine, profile), candidates))
    finally:
        event.remove(engine, "before_cursor_execute", synchronize_insert)
    assert len(results) == 2
    stored = profiles.get(engine, ANON)
    assert (stored.region, stored.measurements.chest_cm) in {("first", 90), ("second", 95)}
