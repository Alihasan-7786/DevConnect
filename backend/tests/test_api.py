import os
import uuid
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_devconnect.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-for-tests-123456")
os.environ.setdefault("OTP_PEPPER", "test-otp-pepper-that-is-long-enough-123456")

from fastapi.testclient import TestClient
import app.main as api_module

from app.main import (
    app,
    hash_password,
    verify_password,
    otp_digest,
    Base,
    engine,
    SessionLocal,
    User,
    EmailOTP,
    create_token,
)
client = TestClient(app)

def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_argon2_password_hash_uses_unique_salts():
    first = hash_password("CorrectHorseBattery1!")
    second = hash_password("CorrectHorseBattery1!")
    assert first != second
    assert first.startswith("$argon2")
    assert verify_password("CorrectHorseBattery1!", first)
    assert not verify_password("wrong-password", first)

def test_otp_digest_is_email_bound_and_not_plaintext():
    digest = otp_digest("person@example.com", "123456")
    assert digest != "123456"
    assert digest != otp_digest("other@example.com", "123456")

def test_protected_route_requires_token():
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_invalid_bearer_token_is_rejected():
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_login_otp_is_rejected_and_consumed():
    Base.metadata.create_all(bind=engine)
    email = f"expired-{uuid.uuid4().hex}@example.com"
    db = SessionLocal()
    row = EmailOTP(
        email=email,
        code_hash=otp_digest(email, "123456"),
        purpose="login",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    db.add(row)
    db.commit()
    local_client = TestClient(app, client=("192.0.2.21", 50021))

    try:
        response = local_client.post(
            "/api/auth/otp/verify",
            json={"email": email, "code": "123456"},
        )
        db.refresh(row)
        assert response.status_code == 401
        assert row.consumed is True
    finally:
        db.delete(row)
        db.commit()
        db.close()


def test_login_otp_attempt_limit_consumes_code():
    Base.metadata.create_all(bind=engine)
    email = f"attempts-{uuid.uuid4().hex}@example.com"
    db = SessionLocal()
    row = EmailOTP(
        email=email,
        code_hash=otp_digest(email, "123456"),
        purpose="login",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    db.add(row)
    db.commit()
    local_client = TestClient(app, client=("192.0.2.22", 50022))

    try:
        for _ in range(api_module.OTP_MAX_ATTEMPTS):
            response = local_client.post(
                "/api/auth/otp/verify",
                json={"email": email, "code": "000000"},
            )
            assert response.status_code == 401

        db.refresh(row)
        assert row.attempts == api_module.OTP_MAX_ATTEMPTS
        assert row.consumed is True
        assert local_client.post(
            "/api/auth/otp/verify",
            json={"email": email, "code": "123456"},
        ).status_code == 401
    finally:
        db.delete(row)
        db.commit()
        db.close()


def test_otp_request_rate_limit_is_enforced():
    local_client = TestClient(app, client=("192.0.2.23", 50023))
    email = f"rate-limit-{uuid.uuid4().hex}@example.com"

    responses = [
        local_client.post("/api/auth/otp/request", json={"email": email})
        for _ in range(4)
    ]

    assert [response.status_code for response in responses[:3]] == [200, 200, 200]
    assert responses[0].json() == responses[1].json() == responses[2].json()
    assert responses[3].status_code == 429


def test_local_development_registration_and_otp_login(monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(api_module, "ENVIRONMENT", "development")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    api_module.development_otps.clear()
    local_client = TestClient(app, client=("127.0.0.1", 50000))
    email = f"local-{uuid.uuid4().hex}@example.com"
    db = SessionLocal()

    try:
        registration = local_client.post(
            "/api/auth/register",
            json={
                "name": "Local Test User",
                "email": email,
                "password": "LocalTestPassword123!",
            },
        )
        assert registration.status_code == 202
        assert registration.json()["development_code_available"] is True
        assert "code" not in registration.json()

        code_response = local_client.get(
            "/api/auth/dev/otp",
            params={"email": email, "purpose": "verification"},
        )
        assert code_response.status_code == 200
        verification_code = code_response.json()["code"]
        verified = local_client.post(
            "/api/auth/verify-email",
            json={"email": email, "code": verification_code},
        )
        assert verified.status_code == 200

        requested = local_client.post(
            "/api/auth/otp/request",
            json={"email": email},
        )
        assert requested.status_code == 200
        login_code = local_client.get(
            "/api/auth/dev/otp",
            params={"email": email, "purpose": "login"},
        ).json()["code"]
        login = local_client.post(
            "/api/auth/otp/verify",
            json={"email": email, "code": login_code},
        )
        assert login.status_code == 200
        assert local_client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        ).status_code == 200
        assert local_client.post(
            "/api/auth/otp/verify",
            json={"email": email, "code": login_code},
        ).status_code == 401

        remote_client = TestClient(app, client=("192.0.2.1", 50001))
        assert remote_client.get(
            "/api/auth/dev/otp",
            params={"email": email, "purpose": "login"},
        ).status_code == 404

        unverified_email = f"pending-{uuid.uuid4().hex}@example.com"
        unknown_email = f"unknown-{uuid.uuid4().hex}@example.com"
        db.add(
            User(
                name="Pending Test User",
                email=unverified_email,
                password_hash=hash_password("PendingTestPassword123!"),
                email_verified=False,
            )
        )
        db.commit()
        unverified_request = local_client.post(
            "/api/auth/otp/request",
            json={"email": unverified_email},
        )
        alternate_local_client = TestClient(app, client=("127.0.0.2", 50002))
        unknown_request = alternate_local_client.post(
            "/api/auth/otp/request",
            json={"email": unknown_email},
        )
        assert unverified_request.json() == unknown_request.json()
        verification_code = local_client.get(
            "/api/auth/dev/otp",
            params={"email": unverified_email, "purpose": "auto"},
        ).json()["code"]
        pending_verified = local_client.post(
            "/api/auth/otp/verify",
            json={"email": unverified_email, "code": verification_code},
        )
        assert pending_verified.status_code == 200
        assert pending_verified.json()["email_verified"] is True
        alternate_local_client.post(
            "/api/auth/otp/request",
            json={"email": unverified_email},
        )
        pending_login_code = alternate_local_client.get(
            "/api/auth/dev/otp",
            params={"email": unverified_email, "purpose": "auto"},
        ).json()["code"]
        assert alternate_local_client.post(
            "/api/auth/otp/verify",
            json={"email": unverified_email, "code": pending_login_code},
        ).status_code == 200

        monkeypatch.setattr(api_module, "ENVIRONMENT", "production")
        assert local_client.get(
            "/api/auth/dev/otp",
            params={"email": email, "purpose": "login"},
        ).status_code == 404
        assert "/api/auth/dev/otp" not in app.openapi()["paths"]
        production_email = f"production-{uuid.uuid4().hex}@example.com"
        failed_registration = local_client.post(
            "/api/auth/register",
            json={
                "name": "Production Test User",
                "email": production_email,
                "password": "ProductionTestPassword123!",
            },
        )
        assert failed_registration.status_code == 503
        assert db.query(User).filter(User.email == production_email).first() is None
        assert (
            db.query(EmailOTP).filter(EmailOTP.email == production_email).count()
            == 0
        )
    finally:
        test_emails = (
            email,
            locals().get("unverified_email"),
            locals().get("production_email"),
        )
        db.query(EmailOTP).filter(EmailOTP.email.in_(test_emails)).delete(
            synchronize_session=False
        )
        for user in db.query(User).filter(User.email.in_(test_emails)).all():
            db.delete(user)
        db.commit()
        db.close()
        api_module.development_otps.clear()


def test_users_cannot_access_each_others_projects():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    suffix = uuid.uuid4().hex

    try:
        user_a = User(
            name="Test User A",
            email=f"usera-{suffix}@example.com",
            password_hash=hash_password("TestPassword123!"),
            email_verified=True,
        )

        user_b = User(
            name="Test User B",
            email=f"userb-{suffix}@example.com",
            password_hash=hash_password("TestPassword123!"),
            email_verified=True,
        )

        db.add_all([user_a, user_b])
        db.commit()
        db.refresh(user_a)
        db.refresh(user_b)

        token_a = create_token(user_a.id)
        token_b = create_token(user_b.id)

        # User A creates a project.
        response = client.post(
            "/api/projects",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "name": "Private Test Project",
                "description": "Ownership security test",
                "color": "#6c63ff",
            },
        )

        assert response.status_code == 201
        project_id = response.json()["id"]

        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}
        project_update = client.patch(
            f"/api/projects/{project_id}",
            headers=headers_a,
            json={
                "name": "Edited Test Project",
                "status": "completed",
                "description": "Edited description",
            },
        )
        assert project_update.status_code == 200
        assert project_update.json()["status"] == "completed"
        assert project_update.json()["name"] == "Edited Test Project"

        # User B must not view User A's project.
        assert client.get(
            f"/api/projects/{project_id}",
            headers=headers_b,
        ).status_code == 404

        # User B must not modify User A's project.
        assert client.patch(
            f"/api/projects/{project_id}",
            headers=headers_b,
            json={"name": "Hacked Project"},
        ).status_code == 404

        # User B must not delete User A's project.
        assert client.delete(
            f"/api/projects/{project_id}",
            headers=headers_b,
        ).status_code == 404

        # User A must still be able to access the project.
        assert client.get(
            f"/api/projects/{project_id}",
            headers=headers_a,
        ).status_code == 200

        # User A creates a task. User B must not read, update, or delete it.
        task_response = client.post(
            f"/api/projects/{project_id}/tasks",
            headers=headers_a,
            json={
                "title": "Private task",
                "description": "Ownership test",
                "priority": "high",
                "status": "todo",
                "due_date": "2027-01-15T12:00:00Z",
            },
        )
        assert task_response.status_code == 201
        task_id = task_response.json()["id"]
        assert client.patch(
            f"/api/tasks/{task_id}", headers=headers_b,
            json={"title": "Unauthorized edit"},
        ).status_code == 404
        assert client.delete(
            f"/api/tasks/{task_id}", headers=headers_b,
        ).status_code == 404
        task_update = client.patch(
            f"/api/tasks/{task_id}",
            headers=headers_a,
            json={
                "title": "Edited private task",
                "description": "Updated details",
                "status": "done",
                "priority": "low",
                "due_date": "2027-02-20T12:00:00Z",
            },
        )
        assert task_update.status_code == 200
        assert task_update.json()["priority"] == "low"
        assert task_update.json()["due_date"].startswith("2027-02-20")
        dashboard = client.get("/api/dashboard", headers=headers_a).json()
        assert dashboard["tasks"] == 1
        assert dashboard["completed_tasks"] == 1
        assert client.get(
            f"/api/projects/{project_id}",
            headers=headers_a,
        ).json()["tasks"][0]["title"] == "Edited private task"
        assert client.delete(
            f"/api/tasks/{task_id}", headers=headers_a,
        ).status_code == 204
        assert client.get(
            f"/api/projects/{project_id}",
            headers=headers_a,
        ).json()["tasks"] == []
        assert client.delete(
            f"/api/projects/{project_id}", headers=headers_a,
        ).status_code == 204
        assert client.get(
            f"/api/projects/{project_id}",
            headers=headers_a,
        ).status_code == 404

    finally:
        db.rollback()

        for email in [
            f"usera-{suffix}@example.com",
            f"userb-{suffix}@example.com",
        ]:
            user = db.query(User).filter(User.email == email).first()
            if user:
                db.delete(user)

        db.commit()
        db.close()
