$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot "../..")
try {
    $web = docker compose --profile dev port frontend 8080
    if ($LASTEXITCODE -or ($web -notmatch '^127\.0\.0\.1:\d+$')) { throw 'Frontend port unavailable.' }

    foreach ($probe in @(
        @{ Service = 'core-api'; Port = 8000 },
        @{ Service = 'core-worker'; Port = 8001 },
        @{ Service = 'protocol-gateway'; Port = 8000 }
    )) {
        docker compose --profile dev exec -T $probe.Service python /srv/check-http.py $probe.Port
        if ($LASTEXITCODE) { throw "Unexpected internal readiness report for $($probe.Service)." }
        Write-Host "$($probe.Service) internal readiness => up"
    }

    $page = Invoke-WebRequest -Uri "http://$web/connexion" -UseBasicParsing -TimeoutSec 8
    if ($page.StatusCode -ne 200 -or $page.Content -notmatch '<wc-root>') {
        throw 'Angular application is unavailable.'
    }

    function Assert-HttpStatus($method, $path, $expected) {
        try {
            $response = Invoke-WebRequest -Method $method -Uri "http://$web$path" -UseBasicParsing -TimeoutSec 8
            $actual = [int]$response.StatusCode
        } catch {
            if ($null -eq $_.Exception.Response) { throw }
            $actual = [int]$_.Exception.Response.StatusCode
        }
        if ($actual -ne $expected) { throw "Expected HTTP $expected for $method $path, got $actual." }
        Write-Host "$method $path => HTTP $actual"
    }

    Assert-HttpStatus GET '/api/v1/admin/health' 401
    Assert-HttpStatus GET '/api/v1/openapi.json' 401
    Assert-HttpStatus GET '/health/ready' 404
    Assert-HttpStatus GET '/health/worker/ready' 404
    Assert-HttpStatus GET '/health/gateway/ready' 404
    Assert-HttpStatus GET '/api/v1/health/ready' 404
    Assert-HttpStatus GET '/api/v1/users' 401
    Assert-HttpStatus GET '/api/v1/device-profiles' 401
    Assert-HttpStatus POST '/api/v1/auth/refresh' 403
    Assert-HttpStatus GET '/api/v1/devices' 401
    Assert-HttpStatus GET '/api/v1/protocols' 401
    Assert-HttpStatus GET '/api/v1/admin/devices' 401
    Assert-HttpStatus GET '/api/v1/admin/protocols' 401
    Assert-HttpStatus GET '/internal/v1/protocols' 404
    Assert-HttpStatus POST '/internal/v1/device-access/verify' 404
    Assert-HttpStatus POST '/internal/v1/device-access/authorize' 404
    Assert-HttpStatus POST '/api/v1/ws-ticket' 401
    Assert-HttpStatus POST '/iot/v1/telemetry' 401
    Assert-HttpStatus GET '/iot/v1/commands' 401
    Assert-HttpStatus GET '/api/v1/commands/11111111-1111-4111-8111-111111111111' 401
    Assert-HttpStatus GET '/internal/v1/commands/11111111-1111-4111-8111-111111111111/delivery' 404

    docker compose --profile dev exec -T core-api alembic current --check-heads
    if ($LASTEXITCODE) { throw 'Database is behind the current migration.' }

    @'
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

url = "http://protocol-gateway:8000/internal/v1/protocols"
try:
    urlopen(url, timeout=5).close()
except HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError("Gateway catalog accepted an unauthenticated call")
request = Request(url, headers={"Authorization": "Bearer " + os.environ["SERVICE_TOKEN"]})
with urlopen(request, timeout=5) as response:
    catalog = json.load(response)
    assert catalog["schema_version"] == 1
    registered = {item["protocol_id"]: item for item in catalog["protocols"]}
    assert all(registered[protocol]["available"] for protocol in ("mqtt", "http"))
'@ | docker compose --profile dev exec -T core-api python -
    if ($LASTEXITCODE) { throw 'Internal Gateway catalog authentication failed.' }
    Write-Host 'Gateway catalog: service token required and accepted.'

    @'
import os
from uuid import uuid4
from redis import Redis

with Redis(host=os.environ.get("REDIS_HOST", "redis"), password=os.environ["REDIS_PASSWORD"]) as client:
    run_id = uuid4()
    stream = "weconnect:smoke:outbox:" + run_id.hex
    try:
        fields = {"envelope": "test-only"}
        key = ("weconnect-smoke", run_id.bytes)
        first = client.xadd(stream, fields, idmp=key)
        replay = client.xadd(stream, fields, idmp=key)
        assert first == replay and client.xlen(stream) == 1
    finally:
        client.delete(stream)
'@ | docker compose --profile dev exec -T core-worker python -
    if ($LASTEXITCODE) { throw 'Redis Streams did not deduplicate the repeated event.' }
    Write-Host 'Redis Streams: duplicate publication acknowledged once.'

    docker compose --profile dev exec -T mosquitto sh -ec 'mosquitto_pub -V mqttv5 -q 1 -u weconnect-dev -P "$MOSQUITTO_PASSWORD" -t weconnect/health/check -n'
    if ($LASTEXITCODE) { throw 'Mosquitto rejected the development credential.' }
    docker compose --profile dev exec -T mosquitto sh -ec 'if mosquitto_pub -V mqttv5 -q 1 -t weconnect/health/check -n; then exit 1; fi'
    if ($LASTEXITCODE) { throw 'Mosquitto accepted an anonymous connection.' }
    Write-Host 'Mosquitto: authenticated publish accepted; anonymous connection rejected.'

    $mail = docker compose --profile dev port mailpit 8025
    if ($LASTEXITCODE -or ($mail -notmatch '^127\.0\.0\.1:\d+$')) { throw 'Mailpit port unavailable.' }
    $mailHealth = Invoke-WebRequest -Uri "http://$mail/readyz" -UseBasicParsing -TimeoutSec 8
    if ($mailHealth.StatusCode -ne 200) { throw 'Mailpit HTTP probe failed.' }
    @'
import smtplib
with smtplib.SMTP("mailpit", 1025, timeout=5) as client:
    assert client.noop()[0] == 250
'@ | docker compose --profile dev exec -T core-worker python -
    if ($LASTEXITCODE) { throw 'Mailpit SMTP is unavailable from the worker.' }
    Write-Host "Mailpit: http://$mail/ and internal SMTP are reachable."

    docker compose --profile dev ps
    if ($LASTEXITCODE) { throw 'Unable to list WEConnect services.' }
} finally {
    Pop-Location
}
