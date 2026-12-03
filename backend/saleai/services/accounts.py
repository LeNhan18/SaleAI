"""Tài khoản SQLite: khóa phiên chỉ được băm, dữ liệu riêng theo user_id."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore, Lock
from time import monotonic
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import Engine, and_, delete, or_, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Field, Session, SQLModel, select

from saleai.config import Settings
from saleai.core.account import HISTORY_INTENT_BYTES, HISTORY_LIMIT, SESSION_TTL_SECONDS, money_vnd, page_size
from saleai.schemas.account import (
    AccountProfile,
    AccountProfileInput,
    BalanceView,
    Credentials,
    PurchaseHistoryItem,
    PurchaseHistoryPage,
    PurchaseUpdate,
    SearchHistoryItem,
    SearchHistoryPage,
    SessionView,
    User,
)
from saleai.schemas.shop import Profile, ShoppingIntent

VN = timezone(timedelta(hours=7))
_kdf_slots = BoundedSemaphore(2)
_DUMMY_SALT = b"saleai-dummy-v1!!"


def now() -> datetime:
    return datetime.now(VN)


def fail(code: int, message: str) -> HTTPException:
    return HTTPException(code, message, headers={"Cache-Control": "no-store"})


class UserRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_users"
    id: str = Field(primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str = Field(repr=False)
    created_at: str


class SessionRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_sessions"
    token_hash: str = Field(primary_key=True, repr=False)
    user_id: str = Field(foreign_key="saleai_account_users.id", ondelete="CASCADE", index=True)
    created_at: str
    expires_at: str = Field(index=True)


class AccountProfileRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_profiles"
    user_id: str = Field(primary_key=True, foreign_key="saleai_account_users.id", ondelete="CASCADE")
    payload: str = Field(repr=False)


class BalanceRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_balances"
    user_id: str = Field(primary_key=True, foreign_key="saleai_account_users.id", ondelete="CASCADE")
    balance_vnd: int
    updated_at: str


class SearchRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_searches"
    id: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="saleai_account_users.id", ondelete="CASCADE", index=True)
    created_at: str = Field(index=True)
    intent_json: str = Field(repr=False)


class PurchaseRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_purchases"
    id: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="saleai_account_users.id", ondelete="CASCADE", index=True)
    created_at: str = Field(index=True)
    updated_at: str
    offer_id: str
    shop_id: str
    source: str
    selected_size: str | None = None
    state: str = "prepared"
    intent_json: str = Field(repr=False)
    paid_vnd: int | None = None


class IdempotencyRecord(SQLModel, table=True):
    __tablename__ = "saleai_account_idempotency"
    user_id: str = Field(primary_key=True, foreign_key="saleai_account_users.id", ondelete="CASCADE")
    kind: str = Field(primary_key=True)
    key: str = Field(primary_key=True)
    digest: str = Field(repr=False)
    reference_id: str


def csrf_token(raw_token: str) -> str:
    return hmac.new(raw_token.encode(), b"SaleAI CSRF token v1", hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Identity:
    user_id: str
    raw_token: str = field(repr=False)

    @property
    def csrf_token(self) -> str:
        return csrf_token(self.raw_token)


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _derive(password: str, salt: bytes) -> bytes:
    if not _kdf_slots.acquire(blocking=False):
        raise fail(429, "Đang có nhiều yêu cầu đăng nhập; hãy thử lại sau.")
    try:
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=3,
                              dklen=32, maxmem=64 * 1024 * 1024)
    finally:
        _kdf_slots.release()


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = _derive(password, salt)
    return "$".join(["scrypt", "32768", "8", "3", base64.b64encode(salt).decode(),
                     base64.b64encode(derived).decode()])


def password_matches(password: str, stored: str | None) -> bool:
    try:
        pieces = stored.split("$") if stored else []
        if pieces[:4] != ["scrypt", "32768", "8", "3"] or len(pieces) != 6:
            raise ValueError
        salt = base64.b64decode(pieces[4], validate=True)
        expected = base64.b64decode(pieces[5], validate=True)
        if len(salt) != 16 or len(expected) != 32:
            raise ValueError
    except ValueError:
        _derive(password, _DUMMY_SALT)
        return False
    return hmac.compare_digest(_derive(password, salt), expected)


class AccountService:
    def __init__(self, engine: Engine, config: Settings):
        self.engine, self.config = engine, config
        self._attempts: dict[tuple[str, str], deque[float]] = {}
        self._attempt_lock = Lock()

    @property
    def cookie_name(self) -> str:
        return "__Host-saleai_session" if self.config.auth_cookie_secure else "saleai_session"

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[Session]:
        try:
            with Session(self.engine) as session:
                if write:
                    session.exec(text("BEGIN IMMEDIATE"))
                yield session
                if write:
                    session.commit()
        except (SQLAlchemyError, ValidationError, ValueError):
            raise fail(503, "Chưa truy cập được dữ liệu tài khoản; vui lòng thử lại.") from None

    def _throttle(self, ip: str, username: str) -> None:
        stamp, window = monotonic(), max(1, self.config.auth_attempt_window_seconds)
        limits = [(('ip', ip), max(1, self.config.auth_attempts_per_ip)),
                  (('username', username), max(1, self.config.auth_attempts_per_username))]
        with self._attempt_lock:
            for key in list(self._attempts):
                bucket = self._attempts[key]
                while bucket and bucket[0] <= stamp - window:
                    bucket.popleft()
                if not bucket:
                    del self._attempts[key]
            if len(self._attempts) + sum(key not in self._attempts for key, _ in limits) > 4096:
                raise fail(429, "Có nhiều yêu cầu đăng nhập; hãy thử lại sau.")
            if any(len(self._attempts.get(key, ())) >= cap for key, cap in limits):
                raise fail(429, "Bạn đã thử đăng nhập nhiều lần; hãy thử lại sau.")
            for key, _ in limits:
                self._attempts.setdefault(key, deque()).append(stamp)

    @staticmethod
    def _owner(session: Session, user_id: str) -> UserRecord:
        user = session.get(UserRecord, user_id)
        if user is None:
            raise fail(401, "Phiên đăng nhập đã hết hạn; vui lòng đăng nhập lại.")
        return user

    @staticmethod
    def _history_session(session: Session, user_id: str, raw_token: str | None) -> None:
        if raw_token is None:
            return  # Internal callers still need an existing owner; routers always provide the session.
        row = session.get(SessionRecord, token_hash(raw_token))
        if row is None or row.user_id != user_id or row.expires_at <= now().isoformat():
            raise fail(401, "Phiên đăng nhập đã hết hạn; lịch sử chưa được lưu.")

    @staticmethod
    def _user_view(user: UserRecord) -> User:
        return User(id=user.id, username=user.username, created_at=user.created_at)

    def _new_session(self, session: Session, user: UserRecord,
                     prior_token: str | None = None) -> tuple[SessionView, str]:
        stamp, raw = now(), secrets.token_urlsafe(32)
        session.exec(delete(SessionRecord).where(SessionRecord.expires_at <= stamp.isoformat()))
        if prior_token is not None:
            session.exec(delete(SessionRecord).where(SessionRecord.token_hash == token_hash(prior_token)))
        old = session.exec(select(SessionRecord).where(SessionRecord.user_id == user.id)
                           .order_by(SessionRecord.created_at.desc()).offset(9)).all()
        for row in old:
            session.delete(row)
        session.add(SessionRecord(token_hash=token_hash(raw), user_id=user.id, created_at=stamp.isoformat(),
                                  expires_at=(stamp + timedelta(seconds=SESSION_TTL_SECONDS)).isoformat()))
        return SessionView(user=self._user_view(user), csrf_token=csrf_token(raw)), raw

    def register(self, username: str, password: str, ip: str,
                 prior_token: str | None = None) -> tuple[SessionView, str]:
        credentials = Credentials(username=username, password=password)
        self._throttle(ip, credentials.username)
        encoded = password_hash(credentials.password)
        try:
            with Session(self.engine) as session:
                session.exec(text("BEGIN IMMEDIATE"))
                if session.exec(select(UserRecord).where(UserRecord.username == credentials.username)).first():
                    raise fail(409, "Tên đăng nhập đã được sử dụng.")
                user = UserRecord(id=str(uuid4()), username=credentials.username, password_hash=encoded,
                                  created_at=now().isoformat())
                session.add(user)
                session.flush()
                view = self._new_session(session, user, prior_token)
                session.commit()
                return view
        except IntegrityError:
            raise fail(409, "Tên đăng nhập đã được sử dụng.") from None
        except SQLAlchemyError:
            raise fail(503, "Chưa đăng ký được tài khoản; vui lòng thử lại.") from None

    def login(self, username: str, password: str, ip: str,
              prior_token: str | None = None) -> tuple[SessionView, str]:
        credentials = Credentials(username=username, password=password)
        self._throttle(ip, credentials.username)
        with self._db() as session:
            user = session.exec(select(UserRecord).where(UserRecord.username == credentials.username)).first()
            snapshot = (user.id, user.password_hash) if user else None
        if not password_matches(credentials.password, snapshot[1] if snapshot else None):
            raise fail(401, "Tên đăng nhập hoặc mật khẩu chưa đúng.")
        with self._db(write=True) as session:
            user = self._owner(session, snapshot[0])
            return self._new_session(session, user, prior_token)

    def resolve_session(self, raw_token: str) -> Identity | None:
        if len(raw_token) != 43 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
                                       for c in raw_token):
            return None
        with self._db() as session:
            row = session.get(SessionRecord, token_hash(raw_token))
            if row is None or row.expires_at <= now().isoformat() or session.get(UserRecord, row.user_id) is None:
                return None
            return Identity(row.user_id, raw_token)

    def session_view(self, identity: Identity) -> SessionView:
        with self._db() as session:
            return SessionView(user=self._user_view(self._owner(session, identity.user_id)),
                               csrf_token=identity.csrf_token)

    def revoke(self, identity: Identity) -> None:
        with self._db(write=True) as session:
            session.exec(delete(SessionRecord).where(SessionRecord.token_hash == token_hash(identity.raw_token),
                                                     SessionRecord.user_id == identity.user_id))

    def get_profile(self, user_id: str) -> AccountProfile:
        with self._db() as session:
            self._owner(session, user_id)
            row = session.get(AccountProfileRecord, user_id)
            return AccountProfile.model_validate_json(row.payload) if row else AccountProfile()

    def get_profile_as_shop(self, user_id: str) -> Profile | None:
        profile = self.get_profile(user_id)
        if profile.updated_at is None:
            return None
        return Profile(anon_id=user_id, **profile.model_dump())

    def put_profile(self, user_id: str, value: AccountProfileInput) -> AccountProfile:
        result = AccountProfile(**value.model_dump(), updated_at=now())
        with self._db(write=True) as session:
            self._owner(session, user_id)
            record = session.get(AccountProfileRecord, user_id) or AccountProfileRecord(user_id=user_id, payload="")
            record.payload = result.model_dump_json()
            session.add(record)
        return result

    def delete_profile(self, user_id: str) -> None:
        with self._db(write=True) as session:
            self._owner(session, user_id)
            session.exec(delete(AccountProfileRecord).where(AccountProfileRecord.user_id == user_id))

    def get_balance(self, user_id: str) -> BalanceView:
        with self._db() as session:
            self._owner(session, user_id)
            row = session.get(BalanceRecord, user_id)
            if row is None:
                return BalanceView()
            return BalanceView(balance_vnd=money_vnd(row.balance_vnd), updated_at=row.updated_at)

    def put_balance(self, user_id: str, value: int) -> BalanceView:
        value, stamp = money_vnd(value), now()
        with self._db(write=True) as session:
            self._owner(session, user_id)
            row = session.get(BalanceRecord, user_id) or BalanceRecord(user_id=user_id, balance_vnd=value,
                                                                     updated_at=stamp.isoformat())
            row.balance_vnd, row.updated_at = value, stamp.isoformat()
            session.add(row)
        return BalanceView(balance_vnd=value, updated_at=stamp)

    @staticmethod
    def _idempotency_key(value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError):
            raise fail(422, "Idempotency-Key phải là UUID hợp lệ.") from None

    @staticmethod
    def _digest(payload: dict) -> str:
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":")).encode()).hexdigest()

    def _existing(self, session: Session, user_id: str, kind: str, key: str | None, payload: dict):
        if key is None:
            return None
        record = session.get(IdempotencyRecord, (user_id, kind, key))
        if record is None:
            return None
        if not hmac.compare_digest(record.digest, self._digest(payload)):
            raise fail(409, "Idempotency-Key đã dùng cho một yêu cầu khác.")
        model = SearchRecord if kind == "search" else PurchaseRecord
        row = session.get(model, record.reference_id)
        if row is None or row.user_id != user_id:
            raise fail(409, "Bản ghi cũ không còn; hãy dùng Idempotency-Key mới.")
        return row

    def _remember_key(self, session: Session, user_id: str, kind: str, key: str | None,
                      payload: dict, reference_id: str) -> None:
        if key is not None:
            session.add(IdempotencyRecord(user_id=user_id, kind=kind, key=key,
                                          digest=self._digest(payload), reference_id=reference_id))

    @staticmethod
    def _trim(session: Session, user_id: str, kind: str) -> None:
        model = SearchRecord if kind == "search" else PurchaseRecord
        session.flush()
        old = session.exec(select(model.id).where(model.user_id == user_id)
                           .order_by(model.created_at.desc(), model.id.desc()).offset(HISTORY_LIMIT)).all()
        if old:
            session.exec(delete(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id,
                         IdempotencyRecord.kind == kind, IdempotencyRecord.reference_id.in_(old)))
            session.exec(delete(model).where(model.user_id == user_id, model.id.in_(old)))

    @staticmethod
    def _search_view(row: SearchRecord) -> SearchHistoryItem:
        return SearchHistoryItem(id=row.id, created_at=row.created_at,
                                 intent=ShoppingIntent.model_validate_json(row.intent_json))

    @staticmethod
    def _purchase_view(row: PurchaseRecord) -> PurchaseHistoryItem:
        return PurchaseHistoryItem(id=row.id, created_at=row.created_at, updated_at=row.updated_at,
                                   offer_id=row.offer_id, shop_id=row.shop_id, source=row.source,
                                   selected_size=row.selected_size, state=row.state,
                                   intent=ShoppingIntent.model_validate_json(row.intent_json), paid_vnd=row.paid_vnd)

    @staticmethod
    def _intent_payload(intent: ShoppingIntent) -> str:
        encoded = intent.model_dump_json()
        if len(encoded.encode("utf-8")) > HISTORY_INTENT_BYTES:
            raise fail(422, "Điều kiện mua sắm quá dài để lưu lịch sử; hãy rút gọn yêu cầu.")
        return encoded

    def record_search(self, user_id: str, intent: ShoppingIntent,
                      idempotency_key: str | None = None, *, session_token: str | None = None) -> SearchHistoryItem:
        intent = ShoppingIntent.model_validate(intent)
        encoded_intent = self._intent_payload(intent)
        key, payload = self._idempotency_key(idempotency_key), intent.model_dump(mode="json")
        with self._db(write=True) as session:
            self._owner(session, user_id)
            self._history_session(session, user_id, session_token)
            old = self._existing(session, user_id, "search", key, payload)
            if old is not None:
                return self._search_view(old)
            row = SearchRecord(id=str(uuid4()), user_id=user_id, created_at=now().isoformat(),
                               intent_json=encoded_intent)
            session.add(row)
            self._remember_key(session, user_id, "search", key, payload, row.id)
            self._trim(session, user_id, "search")
            return self._search_view(row)

    def record_prepared(self, user_id: str, offer_id: str, shop_id: str, source: str,
                        selected_size: str | None, intent: ShoppingIntent,
                        idempotency_key: str | None = None, *,
                        session_token: str | None = None) -> PurchaseHistoryItem:
        intent = ShoppingIntent.model_validate(intent)
        encoded_intent = self._intent_payload(intent)
        if (source not in {"mock_catalog", "woocommerce"} or not isinstance(offer_id, str)
                or not 1 <= len(offer_id) <= 512 or not isinstance(shop_id, str) or not 1 <= len(shop_id) <= 256
                or selected_size is not None and (not isinstance(selected_size, str) or len(selected_size) > 128)):
            raise fail(422, "Mã tham chiếu sản phẩm chưa hợp lệ.")
        key = self._idempotency_key(idempotency_key)
        payload = {"offer_id": offer_id, "shop_id": shop_id, "source": source, "selected_size": selected_size,
                   "intent": intent.model_dump(mode="json")}
        with self._db(write=True) as session:
            self._owner(session, user_id)
            self._history_session(session, user_id, session_token)
            old = self._existing(session, user_id, "purchase", key, payload)
            if old is not None:
                return self._purchase_view(old)
            stamp = now().isoformat()
            row = PurchaseRecord(id=str(uuid4()), user_id=user_id, created_at=stamp, updated_at=stamp,
                                 offer_id=offer_id, shop_id=shop_id, source=source, selected_size=selected_size,
                                 intent_json=encoded_intent)
            session.add(row)
            self._remember_key(session, user_id, "purchase", key, payload, row.id)
            self._trim(session, user_id, "purchase")
            return self._purchase_view(row)

    @staticmethod
    def _cursor_key(user: UserRecord, kind: str) -> bytes:
        material = "SaleAI history v1:" + kind + ":" + user.id + ":" + user.password_hash
        return hashlib.sha256(material.encode()).digest()

    def _decode_cursor(self, user: UserRecord, kind: str, cursor: str | None) -> tuple[str, str] | None:
        if cursor is None:
            return None
        try:
            if len(cursor) > 1024:
                raise ValueError
            payload, signature = cursor.split(".")
            expected = hmac.new(self._cursor_key(user, kind), payload.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature):
                raise ValueError
            data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            if not isinstance(data, list) or len(data) != 2:
                raise ValueError
            stamp, identifier = data
            datetime.fromisoformat(stamp)
            UUID(identifier)
            return stamp, identifier
        except (ValueError, TypeError, UnicodeError):
            raise fail(422, "Cursor lịch sử không hợp lệ hoặc không thuộc tài khoản này.") from None

    def _next_cursor(self, user: UserRecord, kind: str, row: SearchRecord | PurchaseRecord) -> str:
        raw = json.dumps([row.created_at, row.id], separators=(",", ":")).encode()
        payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        return payload + "." + hmac.new(self._cursor_key(user, kind), payload.encode(), hashlib.sha256).hexdigest()

    def _history(self, user_id: str, kind: str, limit: int, cursor: str | None):
        try:
            limit = page_size(limit)
        except ValueError:
            raise fail(422, "Giới hạn mỗi trang từ 1 đến 50 bản ghi.") from None
        model = SearchRecord if kind == "search" else PurchaseRecord
        with self._db() as session:
            user = self._owner(session, user_id)
            position = self._decode_cursor(user, kind, cursor)
            query = select(model).where(model.user_id == user_id)
            if position is not None:
                stamp, identifier = position
                query = query.where(or_(model.created_at < stamp,
                                        and_(model.created_at == stamp, model.id < identifier)))
            rows = session.exec(query.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1)).all()
            next_cursor = self._next_cursor(user, kind, rows[limit - 1]) if len(rows) > limit else None
            convert = self._search_view if kind == "search" else self._purchase_view
            return {"items": [convert(row) for row in rows[:limit]], "next_cursor": next_cursor}

    def search_history(self, user_id: str, limit: int = 20, cursor: str | None = None) -> SearchHistoryPage:
        return SearchHistoryPage(**self._history(user_id, "search", limit, cursor))

    def purchases(self, user_id: str, limit: int = 20, cursor: str | None = None) -> PurchaseHistoryPage:
        return PurchaseHistoryPage(**self._history(user_id, "purchase", limit, cursor))

    def delete_search_history(self, user_id: str) -> None:
        with self._db(write=True) as session:
            self._owner(session, user_id)
            session.exec(delete(SearchRecord).where(SearchRecord.user_id == user_id))
            session.exec(delete(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id,
                                                         IdempotencyRecord.kind == "search"))

    def update_purchase(self, user_id: str, identifier: str, value: PurchaseUpdate) -> PurchaseHistoryItem:
        with self._db(write=True) as session:
            self._owner(session, user_id)
            row = session.get(PurchaseRecord, identifier)
            if row is None or row.user_id != user_id:
                raise fail(404, "Không tìm thấy bản ghi mua sắm.")
            row.state = "self_reported_purchased"
            if "paid_vnd" in value.model_fields_set:
                row.paid_vnd = None if value.paid_vnd is None else money_vnd(value.paid_vnd)
            row.updated_at = now().isoformat()
            session.add(row)
            return self._purchase_view(row)

    def delete_purchase(self, user_id: str, identifier: str) -> None:
        with self._db(write=True) as session:
            self._owner(session, user_id)
            row = session.get(PurchaseRecord, identifier)
            if row is None or row.user_id != user_id:
                raise fail(404, "Không tìm thấy bản ghi mua sắm.")
            session.delete(row)
            session.exec(delete(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id,
                         IdempotencyRecord.kind == "purchase", IdempotencyRecord.reference_id == identifier))

    def delete_account(self, user_id: str, password: str, ip: str) -> None:
        with self._db() as session:
            user = self._owner(session, user_id)
            snapshot = user.password_hash
            username = user.username
        self._throttle(ip, username)
        if not password_matches(password, snapshot):
            raise fail(401, "Mật khẩu chưa đúng; tài khoản chưa bị xóa.")
        with self._db(write=True) as session:
            user = self._owner(session, user_id)
            if not hmac.compare_digest(user.password_hash, snapshot):
                raise fail(401, "Hãy đăng nhập lại trước khi xóa tài khoản.")
            for model in (IdempotencyRecord, PurchaseRecord, SearchRecord, BalanceRecord,
                          AccountProfileRecord, SessionRecord):
                session.exec(delete(model).where(model.user_id == user_id))
            session.delete(user)
