from datetime import datetime, timedelta
import re

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
import pytest

from assessments.models import Assessment, AssessmentEvaluation
from profiles.models import Profile

User = get_user_model()


@pytest.mark.django_db
def test_students_page_requires_login(client):
    resp = client.get(reverse("assessor:students"))
    assert resp.status_code in (302, 303)


@pytest.mark.django_db
def test_students_page_admin_can_view_all_students(client):
    admin = User.objects.create_user(
        email="admin-students@example.com",
        password="adminpass",
        role="admin",
        is_staff=True,
    )
    s1 = User.objects.create_user(
        email="student1@example.com",
        password="pass1234",
        role="student",
        first_name="One",
        last_name="Student",
    )
    User.objects.create_user(
        email="student2@example.com",
        password="pass1234",
        role="student",
        first_name="Two",
        last_name="Student",
    )
    Profile.objects.update_or_create(user=s1, defaults={"student_number": "300000011"})

    client.force_login(admin)
    resp = client.get(reverse("assessor:students"))

    assert resp.status_code == 200
    assert b"All students" in resp.content
    assert b"student1@example.com" in resp.content
    assert b"student2@example.com" in resp.content


@pytest.mark.django_db
def test_students_page_teacher_is_denied(client):
    teacher = User.objects.create_user(
        email="teacher-students@example.com",
        password="teachpass",
        role="teacher",
        is_staff=True,
    )
    client.force_login(teacher)
    resp = client.get(reverse("assessor:students"))
    assert resp.status_code in (302, 303)


@pytest.mark.django_db
def test_students_page_filters_by_year(client):
    admin = User.objects.create_user(
        email="admin-years@example.com",
        password="adminpass",
        role="admin",
        is_staff=True,
    )
    s_old = User.objects.create_user(
        email="oldyear@example.com",
        password="pass1234",
        role="student",
    )
    s_new = User.objects.create_user(
        email="newyear@example.com",
        password="pass1234",
        role="student",
    )

    old_dt = timezone.make_aware(datetime(2025, 1, 10, 9, 0, 0))
    new_dt = timezone.make_aware(datetime(2026, 3, 1, 9, 0, 0))
    User.objects.filter(id=s_old.id).update(date_joined=old_dt)
    User.objects.filter(id=s_new.id).update(date_joined=new_dt)

    client.force_login(admin)
    resp = client.get(reverse("assessor:students"), {"year": "2025"})

    assert resp.status_code == 200
    assert b"oldyear@example.com" in resp.content
    assert b"newyear@example.com" not in resp.content


@pytest.mark.django_db
def test_dashboard_uses_profile_usn_when_evaluation_snapshot_is_blank(client):
    teacher = User.objects.create_user(
        email="teacher-dashboard@example.com",
        password="teachpass",
        role="teacher",
        is_staff=True,
    )
    student = User.objects.create_user(
        email="student-usn@example.com",
        password="pass1234",
        role="student",
        first_name="USN",
        last_name="Fallback",
    )
    Profile.objects.update_or_create(user=student, defaults={"student_number": "300009999"})
    assessment = Assessment.objects.create(user=student)
    AssessmentEvaluation.objects.create(
        assessment=assessment,
        student_email=student.email,
        student_usn="",
        submitted_at=timezone.now(),
        completion_duration=timedelta(minutes=10),
    )

    client.force_login(teacher)
    resp = client.get(reverse("assessor:teacher_home"))

    assert resp.status_code == 200
    assert b"300009999" in resp.content


def _make_teacher(email="teacher-detail@example.com"):
    return User.objects.create_user(
        email=email, password="teachpass", role="teacher", is_staff=True
    )


def _make_submitted_assessment(student_number, snapshot_usn):
    student = User.objects.create_user(
        email="student-detail@example.com",
        password="pass1234",
        role="student",
        first_name="Detail",
        last_name="Student",
    )
    profile, _ = Profile.objects.get_or_create(user=student)
    profile.student_number = student_number
    profile.save()
    assessment, _ = Assessment.objects.get_or_create(user=student)
    AssessmentEvaluation.objects.create(
        assessment=assessment,
        student_email=student.email,
        student_usn=snapshot_usn,
        submitted_at=timezone.now(),
        completion_duration=timedelta(minutes=10),
    )
    return assessment


