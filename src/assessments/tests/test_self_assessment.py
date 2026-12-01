# src/assessments/tests/test_self_assessment.py
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
import pytest

from assessments.models import Assessment, AssessmentEvaluation
from assessments.services.evaluation import _build_evaluation_inputs_from_assessment
from profiles.models import Profile

SELF_ASSESSMENT_MIN_WORDS = 50
SELF_ASSESSMENT_MAX_WORDS = 300
QUESTION_SNIPPET = "honest self-assessment of your academic English proficiency"


def _words(n: int) -> str:
    return " ".join(["word"] * n)


@pytest.fixture
def student(db, django_user_model):
    user = django_user_model.objects.create_user(
        email="self-assess@example.com",
        password="pass",
        role="student",
        first_name="Self",
        last_name="Assess",
    )
    prof, _ = Profile.objects.get_or_create(user=user)
    prof.phone = "+44 7777 777777"
    prof.subject_area = "other"
    prof.requires_uk_student_visa = True
    prof.academic_integrity_confirmed = True
    prof.has_recent_english_exam = False
    prof.student_number = "SA-USN-1"
    prof.full_clean()
    prof.save()
    return user


@pytest.fixture
def student_client(client, student):
    client.login(email=student.email, password="pass")
    return client


def _post(client, **data):
    return client.post(reverse("assessments:home"), data)


def _assessment(student) -> Assessment:
    assessment, _ = Assessment.objects.get_or_create(user=student)
    assessment.refresh_from_db()
    return assessment


# ── Student side ────────────────────────────────────────────────────────


def test_home_shows_self_assessment_question_first(student_client):
    resp = student_client.get(reverse("assessments:home"))

    html = resp.content.decode()
    assert resp.status_code == 200
    assert QUESTION_SNIPPET in html
    assert "unlocks after you submit your self-assessment" in html


def test_self_assessment_draft_saves_without_word_check(student_client, student):
    _post(student_client, action="self_assessment_save", self_assessment="Just a few words")

    assessment = _assessment(student)
    assert assessment.self_assessment_draft == "Just a few words"
    assert assessment.self_assessment_final == ""


def test_self_assessment_submit_rejects_too_few_words(student_client, student):
    short = _words(SELF_ASSESSMENT_MIN_WORDS - 1)
    _post(student_client, action="self_assessment_submit", self_assessment=short)

    assessment = _assessment(student)
    assert assessment.self_assessment_final == ""
    assert assessment.self_assessment_draft == short


def test_self_assessment_submit_rejects_too_many_words(student_client, student):
    _post(
        student_client,
        action="self_assessment_submit",
        self_assessment=_words(SELF_ASSESSMENT_MAX_WORDS + 1),
    )

    assert _assessment(student).self_assessment_final == ""


def test_self_assessment_submit_locks_answer(student_client, student):
    answer = _words(SELF_ASSESSMENT_MIN_WORDS)
    _post(student_client, action="self_assessment_submit", self_assessment=answer)

    assessment = _assessment(student)
    assert assessment.self_assessment_final == answer
    assert assessment.self_assessment_submitted_at is not None

    # Further edits are ignored once locked
    _post(student_client, action="self_assessment_save", self_assessment="changed")
    _post(
        student_client,
        action="self_assessment_submit",
        self_assessment=_words(SELF_ASSESSMENT_MIN_WORDS + 5),
    )
    assessment = _assessment(student)
    assert assessment.self_assessment_final == answer
    assert assessment.self_assessment_draft == answer


def test_writing_is_blocked_until_self_assessment_submitted(student_client, student):
    _post(student_client, action="save", writing_answer="My writing draft")

    assert _assessment(student).writing_answer_draft == ""


def test_writing_allowed_after_self_assessment_submitted(student_client, student):
    _post(
        student_client,
        action="self_assessment_submit",
        self_assessment=_words(SELF_ASSESSMENT_MIN_WORDS),
    )
    _post(student_client, action="save", writing_answer="My writing draft")

    assert _assessment(student).writing_answer_draft == "My writing draft"


def test_students_who_already_submitted_writing_are_not_asked(student_client, student):
    assessment = _assessment(student)
    assessment.writing_answer_final = _words(300)
    assessment.writing_submitted_at = timezone.now()
    assessment.save()

    resp = student_client.get(reverse("assessments:home"))

    assert QUESTION_SNIPPET not in resp.content.decode()


def test_self_assessment_never_reaches_ai_evaluation(student):
    assessment = _assessment(student)
    assessment.self_assessment_final = "UNIQUE-SELF-ASSESSMENT-MARKER"
    assessment.save()

    inputs = _build_evaluation_inputs_from_assessment(assessment)

    assert all("UNIQUE-SELF-ASSESSMENT-MARKER" not in text for text in inputs)


# ── Assessor side ───────────────────────────────────────────────────────


def _assessor_detail(client, django_user_model, assessment):
    teacher = django_user_model.objects.create_user(
        email="teacher-sa@example.com", password="pass", role="teacher", is_staff=True
    )
    AssessmentEvaluation.objects.get_or_create(
        assessment=assessment,
        defaults={
            "student_email": assessment.user.email,
            "submitted_at": timezone.now(),
            "completion_duration": timedelta(minutes=10),
        },
    )
    client.force_login(teacher)
    resp = client.get(reverse("assessor:student_detail", args=[assessment.id]))
    assert resp.status_code == 200
    return resp.content.decode()


def test_assessor_sees_self_assessment(client, django_user_model, student):
    assessment = _assessment(student)
    assessment.self_assessment_final = "I lived in Leeds for two years."
    assessment.self_assessment_submitted_at = timezone.now()
    assessment.save()

    html = _assessor_detail(client, django_user_model, assessment)

    assert "Self-assessment" in html
    assert "I lived in Leeds for two years." in html


def test_assessor_sees_not_provided_for_older_students(client, django_user_model, student):
    html = _assessor_detail(client, django_user_model, _assessment(student))

    assert "Self-assessment" in html
    assert "Not provided" in html
