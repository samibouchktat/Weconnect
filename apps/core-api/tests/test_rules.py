from datetime import UTC, datetime
from uuid import uuid4

from conftest import ADMIN, OTHER, bearer, login
from sqlalchemy.ext.asyncio import AsyncSession
from test_dashboards import source
from weconnect_contracts.telemetry import TelemetryValidated

from app.modules.rules.engine import process_event

ROOT = "/api/v1/rules"
INBOX = "/api/v1/notifications"


def build_rule(owned, revision, target, target_revision, *, cooldown=60):
    fields = {row["key"]: row["id"] for row in revision["telemetry"]}
    return {
        "name": "Surveiller le capteur",
        "device_id": owned["id"],
        "trigger_definition_id": fields["temp"],
        "cooldown_seconds": cooldown,
        "mode": "OR",
        "conditions": [
            {"definition_id": fields["temp"], "operator": "LT", "value": 25},
            {"definition_id": fields["state"], "operator": "EQ", "value": True},
        ],
        "actions": [
            {
                "kind": "COMMAND",
                "device_id": target["id"],
                "definition_id": target_revision["commands"][0]["id"],
                "parameters": {"enabled": True},
            },
            {"kind": "IN_APP", "title": "Température faible", "message": "Contrôler le capteur."},
            {"kind": "EMAIL", "title": "Température faible", "message": "Contrôler le capteur."},
        ],
    }


def test_rule_dry_run_no_effect_and_ownership(app_client):
    owner = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    admin = bearer(login(app_client, ADMIN))
    sensor, profile = source(app_client, owner, "Capteur de recette")
    foreign, foreign_profile = source(app_client, other, "Actionneur tiers")
    forbidden = build_rule(sensor, profile, foreign, foreign_profile)
    assert app_client.post(ROOT, headers=owner, json=forbidden).status_code == 404

    eligible = build_rule(sensor, profile, sensor, profile)
    response = app_client.post(ROOT, headers=owner, json=eligible)
    assert response.status_code == 201, response.text
    rule = response.json()
    assert rule["enabled"] is False
    path = f"{ROOT}/{rule['id']}"
    assert app_client.get(path, headers=admin).status_code == 403
    assert app_client.get(path, headers=other).status_code == 404
    result = app_client.post(
        path + "/dry-run", headers=owner, json={"values": {"temp": 23, "state": False}}
    )
    assert result.status_code == 200, result.text
    assert result.json()["decision"] == "TRIGGERED"
    assert [row["result"] for row in result.json()["conditions"]] == ["MATCH", "NO_MATCH"]
    incomplete = app_client.post(path + "/dry-run", headers=owner, json={"values": {"temp": 23}})
    assert incomplete.json()["decision"] == "INCOMPLETE"
    assert app_client.get(path + "/executions", headers=owner).json() == []
    assert app_client.get(INBOX, headers=owner).json() == {"items": [], "unread": 0}
    assert (
        app_client.patch(path, headers=owner, json={"revision": 2, "enabled": True}).status_code
        == 409
    )
    assert app_client.delete(path, headers=other).status_code == 404
    assert app_client.delete(path, headers=owner).status_code == 204
    assert app_client.get(path, headers=owner).status_code == 404