@pytest.mark.django_db
def test_student_detail_shows_profile_usn_when_snapshot_is_blank(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")

    client.force_login(_make_teacher())
    resp = client.get(reverse("assessor:student_detail", args=[assessment.id]))

    assert resp.status_code == 200
    assert b"300001234" in resp.content
    assert b"student-detail@example.com" in resp.content


@pytest.mark.django_db
def test_student_detail_prefers_evaluation_snapshot_usn(client):
    assessment = _make_submitted_assessment(
        student_number="300001234", snapshot_usn="USN-SNAPSHOT-9"
    )

    client.force_login(_make_teacher())
    resp = client.get(reverse("assessor:student_detail", args=[assessment.id]))

    assert resp.status_code == 200
    assert b"USN-SNAPSHOT-9" in resp.content
    assert b"300001234" not in resp.content


@pytest.mark.django_db
def test_student_detail_shows_placeholder_when_no_usn(client):
    assessment = _make_submitted_assessment(student_number=None, snapshot_usn="")

    client.force_login(_make_teacher())
    resp = client.get(reverse("assessor:student_detail", args=[assessment.id]))

    assert resp.status_code == 200
    assert b"USN not set" in resp.content


def _set_exam(assessment, **fields):
    profile = assessment.user.profile
    for name, value in fields.items():
        setattr(profile, name, value)
    # Bypass Profile.save() normalisation; tests only check rendering.
    Profile.objects.filter(pk=profile.pk).update(**fields)


def _get_detail(client, assessment):
    client.force_login(_make_teacher())
    resp = client.get(reverse("assessor:student_detail", args=[assessment.id]))
    assert resp.status_code == 200
    return resp.content.decode()


@pytest.mark.django_db
def test_student_detail_shows_ielts_scores(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    _set_exam(
        assessment,
        has_recent_english_exam=True,
        exam_type="ielts",
        exam_date=datetime(2024, 3, 9).date(),
        reading_score="7.5",
        listening_score="8.0",
        writing_score="6.5",
        speaking_score="7.0",
        overall_score="7.5",
    )

    html = _get_detail(client, assessment)

    assert "English test" in html
    assert "IELTS" in html
    assert "9 Mar 2024" in html
    assert "6.5" in html
    assert ">8<" in html  # whole numbers drop the trailing ".0"
    assert "Use of English" not in html


@pytest.mark.django_db
def test_english_test_card_shows_overall_first_then_sections_in_order(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    _set_exam(
        assessment,
        has_recent_english_exam=True,
        exam_type="ielts",
        exam_date=datetime(2024, 3, 9).date(),
        reading_score="7.5",
        listening_score="8.0",
        writing_score="6.5",
        speaking_score="7.0",
        overall_score="7.5",
    )

    html = _get_detail(client, assessment)
    card = html[html.index('id="english-test-heading"') :]
    positions = [
        re.search(rf">\s*{label}\s*<", card).start()
        for label in ("Overall", "Listening", "Reading", "Writing", "Speaking")
    ]

    assert positions == sorted(positions)


@pytest.mark.django_db
def test_english_test_card_shows_skill_icons_in_skill_colours(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    _set_exam(
        assessment,
        has_recent_english_exam=True,
        exam_type="ielts",
        exam_date=datetime(2024, 3, 9).date(),
        reading_score="7.5",
        listening_score="8.0",
        writing_score="6.5",
        speaking_score="7.0",
        overall_score="7.5",
    )

    html = _get_detail(client, assessment)
    heading = html.index('id="english-test-heading"')
    card = html[heading : html.index("</section>", heading)]

    for skill in ("listening", "reading", "writing", "speaking"):
        assert f"text-{skill}" in card


@pytest.mark.django_db
def test_student_detail_shows_cambridge_grade_and_use_of_english(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    _set_exam(
        assessment,
        has_recent_english_exam=True,
        exam_type="c2",
        exam_date=datetime(2023, 6, 3).date(),
        reading_score="220",
        listening_score="200",
        writing_score="219",
        speaking_score="215",
        overall_score="214",
        cambridge_grade="b",
        cambridge_use_of_english="211",
    )

    html = _get_detail(client, assessment)

    assert "Cambridge C2 Proficiency" in html
    assert "Grade" in html and ">B<" in html
    assert "Use of English" in html and ">211<" in html


@pytest.mark.django_db
def test_student_detail_shows_no_recent_test_message(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    _set_exam(assessment, has_recent_english_exam=False, exam_type="")

    html = _get_detail(client, assessment)

    assert "No English test in the last five years" in html


@pytest.mark.django_db
def test_student_detail_without_profile_still_renders(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    Profile.objects.filter(user=assessment.user).delete()

    html = _get_detail(client, assessment)

    assert "English test" in html
    assert "No profile on file" in html


NEW_SPEAKING_LABEL = "Meets condition – in-sessional speaking recommended"


@pytest.mark.django_db
def test_decision_dropdown_offers_in_sessional_speaking_recommended(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")

    html = _get_detail(client, assessment)

    assert 'value="RECOMMENDED_IN_SESSIONAL_SPEAKING"' in html
    assert NEW_SPEAKING_LABEL in html
    # Ordered between "in-sessional support recommended" and "required (speaking focus)"
    assert (
        html.index('value="RECOMMENDED_IN_SESSIONAL"')
        < html.index('value="RECOMMENDED_IN_SESSIONAL_SPEAKING"')
        < html.index('value="REQUIRED_IN_SESSIONAL_SPEAKING"')
    )


@pytest.mark.django_db
def test_in_sessional_speaking_recommended_saves_and_shows_on_dashboard(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    client.force_login(_make_teacher())

    resp = client.post(
        reverse("assessor:student_detail", args=[assessment.id]),
        {"recommendation": "RECOMMENDED_IN_SESSIONAL_SPEAKING", "assessor_comment": ""},
    )

    assert resp.status_code in (302, 303)
    assessment.evaluation.refresh_from_db()
    assert assessment.evaluation.recommendation == "RECOMMENDED_IN_SESSIONAL_SPEAKING"
    dashboard = client.get(reverse("assessor:teacher_home")).content.decode()
    assert NEW_SPEAKING_LABEL in dashboard


def _archived_assessment():
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    ev = assessment.evaluation
    ev.recommendation = "REQUIRED_IN_SESSIONAL"
    ev.assessor_comment = "Original note"
    ev.exam_marked = True
    ev.exam_archived = True
    ev.save()
    return assessment


def _post_detail(client, assessment, data):
    return client.post(reverse("assessor:student_detail", args=[assessment.id]), data)


@pytest.mark.django_db
def test_unarchive_clears_flag_and_keeps_decision(client):
    assessment = _archived_assessment()
    client.force_login(_make_teacher())

    resp = _post_detail(client, assessment, {"action": "unarchive"})

    assert resp.status_code in (302, 303)
    ev = assessment.evaluation
    ev.refresh_from_db()
    assert ev.exam_archived is False
    assert ev.recommendation == "REQUIRED_IN_SESSIONAL"
    assert ev.assessor_comment == "Original note"
    assert ev.exam_marked is True


@pytest.mark.django_db
def test_decision_can_be_edited_after_unarchive(client):
    assessment = _archived_assessment()
    client.force_login(_make_teacher())
    _post_detail(client, assessment, {"action": "unarchive"})

    _post_detail(
        client,
        assessment,
        {"recommendation": "MET_CONDITION", "assessor_comment": "Updated note"},
    )

    ev = assessment.evaluation
    ev.refresh_from_db()
    assert ev.recommendation == "MET_CONDITION"
    assert ev.assessor_comment == "Updated note"


@pytest.mark.django_db
def test_archived_decision_rejects_edits(client):
    assessment = _archived_assessment()
    client.force_login(_make_teacher())

    _post_detail(
        client,
        assessment,
        {"recommendation": "MET_CONDITION", "assessor_comment": "Sneaky edit"},
    )

    ev = assessment.evaluation
    ev.refresh_from_db()
    assert ev.exam_archived is True
    assert ev.recommendation == "REQUIRED_IN_SESSIONAL"
    assert ev.assessor_comment == "Original note"


@pytest.mark.django_db
def test_student_cannot_unarchive(client):
    assessment = _archived_assessment()
    client.force_login(assessment.user)

    _post_detail(client, assessment, {"action": "unarchive"})

    ev = assessment.evaluation
    ev.refresh_from_db()
    assert ev.exam_archived is True


@pytest.mark.django_db
def test_unarchive_on_active_decision_changes_nothing(client):
    assessment = _make_submitted_assessment(student_number="300001234", snapshot_usn="")
    client.force_login(_make_teacher())

    resp = _post_detail(client, assessment, {"action": "unarchive"})

    assert resp.status_code in (302, 303)
    assessment.evaluation.refresh_from_db()
    assert assessment.evaluation.exam_archived is False


@pytest.mark.django_db
def test_archived_card_shows_unarchive_button(client):
    html = _get_detail(client, _archived_assessment())

    assert 'value="unarchive"' in html
    assert "Unarchive" in html
