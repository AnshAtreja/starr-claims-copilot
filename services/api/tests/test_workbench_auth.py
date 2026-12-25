"""Nothing about a claim is visible, and nothing can be done to one, without signing in."""

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

from claims_api.workbench import auth
from claims_api.workbench.throttle import ATTEMPTS, WINDOW_S, Throttle
from claims_infra.passwords import verify_password

OPEN_ROUTES = {("/healthz", "get"), ("/api/session", "post")}


def test_every_route_needs_a_session_but_sign_in_health_and_the_eval_hook(workbench: Any) -> None:
    client, checked = workbench.client, []
    for path, methods in client.app.openapi()["paths"].items():
        for method in methods:
            if (path, method) in OPEN_ROUTES or path.startswith("/api/eval/"):
                continue
            url = path.replace("{claim_id}", str(uuid4())).replace("{page_id}", str(uuid4()))
            assert client.request(method, url).status_code == 401, (method, path)
            checked.append(path)
    assert len(checked) >= 12


def test_the_cookie_cannot_be_read_by_scripts_or_sent_by_other_sites(workbench: Any) -> None:
    body = {"username": " Asha ", "password": "starr-officer-1"}
    response = workbench.client.post("/api/session", json=body)
    assert response.json() == {
        "username": "asha", "name": "Asha Bhide", "role": "officer", "limit": "100000",
    }  # fmt: skip
    cookie = response.headers["set-cookie"].lower()
    for part in ("httponly", "secure", "samesite=strict", "path=/api"):
        assert part in cookie
    assert workbench.client.get("/api/session").json()["name"] == "Asha Bhide"


def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(workbench: Any) -> None:
    answers = [
        workbench.client.post("/api/session", json={"username": name, "password": "not this"})
        for name in ("asha", "nobody-we-know")
    ]
    assert [a.status_code for a in answers] == [401, 401]
    assert answers[0].json() == answers[1].json()
    assert "set-cookie" not in answers[0].headers


def test_after_signing_out_the_old_cookie_is_worthless(workbench: Any) -> None:
    workbench.sign_in()
    stolen = workbench.client.cookies[auth.COOKIE]
    response = workbench.client.delete("/api/session")
    assert response.status_code == 204
    assert response.headers["clear-site-data"] == '"cache"'
    workbench.client.cookies.set(auth.COOKIE, stolen, domain="claims.example", path="/api")
    assert workbench.client.get("/api/session").status_code == 401
    events = [row["event_type"] for row in workbench.rows("select * from audit_events order by id")]
    assert events[-2:] == ["signed_in", "signed_out"]


def test_guessing_a_password_is_slowed_down_for_that_name_only() -> None:
    now = 0.0
    throttle = Throttle(clock=lambda: now)
    for _ in range(ATTEMPTS):
        assert not throttle.blocked("asha")
        throttle.failed("asha")
    assert throttle.blocked("asha")
    assert not throttle.blocked("kiran")
    now = WINDOW_S + 1
    assert not throttle.blocked("asha")


def test_a_blocked_name_waits_even_with_the_right_password(workbench: Any) -> None:
    for _ in range(ATTEMPTS):
        workbench.client.app.state.runtime.throttle.failed("asha")
    body = {"username": "asha", "password": "starr-officer-1"}
    assert workbench.client.post("/api/session", json=body).status_code == 429


def test_guesses_that_come_all_at_once_are_counted_too(workbench: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(auth, "verify_password", lambda password, stored: False)

    def guess(n: int) -> int:
        body = {"username": "asha", "password": f"guess {n}"}
        return int(workbench.client.post("/api/session", json=body).status_code)

    with ThreadPoolExecutor(30) as at_once:
        answers = Counter(at_once.map(guess, range(30)))
    assert answers == {401: ATTEMPTS, 429: 30 - ATTEMPTS}


def test_a_password_check_takes_nothing_others_wait_for(workbench: Any, monkeypatch: Any) -> None:
    pool, seen = workbench.client.app.state.runtime.pool, []

    def watched(password: str, stored: str) -> bool:
        connections = pool.get_stats()
        seen.append(connections["pool_size"] - connections["pool_available"])
        seen.append(threading.current_thread().name.partition("_")[0])
        return verify_password(password, stored)

    monkeypatch.setattr(auth, "verify_password", watched)
    workbench.sign_in()
    assert seen == [0, "password"]  # no connection, and not a thread that reads claims' pages


def test_demo_accounts_exist_only_when_asked_for(settings: Any, db: Any) -> None:
    from fastapi.testclient import TestClient

    from claims_api.main import create_app

    plain = settings.model_copy(update={"seed_demo_users": False})
    with TestClient(create_app(plain)) as client:
        body = {"username": "asha", "password": "starr-officer-1"}
        assert client.post("/api/session", json=body).status_code == 401
