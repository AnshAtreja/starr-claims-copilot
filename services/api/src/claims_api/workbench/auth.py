"""Signing in, and who is asking.

The browser holds the session token in a cookie that scripts cannot read and that other sites
cannot send, so page images load with a plain <img> and a form on another site cannot act for an
officer (ADR-0011).
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from claims_api.runtime import Runtime, RuntimeDep
from claims_core.review import Role
from claims_infra.db.users_repo import User, find_user, sign_in, sign_out, signed_in
from claims_infra.passwords import hash_password, verify_password

log = structlog.get_logger()

COOKIE = "starr_session"
LIFETIME = timedelta(hours=10)  # a working day
# Checked when the name is unknown, so the answer takes as long as for a wrong password.
_NOBODY = hash_password("nobody")
# A check is slow on purpose. It holds no database connection and has threads of its own, or others
# would wait for their claims while everybody signs in at nine o'clock.
_CHECKS = ThreadPoolExecutor(2, "password")


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class Me(BaseModel):
    username: str
    name: str
    role: Role
    # The most this person may pay against the draft; null: no limit.
    limit: Decimal | None


async def current_user(request: Request, runtime: RuntimeDep) -> User:
    token = request.cookies.get(COOKIE)
    if token:
        async with runtime.pool.connection() as conn:
            user = await signed_in(conn, token)
        if user:
            return user
    raise HTTPException(401, "Sign in first")


CurrentUser = Annotated[User, Depends(current_user)]

router = APIRouter(prefix="/api/session", tags=["session"])


@router.post("")
async def start(body: Credentials, response: Response, runtime: RuntimeDep) -> Me:
    name = body.username.strip().lower()
    _refuse_if_blocked(name, runtime)
    async with runtime.pool.connection() as conn:
        found = await find_user(conn, name)
    user, stored = found if found else (None, _NOBODY)
    loop = asyncio.get_running_loop()
    right = await loop.run_in_executor(_CHECKS, verify_password, body.password, stored)
    _refuse_if_blocked(name, runtime)  # of guesses that come all at once, none was blocked before
    if user is None or not right:
        runtime.throttle.failed(name)
        log.warning("sign_in_refused", user_id=str(user.id) if user else None)
        raise HTTPException(401, "Wrong username or password")
    async with runtime.pool.connection() as conn:
        token = await sign_in(conn, user, lifetime=LIFETIME)
    response.set_cookie(
        COOKIE, token, max_age=int(LIFETIME.total_seconds()), path="/api", httponly=True,
        samesite="strict", secure=runtime.settings.public_base_url.startswith("https://"),
    )  # fmt: skip
    return _me(user, runtime)


@router.get("")
async def who(user: CurrentUser, runtime: RuntimeDep) -> Me:
    return _me(user, runtime)


@router.delete("", status_code=204)
async def end(user: CurrentUser, request: Request, runtime: RuntimeDep) -> Response:
    async with runtime.pool.connection() as conn:
        await sign_out(conn, user, request.cookies[COOKIE])
    # Page images may be cached for a while; on a shared computer they must not stay behind.
    response = Response(status_code=204, headers={"Clear-Site-Data": '"cache"'})
    response.delete_cookie(COOKIE, path="/api")
    return response


def _refuse_if_blocked(name: str, runtime: Runtime) -> None:
    if runtime.throttle.blocked(name):
        raise HTTPException(429, "Too many wrong passwords. Try again in five minutes.")


def _me(user: User, runtime: Runtime) -> Me:
    limit = None if user.role is Role.SUPERVISOR else runtime.settings.officer_limit_inr
    return Me(username=user.username, name=user.name, role=user.role, limit=limit)
