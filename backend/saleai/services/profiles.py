"""SQLite chỉ ghi ở PUT, không ghi hồ sơ tạm hoặc tự suy ra số đo."""

from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Field, Session, SQLModel, create_engine

from saleai.adapters.mock_catalog import VN
from saleai.schemas.shop import Profile


class ProfileRecord(SQLModel, table=True):
    anon_id: str = Field(primary_key=True)
    payload: str


def initialize(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite:///" + path.as_posix(), connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def get(engine: Engine, anon_id: str | None) -> Profile | None:
    if not anon_id:
        return None
    with Session(engine) as session:
        record = session.get(ProfileRecord, anon_id)
        return Profile.model_validate_json(record.payload) if record else None


def put(engine: Engine, profile: Profile) -> Profile:
    updated = profile.model_copy(update={"updated_at": datetime.now(VN)})
    with Session(engine) as session:
        record = session.get(ProfileRecord, profile.anon_id)
        if record is None:
            record = ProfileRecord(anon_id=profile.anon_id, payload=updated.model_dump_json())
        else:
            record.payload = updated.model_dump_json()
        session.add(record)
        session.commit()
    return updated


def delete(engine: Engine, anon_id: str) -> None:
    with Session(engine) as session:
        record = session.get(ProfileRecord, anon_id)
        if record:
            session.delete(record)
            session.commit()
