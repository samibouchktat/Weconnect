from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from conftest import ADMIN, CLIENT, PASSWORD, bearer, login

COOKIE = "weconnect_refresh"


def test_normalized_login_roles_and_httponly_cookie(app_client):
    response = login(app_client, CLIENT.upper())
    assert response.json()["user"]["email"] == CLIENT
    assert response.json()["user"]["role"] == "CLIENT"
    assert response.json()["expires_in"] == 900
    assert COOKIE not in response.json()
    cookie = response.headers["set-cookie"].lower()
    for option in ("httponly", "secure", "samesite=strict", "path=/api/v1/auth"):
        assert option in cookie
    assert response.headers["cache-control"] == "no-store"
    assert login(app_client, ADMIN).json()["user"]["role"] == "ADMIN"


def test_unauthenticated_or_wrong_role_gets_no_account_list(app_client):
    assert app_client.get("/api/v1/users").status_code == 401
    credentials = bearer(login(app_client))
    assert app_client.get("/api/v1/users", headers=credentials).status_code == 403
    assert (
        app_client.post(
            "/api/v1/users",
            headers=credentials,
            json={
                "first_name": "T",
                "last_name": "Client",
                "email": "test@example.org",
                "password": PASSWORD,
            },
        ).status_code
        == 403
    )


def test_admin_creates_searches_and_edits_client_only(app_client):
    credentials = bearer(login(app_client, ADMIN))
    payload = {
        "first_name": "Nouveau",
        "last_name": "Client",
        "email": "NOUVEAU@example.org",
        "password": PASSWORD,
    }
    response = app_client.post("/api/v1/users", headers=credentials, json=payload)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["email"] == "nouveau@example.org"
    assert created["role"] == "CLIENT" and "password_hash" not in created
    assert app_client.post("/api/v1/users", headers=credentials, json=payload).status_code == 409
    promoted = app_client.post(
        "/api/v1/users", headers=credentials, json={**payload, "role": "ADMIN"}
    )
    assert promoted.status_code == 422
    rows = app_client.get("/api/v1/users?q=NOUVEAU&limit=5", headers=credentials).json()
    assert [row["id"] for row in rows] == [created["id"]]
    assert (
        app_client.patch(
            f"/api/v1/users/{created['id']}", headers=credentials, json={"first_name": "Modifié"}
        ).json()["first_name"]
        == "Modifié"
    )
    admin = app_client.get("/api/v1/auth/me", headers=credentials).json()
    assert (
        app_client.patch(
            f"/api/v1/users/{admin['id']}", headers=credentials, json={"status": "SUSPENDED"}
        ).status_code
        == 404
    )


def test_refresh_rotation_replay_revokes_family(app_client):
    first = login(app_client)
    old_cookie = first.cookies.get(COOKIE)
    rotated = app_client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200, rotated.text
    replacement = rotated.cookies.get(COOKIE)
    assert old_cookie and replacement and old_cookie != replacement
    assert app_client.get("/api/v1/auth/me", headers=bearer(first)).status_code == 200
    replay = app_client.post("/api/v1/auth/refresh", headers={"Cookie": f"{COOKIE}={old_cookie}"})
    assert replay.status_code == 401
    assert app_client.post("/api/v1/auth/refresh").status_code == 401
    assert app_client.get("/api/v1/auth/me", headers=bearer(rotated)).status_code == 401


def test_logout_revokes_access_and_refresh(app_client):
    credentials = bearer(login(app_client))
    response = app_client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert app_client.get("/api/v1/auth/me", headers=credentials).status_code == 401
    assert app_client.post("/api/v1/auth/refresh").status_code == 401


