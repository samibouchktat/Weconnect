import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from conftest import bearer, login
from test_devices import API, device, profile, verify

pytestmark = pytest.mark.skipif(
    not os.getenv("WE_CONNECT_TEST_DATABASE_URL"), reason="Requires PostgreSQL row locking"
)


def test_simultaneous_use_of_same_refresh_token_revokes_the_new_session(app_client):
    session = login(app_client)
    token = session.cookies.get("weconnect_refresh")
    gate = Barrier(2, timeout=10)

    def rotate():
        gate.wait()
        return app_client.post(
            "/api/v1/auth/refresh", headers={"Cookie": f"weconnect_refresh={token}"}
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(rotate) for _ in range(2)]
        responses = [future.result(timeout=15) for future in futures]

    assert sorted(response.status_code for response in responses) == [200, 401]
    newer = next(response for response in responses if response.status_code == 200)
    assert app_client.get("/api/v1/auth/me", headers=bearer(newer)).status_code == 401


def test_profile_version_numbers_remain_unique_on_simultaneous_edits(app_client):
    headers = bearer(login(app_client))
    revision = {
        "name": "Version concurrente",
        "telemetry": [{"label": "Mesure", "key": "input", "data_type": "INTEGER"}],
    }
    first = app_client.post(
        "/api/v1/device-profiles", headers=headers, json={**revision, "visibility": "PRIVATE"}
    )
    assert first.status_code == 201
    path = "/api/v1/device-profiles/" + first.json()["id"] + "/versions"
    gate = Barrier(2, timeout=10)

    def edit():
        gate.wait()
        return app_client.post(path, headers=headers, json=revision)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(edit) for _ in range(2)]
        responses = [future.result(timeout=15) for future in futures]
    assert sorted(response.status_code for response in responses) == [201, 409]


def test_simultaneous_device_rotations_leave_only_one_valid_secret(app_client):
    owner = bearer(login(app_client))
    registered = device(app_client, owner, profile(app_client, owner)).json()
    path = f"{API}/{registered['device']['id']}/credentials/rotate"
    gate = Barrier(2, timeout=10)

    def rotate():
        gate.wait()
        return app_client.post(path, headers=owner)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(rotate) for _ in range(2)]
        responses = [future.result(timeout=15) for future in futures]

    assert [response.status_code for response in responses] == [200, 200]
    assert verify(app_client, registered["credential"]).status_code == 401
    assert sorted(verify(app_client, response.json()).status_code for response in responses) == [
        200,
        401,
    ]