def test_rule_runs_once_rearms_blocks_cooldown_and_pauses_on_archive(app_client):
    owner = bearer(login(app_client))
    other = bearer(login(app_client, OTHER))
    sensor, profile = source(app_client, owner, "Capteur à seuil")
    target, target_profile = source(app_client, owner, "Actionneur de recette")
    draft = build_rule(sensor, profile, target, target_profile)
    rule = app_client.post(ROOT, headers=owner, json=draft).json()
    path = f"{ROOT}/{rule['id']}"
    response = app_client.patch(path, headers=owner, json={"enabled": True, "revision": 1})
    assert response.status_code == 200, response.text

    async def ingest(values, item=None):
        now = datetime.now(UTC)
        event_id = uuid4()
        event = item or TelemetryValidated(
            event_id=event_id,
            timestamp=now,
            correlation_id=event_id,
            payload={
                "device_id": sensor["id"],
                "profile_id": profile["id"],
                "values": values,
                "received_at": now,
                "measured_at": now,
            },
        )
        async with AsyncSession(app_client.app.state.test_engine) as db, db.begin():
            await process_event(db, event)
        return event

    event = app_client.portal.call(ingest, {"temp": 18, "state": False})
    renamed = app_client.patch(
        path,
        headers=owner,
        json={
            "revision": 2,
            "configuration": {**draft, "name": "Capteur renommé"},
        },
    )
    assert renamed.is_success
    app_client.portal.call(ingest, {}, event)
    app_client.portal.call(ingest, {"temp": 17, "state": False})
    app_client.portal.call(ingest, {"temp": 28})
    app_client.portal.call(ingest, {"temp": 18, "state": False})
    history = app_client.get(path + "/executions", headers=owner).json()
    assert len(history) == 1
    assert [item["status"] for item in history[0]["actions"]] == ["PENDING", "ACCEPTED", "FAILED"]
    assert history[0]["actions"][2]["detail"] == "Adresse e-mail non vérifiée."
    sent = history[0]["actions"][0]["resource_id"]
    assert (
        app_client.get(f"/api/v1/commands/{sent}", headers=owner).json()["source"] == "AUTOMATION"
    )
    app_client.portal.call(ingest, {"temp": 28, "state": False})
    app_client.portal.call(ingest, {"temp": 18, "state": False})
    history = app_client.get(path + "/executions", headers=owner).json()
    assert [row["outcome"] for row in history] == ["COOLDOWN", "TRIGGERED"]
    assert history[0]["actions"] == []
    inbox = app_client.get(INBOX, headers=owner).json()
    identifier = inbox["items"][0]["id"]
    assert inbox["unread"] == 1
    assert len(inbox["items"]) == 1
    assert app_client.get(INBOX, headers=other).json()["unread"] == 0
    assert (
        app_client.patch(f"{INBOX}/{identifier}", headers=other, json={"read": True}).status_code
        == 404
    )
    assert (
        app_client.patch(f"{INBOX}/{identifier}", headers=owner, json={"read": True}).status_code
        == 200
    )
    assert app_client.get(INBOX, headers=owner).json()["unread"] == 0

    assert app_client.delete(f"/api/v1/devices/{target['id']}", headers=owner).status_code == 204
    assert app_client.get(path, headers=owner).json()["enabled"] is False


def test_smtp_retry_limit_and_ambiguous_claim(app_client, monkeypatch):
    from datetime import timedelta

    from conftest import CLIENT
    from pydantic import SecretStr
    from sqlalchemy import select, update

    from app.core.settings import Settings
    from app.modules.notifications.models import NotificationDelivery
    from app.modules.users.models import User
    from app.workers import notifications

    owner = bearer(login(app_client))
    sensor, profile = source(app_client, owner, "Source SMTP")
    body = build_rule(sensor, profile, sensor, profile, cooldown=0)
    body["actions"] = [body["actions"][2]]
    rule = app_client.post(ROOT, headers=owner, json=body).json()
    path = f"{ROOT}/{rule['id']}"
    assert app_client.patch(path, headers=owner, json={"revision": 1, "enabled": True}).is_success
    engine = app_client.app.state.test_engine
    settings = Settings(postgres_password=SecretStr("fixture"), redis_password=SecretStr("fixture"))
    calls = []

    def temporary_failure(_settings, _notification, address):
        calls.append(address)
        return "RETRY_PENDING", "SMTP_451"

    monkeypatch.setattr(notifications, "submit", temporary_failure)

    async def exercise():
        async with AsyncSession(engine) as db, db.begin():
            client = await db.scalar(select(User).where(User.email == CLIENT))
            client.email_verified = True

        async def publish(temp):
            now = datetime.now(UTC)
            identifier = uuid4()
            event = TelemetryValidated(
                event_id=identifier,
                correlation_id=identifier,
                timestamp=now,
                payload={
                    "device_id": sensor["id"],
                    "profile_id": profile["id"],
                    "values": {"temp": temp, "state": False},
                    "received_at": now,
                    "measured_at": now,
                },
            )
            async with AsyncSession(engine) as db, db.begin():
                await process_event(db, event)

        async def advance():
            async with AsyncSession(engine) as db, db.begin():
                await db.execute(
                    update(NotificationDelivery).values(
                        next_attempt_at=datetime.now(UTC) - timedelta(seconds=1),
                    )
                )

        await publish(18)
        for _ in range(3):
            assert await notifications.deliver_one(engine, settings)
            await advance()
        assert not await notifications.deliver_one(engine, settings)
        assert len(calls) == 3

        await publish(55)
        await publish(18)
        async with AsyncSession(engine) as db, db.begin():
            assert await notifications.claim(db)
        await advance()
        assert not await notifications.deliver_one(engine, settings)
        assert len(calls) == 3

    app_client.portal.call(exercise)
    history = app_client.get(path + "/executions", headers=owner).json()
    assert [row["actions"][0]["status"] for row in history] == ["FAILED", "FAILED"]
    assert [row["actions"][0]["detail"] for row in history] == ["SMTP_RESULT_AMBIGUOUS", "SMTP_451"]
