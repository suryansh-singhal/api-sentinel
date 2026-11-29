from datetime import timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.tokens import TokenError, create_access_token, decode_access_token


def test_roundtrip() -> None:
    token = create_access_token(42)
    assert decode_access_token(token)["sub"] == "42"


def test_expired_token_rejected() -> None:
    with pytest.raises(TokenError, match="expired"):
        decode_access_token(create_access_token(1, timedelta(seconds=-10)))


def test_wrong_signature_rejected() -> None:
    forged = jwt.encode(
        {"sub": "1", "iat": 1, "exp": 4102444800, "typ": "access"},
        "other-secret-key-0123456789abcdef",
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_alg_none_rejected() -> None:
    forged = jwt.encode(
        {"sub": "1", "iat": 1, "exp": 4102444800, "typ": "access"}, key=None, algorithm="none"
    )
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_missing_claims_rejected() -> None:
    token = jwt.encode({"sub": "1"}, get_settings().secret_key, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_wrong_token_type_rejected() -> None:
    token = jwt.encode(
        {"sub": "1", "iat": 1, "exp": 4102444800, "typ": "refresh"},
        get_settings().secret_key,
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(token)
