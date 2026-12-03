"""SQLite chỉ ghi ở PUT, không ghi hồ sơ tạm hoặc tự suy ra số đo."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import Engine, event
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Field, Session, SQLModel, create_engine

from saleai.adapters.mock_catalog import VN
from saleai.schemas.shop import Profile


class ProfileRecord(SQLModel, table=True):
    anon_id: str = Field(primary_key=True)
    payload: str


def initialize(path: Path) -> Engine:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Profile database must not be a symbolic link")
    # Account credentials and measurements share this DB; do not leave a world-readable SQLite file.
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    os.close(descriptor)
    path.chmod(0o600)
    engine = create_engine(
        "sqlite:///" + path.as_posix(), hide_parameters=True, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def protect_deleted_payload(connection, _record) -> None:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA secure_delete=ON")
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    SQLModel.metadata.create_all(engine)
    return engine


@contextmanager
def _profile_session(engine: Engine) -> Iterator[Session]:
    try:
        with Session(engine) as session:
            yield session
    except (SQLAlchemyError, ValidationError):
        # Lỗi ghi SQL hoặc giải mã hồ sơ cũ có thể chứa UUID và số đo.
        raise HTTPException(503, "Chưa truy cập được hồ sơ; vui lòng thử lại.") from None


def get(engine: Engine, anon_id: str | None) -> Profile | None:
    if not anon_id:
        return None
    with _profile_session(engine) as session:
        record = session.get(ProfileRecord, anon_id)
        return Profile.model_validate_json(record.payload) if record else None


def put(engine: Engine, profile: Profile) -> Profile:
    updated = profile.model_copy(update={"updated_at": datetime.now(VN)})
    with _profile_session(engine) as session:
        payload = updated.model_dump_json()
        statement = insert(ProfileRecord).values(anon_id=profile.anon_id, payload=payload)
        session.execute(statement.on_conflict_do_update(index_elements=["anon_id"], set_={"payload": payload}))
        session.commit()
    return updated


def delete(engine: Engine, anon_id: str) -> None:
    with _profile_session(engine) as session:
        record = session.get(ProfileRecord, anon_id)
        if record:
            session.delete(record)
            session.commit()
