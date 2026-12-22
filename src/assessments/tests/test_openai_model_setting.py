# src/assessments/tests/test_openai_model_setting.py
"""The OpenAI model comes from settings.OPENAI_MODEL everywhere. No live API calls."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.urls import reverse
import pytest

from assessments import views
from assessments.models import Assessment
from assessments.services import evaluation, questions

QUESTIONS_REPLY = json.dumps({"question1": "Why?", "question2": "How?"})


def _fake_client(reply: str) -> MagicMock:
    client = MagicMock()
    message = SimpleNamespace(content=reply)
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=message)]
    )
    return client


def _model_sent(client: MagicMock) -> str:
    return client.chat.completions.create.call_args.kwargs["model"]


@pytest.fixture
def openai_client(monkeypatch):
    client = _fake_client(QUESTIONS_REPLY)
    for module in (questions, evaluation, views):
        monkeypatch.setattr(module, "get_openai_client", lambda: client)
    return client


def test_followup_questions_use_configured_model(settings, openai_client):
    settings.OPENAI_MODEL = "test-model"

    questions.generate_followups_from_statement("My statement")

    assert _model_sent(openai_client) == "test-model"


def test_evaluation_uses_and_reports_configured_model(settings, openai_client):
    settings.OPENAI_MODEL = "test-model"

    text, error, model_name = evaluation.generate_evaluation_for_assessment(Assessment())

    assert (text, error) == (QUESTIONS_REPLY, None)
    assert model_name == "test-model"
    assert _model_sent(openai_client) == "test-model"


def test_explicit_model_argument_wins_over_setting(settings, openai_client):
    settings.OPENAI_MODEL = "test-model"

    questions.generate_followups_from_statement("My statement", model="other-model")
    assert _model_sent(openai_client) == "other-model"

    _, _, model_name = evaluation.generate_evaluation_for_assessment(
        Assessment(), model="other-model"
    )
    assert model_name == "other-model"
    assert _model_sent(openai_client) == "other-model"


def test_connectivity_check_uses_configured_model(
    settings, openai_client, client, django_user_model, db
):
    settings.OPENAI_MODEL = "test-model"
    user = django_user_model.objects.create_user(
        email="llm-check@example.com", password="pass", role="admin"
    )
    client.force_login(user)

    resp = client.get(reverse("assessments:test"))

    assert resp.json()["model"] == "test-model"
    assert _model_sent(openai_client) == "test-model"


@pytest.mark.parametrize("role", ["student", "teacher", None])
def test_connectivity_check_is_admin_only(role, openai_client, client, django_user_model, db):
    if role:
        user = django_user_model.objects.create_user(
            email=f"{role}@example.com", password="pass", role=role
        )
        client.force_login(user)

    resp = client.get(reverse("assessments:test"))

    assert resp.status_code == 302
    openai_client.chat.completions.create.assert_not_called()