def test_suspend_revokes_all_sessions_and_reactivation_keeps_them_revoked(app_client):
    client_session = login(app_client)
    client_id = client_session.json()["user"]["id"]
    client_token = bearer(client_session)
    admin_token = bearer(login(app_client, ADMIN))
    result = app_client.patch(
        f"/api/v1/users/{client_id}", headers=admin_token, json={"status": "SUSPENDED"}
    )
    assert result.status_code == 200, result.text
    assert app_client.get("/api/v1/auth/me", headers=client_token).status_code == 401
    assert (
        app_client.post(
            "/api/v1/auth/refresh",
            headers={"Cookie": f"{COOKIE}={client_session.cookies.get(COOKIE)}"},
        ).status_code
        == 401
    )
    assert (
        app_client.post(
            "/api/v1/auth/login", json={"email": CLIENT, "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        app_client.patch(
            f"/api/v1/users/{client_id}", headers=admin_token, json={"status": "ACTIVE"}
        ).status_code
        == 200
    )
    assert app_client.get("/api/v1/auth/me", headers=client_token).status_code == 401
    login(app_client)


def test_password_change_verification_and_all_session_revocation(app_client):
    first = bearer(login(app_client))
    second = bearer(login(app_client))
    new_password = "different-strong-test-passphrase"
    endpoint = "/api/v1/auth/change-password"
    assert (
        app_client.post(
            endpoint,
            headers=second,
            json={
                "current_password": "wrong-password",
                "new_password": new_password,
            },
        ).status_code
        == 400
    )
    assert (
        app_client.post(
            endpoint,
            headers=second,
            json={
                "current_password": PASSWORD,
                "new_password": new_password,
            },
        ).status_code
        == 204
    )
    for credentials in (first, second):
        assert app_client.get("/api/v1/auth/me", headers=credentials).status_code == 401
    login(app_client, password=new_password)


def test_me_change_email_confirms_password_and_rejects_mass_assignment(app_client):
    token = bearer(login(app_client))
    endpoint = "/api/v1/auth/me"
    assert app_client.patch(endpoint, headers=token, json={"role": "ADMIN"}).status_code == 422
    assert (
        app_client.patch(endpoint, headers=token, json={"email": "changed@example.org"}).status_code
        == 422
    )
    assert (
        app_client.patch(endpoint, headers=token, json={"first_name": "Client A"}).json()[
            "first_name"
        ]
        == "Client A"
    )
    result = app_client.patch(
        endpoint,
        headers=token,
        json={
            "email": "changed@example.org",
            "current_password": PASSWORD,
        },
    )
    assert result.status_code == 200, result.text
    assert app_client.get(endpoint, headers=token).status_code == 401
    login(app_client, "changed@example.org")


@pytest.mark.parametrize("route", ["login", "refresh", "logout"])
def test_cookie_routes_require_exact_origin(app_client, route):
    data = {"email": CLIENT, "password": PASSWORD} if route == "login" else None
    assert (
        app_client.post(
            f"/api/v1/auth/{route}", headers={"Origin": "http://localhost:9999"}, json=data
        ).status_code
        == 403
    )
    app_client.headers.pop("Origin")
    assert app_client.post(f"/api/v1/auth/{route}", json=data).status_code == 403


def test_validation_never_reflects_password(app_client):
    secret = "not-to-be-echoed-" * 10
    result = app_client.post("/api/v1/auth/login", json={"email": CLIENT, "password": secret})
    assert result.status_code == 422
    assert secret not in result.text and '"input"' not in result.text


def test_brute_force_limit_after_ten_attempts(app_client):
    for _ in range(10):
        assert (
            app_client.post(
                "/api/v1/auth/login",
                json={"email": CLIENT, "password": "wrong-password"},
            ).status_code
            == 401
        )
    result = app_client.post(
        "/api/v1/auth/login",
        json={"email": CLIENT, "password": PASSWORD},
    )
    assert result.status_code == 429 and result.headers["retry-after"] == "60"


def test_expired_signed_access_token_is_rejected(app_client):
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(uuid4()),
            "sid": str(uuid4()),
            "jti": str(uuid4()),
            "iss": "weconnect",
            "aud": "weconnect-core",
            "iat": now - timedelta(minutes=20),
            "exp": now - timedelta(minutes=5),
        },
        "test-signing-key-with-at-least-32-bytes",
        algorithm="HS256",
    )
    assert (
        app_client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer " + expired}
        ).status_code
        == 401
    )


def test_browser_scopes_isolate_login_refresh_and_logout(app_client):
    scope_header = "X-WEConnect-Session"
    client_scope, admin_scope = uuid4(), uuid4()
    client_headers = {scope_header: str(client_scope)}
    admin_headers = {scope_header: str(admin_scope)}
    client = app_client.post(
        "/api/v1/auth/login",
        headers=client_headers,
        json={"email": CLIENT, "password": PASSWORD},
    )
    admin = app_client.post(
        "/api/v1/auth/login",
        headers=admin_headers,
        json={"email": ADMIN, "password": PASSWORD},
    )
    assert client.status_code == admin.status_code == 200
    assert client.cookies.get(f"{COOKIE}_{client_scope.hex}")
    assert admin.cookies.get(f"{COOKIE}_{admin_scope.hex}")
    assert "httponly" in admin.headers["set-cookie"].lower()

    # A scoped request cannot fall back to the shared API cookie.
    assert login(app_client, ADMIN).status_code == 200
    missing = app_client.post("/api/v1/auth/refresh", headers={scope_header: str(uuid4())})
    assert missing.status_code == 401
    malformed = app_client.post("/api/v1/auth/refresh", headers={scope_header: "invalid"})
    assert malformed.status_code == 422

    renewed_client = app_client.post("/api/v1/auth/refresh", headers=client_headers)
    renewed_admin = app_client.post("/api/v1/auth/refresh", headers=admin_headers)
    assert renewed_client.json()["user"]["role"] == "CLIENT"
    assert renewed_admin.json()["user"]["role"] == "ADMIN"
    assert app_client.post("/api/v1/auth/logout", headers=client_headers).status_code == 204
    assert app_client.post("/api/v1/auth/refresh", headers=client_headers).status_code == 401
    assert app_client.get("/api/v1/auth/me", headers=bearer(renewed_client)).status_code == 401
    assert app_client.get("/api/v1/auth/me", headers=bearer(renewed_admin)).status_code == 200
    assert (
        app_client.post("/api/v1/auth/refresh", headers=admin_headers).json()["user"]["role"]
        == "ADMIN"
    )
