from io import BytesIO

from PIL import Image
from sqlalchemy import select

from app.models import (
    LearningEnrollment,
    LearningModule,
    LearningPath,
    LearningProgress,
    Notification,
    Role,
    User,
    UserActivity,
    UserRole,
)
from app.models import UserProfile

from conftest import csrf, register_and_verify


def add_learning_path(db):
    path = LearningPath(
        slug="network-security",
        title="Network Security",
        description="Analyze network traffic and defensive controls.",
        category="Networking",
        difficulty="Beginner",
        published=True,
    )
    db.add(path)
    db.flush()
    modules = [
        LearningModule(
            learning_path_id=path.id,
            slug=f"module-{position}",
            title=f"Module {position}",
            position=position,
            published=True,
        )
        for position in (1, 2)
    ]
    db.add_all(modules)
    db.flush()
    return path, modules


def test_dashboard_learning_enrollment_and_progress_are_user_scoped(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    current_user = client.get("/api/v1/auth/me")
    dashboard = client.get("/api/v1/users/me/dashboard")
    assert current_user.status_code == dashboard.status_code == 200
    assert dashboard.json()["user"] == current_user.json()
    assert dashboard.json()["capabilities"] == {
        "can_access_challenge_studio": False,
        "can_access_academy_content": False,
    }
    assert client.get("/api/v1/challenge-management/drafts").status_code == 403
    assert client.get("/api/v1/academy/admin/modules").status_code == 403

    with Session() as db:
        path, _ = add_learning_path(db)
        db.commit()
        path_id = str(path.id)

    enrolled = client.post(
        f"/api/v1/users/me/learning-paths/{path_id}/enroll",
        headers=csrf(client),
    )
    assert enrolled.status_code == 201
    with Session() as db:
        enrollment = db.scalar(select(LearningEnrollment))
        assert enrollment is not None
        progress_rows = db.scalars(
            select(LearningProgress)
            .join(LearningModule, LearningModule.id == LearningProgress.module_id)
            .where(LearningProgress.enrollment_id == enrollment.id)
            .order_by(LearningModule.position)
        ).all()
        assert len(progress_rows) == 2
        progress_id = str(progress_rows[0].id)

    updated = client.patch(
        f"/api/v1/users/me/learning-progress/{progress_id}",
        headers=csrf(client),
        json={"completed": True},
    )
    assert updated.status_code == 200
    enrollments = client.get("/api/v1/users/me/learning-enrollments")
    assert enrollments.status_code == 200
    item = enrollments.json()["items"][0]
    assert item["progress_percent"] == 50
    assert item["completed_modules"] == 1
    assert item["next_module_slug"] == "module-2"

    completed = client.patch(
        f"/api/v1/users/me/learning-progress/{progress_rows[1].id}",
        headers=csrf(client),
        json={"completed": True},
    )
    assert completed.status_code == 200
    finished = client.get("/api/v1/users/me/learning-enrollments").json()["items"][0]
    assert finished["completed"] is True
    assert finished["next_module_slug"] is None


def test_dashboard_capabilities_follow_platform_permissions(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        user = db.scalar(select(User).where(User.username == "learner"))
        author_role = db.scalar(
            select(Role).where(Role.scope == "platform", Role.name == "challenge_author")
        )
        db.add(UserRole(user_id=user.id, role_id=author_role.id))
        db.commit()

    dashboard = client.get("/api/v1/users/me/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["capabilities"] == {
        "can_access_challenge_studio": True,
        "can_access_academy_content": False,
    }


def test_duplicate_enrollment_and_cross_user_progress_are_rejected(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        path, _ = add_learning_path(db)
        db.commit()
        path_id = str(path.id)

    first = client.post(
        f"/api/v1/users/me/learning-paths/{path_id}/enroll",
        headers=csrf(client),
    )
    second = client.post(
        f"/api/v1/users/me/learning-paths/{path_id}/enroll",
        headers=csrf(client),
    )
    assert first.status_code == 201
    assert second.status_code == 409

    with Session() as db:
        progress = db.scalar(select(LearningProgress))
        progress_id = str(progress.id)

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="second@example.com", username="seconduser")
    denied = client.patch(
        f"/api/v1/users/me/learning-progress/{progress_id}",
        headers=csrf(client),
        json={"completed": True},
    )
    assert denied.status_code == 404


def test_completed_progress_is_monotonic_and_module_must_remain_published(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        path, modules = add_learning_path(db)
        db.commit()
        path_id = str(path.id)

    assert client.post(
        f"/api/v1/users/me/learning-paths/{path_id}/enroll",
        headers=csrf(client),
    ).status_code == 201
    with Session() as db:
        progress = db.scalar(select(LearningProgress))
        progress_id = str(progress.id)

    assert client.patch(
        f"/api/v1/users/me/learning-progress/{progress_id}",
        headers=csrf(client),
        json={"completed": True},
    ).status_code == 200
    reversed_result = client.patch(
        f"/api/v1/users/me/learning-progress/{progress_id}",
        headers=csrf(client),
        json={"completed": False},
    )
    assert reversed_result.status_code == 409

    with Session() as db:
        module = db.scalar(select(LearningModule).where(LearningModule.position == 2))
        module.published = False
        db.commit()
        progress = db.scalar(
            select(LearningProgress).where(
                LearningProgress.module_id == module.id
            )
        )
        hidden_progress_id = str(progress.id)

    hidden = client.patch(
        f"/api/v1/users/me/learning-progress/{hidden_progress_id}",
        headers=csrf(client),
        json={"completed": True},
    )
    assert hidden.status_code == 404


def test_unfinished_progress_can_be_replayed_without_completion(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        path, _ = add_learning_path(db)
        db.commit()
        path_id = str(path.id)

    assert client.post(
        f"/api/v1/users/me/learning-paths/{path_id}/enroll",
        headers=csrf(client),
    ).status_code == 201
    with Session() as db:
        progress = db.scalar(select(LearningProgress))
        progress_id = str(progress.id)

    resumed = client.patch(
        f"/api/v1/users/me/learning-progress/{progress_id}",
        headers=csrf(client),
        json={"completed": False},
    )
    assert resumed.status_code == 200
    assert resumed.json()["completed"] is False


def test_notification_access_is_isolated_and_can_be_read(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        learner = db.scalar(select(User).where(User.username == "learner"))
        notification = Notification(
            user_id=learner.id,
            title="Welcome",
            message="Welcome to TechGaule.",
        )
        db.add(notification)
        db.commit()
        notification_id = str(notification.id)

    listed = client.get("/api/v1/users/me/notifications")
    assert listed.status_code == 200
    assert listed.json()["unread_count"] >= 1
    assert any(
        item["title"] == "Welcome"
        for item in listed.json()["items"]
    )
    read = client.patch(
        f"/api/v1/users/me/notifications/{notification_id}/read",
        headers=csrf(client),
    )
    assert read.status_code == 200

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="second@example.com", username="seconduser")
    denied = client.patch(
        f"/api/v1/users/me/notifications/{notification_id}/read",
        headers=csrf(client),
    )
    assert denied.status_code == 404


def test_profile_activity_history_is_user_scoped(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    with Session() as db:
        current_user = db.scalar(select(User).where(User.username == "learner"))
        other_user = User(
            username="otherlearner",
            email="other@example.com",
            password_hash="unused-test-hash",
        )
        db.add(other_user)
        db.flush()
        db.add_all(
            [
                UserActivity(
                    user_id=current_user.id,
                    event_type="learning.enrolled",
                    description="Own learning event",
                ),
                UserActivity(
                    user_id=other_user.id,
                    event_type="learning.enrolled",
                    description="Another learner's private event",
                ),
            ]
        )
        db.commit()

    response = client.get("/api/v1/users/me/activity?page=1&page_size=20")

    assert response.status_code == 200
    body = response.json()
    descriptions = {item["description"] for item in body["items"]}
    assert body["total"] == len(body["items"])
    assert "Own learning event" in descriptions
    assert "Another learner's private event" not in descriptions


def test_avatar_upload_is_owned_and_retrieval_is_user_scoped(api):
    client, sender, _ = api
    register_and_verify(client, sender)

    buffer = BytesIO()
    Image.new("RGBA", (32, 32), (10, 140, 90, 255)).save(buffer, "PNG")
    buffer.seek(0)
    uploaded = client.post(
        "/api/v1/users/me/avatar",
        headers=csrf(client),
        files={"file": ("avatar.png", buffer.read(), "image/png")},
    )
    assert uploaded.status_code == 200
    avatar_url = uploaded.json()["profile_picture_url"]

    retrieved = client.get(avatar_url)
    assert retrieved.status_code == 200
    assert retrieved.headers["content-type"].startswith("image/")

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="second@example.com", username="seconduser")
    denied = client.get(avatar_url)
    assert denied.status_code == 404


def test_avatar_replacement_removes_old_file_and_keeps_new_file(api):
    client, sender, _ = api
    register_and_verify(client, sender)

    def png_payload(color):
        buffer = BytesIO()
        Image.new("RGBA", (32, 32), color).save(buffer, "PNG")
        buffer.seek(0)
        return buffer.read()

    first = client.post(
        "/api/v1/users/me/avatar",
        headers=csrf(client),
        files={"file": ("avatar-one.png", png_payload((10, 140, 90, 255)), "image/png")},
    )
    assert first.status_code == 200
    first_url = first.json()["profile_picture_url"]

    second = client.post(
        "/api/v1/users/me/avatar",
        headers=csrf(client),
        files={"file": ("avatar-two.png", png_payload((140, 20, 20, 255)), "image/png")},
    )
    assert second.status_code == 200
    second_url = second.json()["profile_picture_url"]
    assert second_url != first_url

    assert client.get(first_url).status_code == 404
    assert client.get(second_url).status_code == 200
