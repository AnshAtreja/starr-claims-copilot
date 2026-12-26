"""The chat over HTTP: who may ask, what is refused, and what the officer is shown."""

from uuid import uuid4

from fastapi.testclient import TestClient

from claims_api.main import create_app
from claims_infra.settings import Settings


def test_an_officer_asks_and_colleagues_see_the_question(workbench) -> None:
    claim_id = workbench.claim()
    path = f"/api/claims/{claim_id}/questions"
    assert workbench.client.get(path).status_code == 401
    assert workbench.client.post(path, json={"question": "Why?"}).status_code == 401
    workbench.sign_in("asha")
    before = workbench.client.get(path).json()
    assert before == {"open": True, "left": 40, "questions": []}
    asked = workbench.client.post(path, json={"question": "  Why is the room not paid in full? "})
    assert asked.status_code == 201

    workbench.sign_in("kiran")
    chat = workbench.client.get(path).json()
    assert chat["left"] == 40  # each person has a number of their own
    (question,) = chat["questions"]
    assert question.pop("asked_at")
    assert question == {
        "id": asked.json()["id"], "asked_by": "Asha Bhide", "waiting": True, "answer": None,
        "question": "Why is the room not paid in full?", "outdated": False,
        "steps": [], "so_far": [],
    }  # fmt: skip
    refused = workbench.client.post(path, json={"question": "And the rest?"})
    assert (refused.status_code, refused.json()["detail"]) == (
        409, "The question before this one is still being answered.",
    )  # fmt: skip
    workbench.sign_in("asha")
    assert workbench.client.get(path).json()["left"] == 39


def test_a_question_has_a_length_and_a_claim(workbench) -> None:
    workbench.sign_in()
    path = f"/api/claims/{workbench.claim()}/questions"
    for question in ("", "   ", "x" * 501):
        assert workbench.client.post(path, json={"question": question}).status_code == 422
    unknown = f"/api/claims/{uuid4()}/questions"
    assert workbench.client.get(unknown).status_code == 404
    assert workbench.client.post(unknown, json={"question": "Why?"}).status_code == 409


def test_nobody_asks_about_a_deleted_claim(workbench) -> None:
    workbench.sign_in()
    path = f"/api/claims/{workbench.claim()}"
    assert workbench.client.post(f"{path}/delete", json={"reason": "Twice"}).status_code == 204
    assert workbench.client.post(f"{path}/questions", json={"question": "Why?"}).status_code == 409


def test_without_a_model_or_a_number_there_is_no_chat(workbench, settings: Settings) -> None:
    claim_id = workbench.claim()
    for off in ({"extract_with_model": False}, {"chat_questions_per_day": 0}):
        app = create_app(settings.model_copy(update=off))
        with TestClient(app, base_url="https://claims.example") as client:
            workbench.client = client
            workbench.sign_in()
            path = f"/api/claims/{claim_id}/questions"
            assert client.get(path).json()["open"] is False
            refused = client.post(path, json={"question": "Why?"})
            assert (refused.status_code, refused.json()["detail"]) == (
                409, "The chat is switched off.",
            )  # fmt: skip
