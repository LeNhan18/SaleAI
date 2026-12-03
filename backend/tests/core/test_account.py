import pytest
from pydantic import ValidationError

from saleai.core.account import MAX_MONEY_VND, money_vnd, page_size
from saleai.schemas.account import BalanceInput, Credentials, PurchaseUpdate


@pytest.mark.parametrize("value", [0, 1, MAX_MONEY_VND])
def test_self_reported_money_preserves_exact_integer(value):
    assert money_vnd(value) == value
    assert BalanceInput(balance_vnd=value).balance_vnd == value


@pytest.mark.parametrize("value", [True, False, -1, 0.0, 12.5, "100", None, MAX_MONEY_VND + 1])
def test_money_does_not_coerce_or_round(value):
    with pytest.raises(ValueError):
        money_vnd(value)
    with pytest.raises(ValidationError):
        BalanceInput(balance_vnd=value)
    if value is not None:
        with pytest.raises(ValidationError):
            PurchaseUpdate(state="self_reported_purchased", paid_vnd=value)


@pytest.mark.parametrize("value", [0, 51, True, 1.0, "20", None])
def test_history_page_limit_is_strict_and_bounded(value):
    with pytest.raises(ValueError):
        page_size(value)


def test_credentials_normalize_only_username_and_keep_password_content():
    value = Credentials(username="AbC.Name", password="  exact password content  ")
    assert value.username == "abc.name"
    assert value.password == "  exact password content  "
    assert value.password not in repr(value)


@pytest.mark.parametrize("username", ["ab", "a" * 33, "a b", "ábc", "@abc", " abc ", True])
def test_username_requires_bounded_ascii_identifier(username):
    with pytest.raises(ValidationError):
        Credentials(username=username, password="a secure test password")


@pytest.mark.parametrize("password", ["a" * 14, "a" * 129, True, None])
def test_password_validation_enforces_contract(password):
    with pytest.raises(ValidationError):
        Credentials(username="test.user", password=password)
