import hashlib
import hmac
import os
import time

from fastapi import HTTPException, Request, Response

COOKIE = "lifeos_session"
SESSION_AGE = 12 * 60 * 60


def token_matches(value: str, token: str) -> bool:
    return hmac.compare_digest(value.encode(), token.encode())


def signature(token: str, expiry: str) -> str:
    return hmac.new(token.encode(), f"lifeos-session:{expiry}".encode(), hashlib.sha256).hexdigest()


def require_owner(request: Request) -> None:
    if request.app.state.trusted_preview:
        return
    token = request.app.state.owner_token
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token_matches(value, token):
        return
    expiry, _, supplied = request.cookies.get(COOKIE, "").partition(".")
    if (
        expiry.isascii() and expiry.isdigit() and len(expiry) <= 12
        and int(expiry) > time.time()
        and token_matches(supplied, signature(token, expiry))
    ):
        return
    raise HTTPException(401, "Sign in to access your workspace.")


def set_session(response: Response, token: str) -> None:
    expiry = str(int(time.time()) + SESSION_AGE)
    response.set_cookie(
        COOKIE, f"{expiry}.{signature(token, expiry)}", max_age=SESSION_AGE,
        httponly=True, secure=os.environ.get("LIFEOS_SECURE_COOKIE") == "1", samesite="lax",
    )
