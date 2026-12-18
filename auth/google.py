"""
google.py
─────────
Server-side "Sign in with Google" helpers. The browser only ever hands us a
Google ID token (a signed JWT); NOTHING it says is trusted until verified here:

  • signature  – against Google's published certs (RS256)
  • iss        – accounts.google.com
  • aud        – must equal OUR GOOGLE_CLIENT_ID (a token minted for another
                 app is rejected)
  • exp        – not expired
  • email_verified – must be true
  • nonce      – must be a nonce WE issued (HMAC-signed, short-lived) and each
                 nonce can be used once → a stolen/replayed ID token is useless

The client secret is NOT used (ID-token flow). It stays unused in .env.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import HTTPException

NONCE_TTL_S = 300
SIGNUP_TOKEN_TTL_S = 600
USED_COLLECTION = "auth_used_tokens"
_used_index_ready = False


def _client_id() -> str:
    cid = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    if not cid:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")
    return cid


def _secret() -> bytes:
    s = os.getenv("JWT_SECRET_KEY", "")
    if not s:
        raise HTTPException(status_code=500, detail="JWT_SECRET_KEY is not configured")
    return s.encode()


def _derived(purpose: str) -> bytes:
    """Per-purpose key so a token minted for one purpose can never validate as another
    (e.g. a signup token can never pass as an access token)."""
    return hmac.new(_secret(), purpose.encode(), hashlib.sha256).digest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


# ── nonce (anti-replay) ────────────────────────────────────────────────────
def issue_nonce() -> str:
    body = f"{_b64(secrets.token_bytes(16))}.{int(time.time()) + NONCE_TTL_S}"
    sig = _b64(hmac.new(_derived("google-nonce"), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def _check_nonce_format(nonce: str) -> None:
    try:
        rnd, exp, sig = nonce.split(".")
        body = f"{rnd}.{exp}"
        good = _b64(hmac.new(_derived("google-nonce"), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good) or int(exp) < time.time():
            raise ValueError
    except Exception:
        raise HTTPException(status_code=400, detail="Sign-in expired, please try again")


def consume_once(db, token_id: str, ttl_s: int) -> None:
    """Mark a nonce / signup-token as used; a second use is rejected (replay)."""
    global _used_index_ready
    col = db[USED_COLLECTION]
    if not _used_index_ready:
        try:
            col.create_index("expires_at", expireAfterSeconds=0)
        except Exception:
            pass
        _used_index_ready = True
    from pymongo.errors import DuplicateKeyError
    try:
        col.insert_one({"_id": token_id, "expires_at": datetime.now(timezone.utc) + timedelta(seconds=ttl_s * 2)})
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="Sign-in expired, please try again")


# ── Google ID-token verification ───────────────────────────────────────────
_certs_cache: dict[str, Any] = {"exp": 0.0, "resp": None}


def _request():
    """google-auth transport with a 1h cache of Google's signing certs (otherwise every
    login re-downloads them) and a short network timeout."""
    from google.auth.transport import requests as g_requests

    class _CachedRequest(g_requests.Request):
        def __call__(self, url, method="GET", body=None, headers=None, timeout=5, **kw):
            now = time.time()
            if method == "GET" and "googleapis.com/oauth2" in url and _certs_cache["resp"] is not None and _certs_cache["exp"] > now:
                return _certs_cache["resp"]
            resp = super().__call__(url, method=method, body=body, headers=headers, timeout=timeout, **kw)
            if method == "GET" and "googleapis.com/oauth2" in url and getattr(resp, "status", 0) == 200:
                _certs_cache.update(resp=resp, exp=now + 3600)
            return resp

    return _CachedRequest()


def verify_google_credential(credential: str, nonce: str) -> dict[str, Any]:
    """Returns {sub, email, name} for a fully verified Google identity, else raises 401."""
    _check_nonce_format(nonce)
    if not credential or len(credential) > 4096:
        raise HTTPException(status_code=401, detail="Google sign-in failed")
    from google.oauth2 import id_token

    try:
        info = id_token.verify_oauth2_token(credential, _request(), _client_id(), clock_skew_in_seconds=10)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Google sign-in failed")

    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status_code=401, detail="Google sign-in failed")
    if info.get("email_verified") is not True or not info.get("email") or not info.get("sub"):
        raise HTTPException(status_code=401, detail="Your Google email is not verified")
    if not hmac.compare_digest(str(info.get("nonce") or ""), nonce):
        raise HTTPException(status_code=401, detail="Google sign-in failed")
    return {
        "sub": str(info["sub"]),
        "email": str(info["email"]).strip().lower(),
        "name": str(info.get("name") or info["email"].split("@")[0]).strip()[:100],
    }


# ── short-lived "finish signup" token (Google verified, mobile still needed) ──
def issue_signup_token(identity: dict[str, Any]) -> str:
    now = int(time.time())
    return jwt.encode(
        {"purpose": "google_signup", "jti": secrets.token_urlsafe(16), "iat": now, "exp": now + SIGNUP_TOKEN_TTL_S, **identity},
        _derived("google-signup"),
        algorithm="HS256",
    )


def read_signup_token(token: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, _derived("google-signup"), algorithms=["HS256"])
        if claims.get("purpose") != "google_signup":
            raise ValueError
        return claims
    except Exception:
        raise HTTPException(status_code=400, detail="Sign-in expired, please try again")
