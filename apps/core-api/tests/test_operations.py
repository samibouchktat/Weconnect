from uuid import uuid4

from conftest import ADMIN, bearer, login

ROOT = "/api/v1/admin"


def test_audit_controls_roles_filters_and_exposes_metadata_only(app_client):
    client = bearer(login(app_client))
    admin_login = login(app_client, ADMIN)
    admin = bearer(admin_login)
    admin_id = admin_login.json()["user"]["id"]
    for endpoint in ("/audit", "/notifications"):
        assert app_client.get(ROOT + endpoint).status_code == 401
        assert app_client.get(ROOT + endpoint, headers=client).status_code == 403

    history = app_client.get(
        ROOT + "/audit?action=auth.login&result=SUCCESS&limit=5", headers=admin
    )
    assert history.status_code == 200
    rows = history.json()
    assert len(rows) == 2
    latest = next(item for item in rows if item["actor_id"] == admin_id)
    assert latest["resource_type"] == "user"
    assert set(latest) == {
        "id",
        "actor_id",
        "action",
        "resource_type",
        "resource_id",
        "result",
        "correlation_id",
        "created_at",
    }
    matched = app_client.get(
        ROOT + f"/audit?correlation_id={latest['correlation_id']}", headers=admin
    )
    assert matched.json() == [latest]
    assert app_client.get(ROOT + "/audit?action=%25", headers=admin).json() == []
    assert app_client.get(ROOT + "/audit?limit=101", headers=admin).status_code == 422
    assert app_client.get(ROOT + "/audit?correlation_id=invalid", headers=admin).status_code == 422
    unknown = app_client.get(ROOT + f"/audit?correlation_id={uuid4()}", headers=admin)
    assert unknown.json() == []


def test_delivery_overview_exposes_only_channel_totals(app_client):
    admin = bearer(login(app_client, ADMIN))
    response = app_client.get(ROOT + "/notifications?hours=0", headers=admin)
    assert response.status_code == 200, response.text
    empty = {"pending": 0, "retry_pending": 0, "accepted": 0, "failed": 0}
    assert response.json() == {"since": None, "email": empty, "in_app": empty}
    assert app_client.get(ROOT + "/notifications?hours=721", headers=admin).status_code == 422
