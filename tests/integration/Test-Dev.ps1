$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot "../..")
try {
    $web = docker compose --profile dev port frontend 8080
    if ($LASTEXITCODE -or ($web -notmatch '^127\.0\.0\.1:\d+$')) { throw 'Frontend port unavailable.' }

    foreach ($probe in @(
        @{ Path = '/health/ready'; Service = 'core-api' },
        @{ Path = '/health/worker/ready'; Service = 'core-worker' },
        @{ Path = '/health/gateway/ready'; Service = 'protocol-gateway' }
    )) {
        $address = "http://$web$($probe.Path)"
        $health = Invoke-RestMethod -Uri $address -TimeoutSec 8
        if ($health.service -ne $probe.Service -or $health.status -ne 'up') {
            throw "Unexpected readiness report for $($probe.Service)."
        }
        Write-Host "$($probe.Service): $address => up"
    }

    $page = Invoke-WebRequest -Uri "http://$web/etat" -UseBasicParsing -TimeoutSec 8
    if ($page.StatusCode -ne 200 -or $page.Content -notmatch '<wc-shell>') {
        throw 'Angular shell is unavailable.'
    }
    $schema = Invoke-RestMethod -Uri "http://$web/api/v1/openapi.json" -TimeoutSec 8
    if (!$schema.paths.'/health/ready') { throw 'OpenAPI readiness contract is missing.' }

    if (!$schema.paths.'/api/v1/auth/login'.post -or !$schema.paths.'/api/v1/users'.get -or
        !$schema.paths.'/api/v1/device-profiles'.get) {
        throw 'Identity and profile API contracts are missing.'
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

    Assert-HttpStatus GET '/connexion' 200
    Assert-HttpStatus GET '/api/v1/users' 401
    Assert-HttpStatus GET '/api/v1/device-profiles' 401
    Assert-HttpStatus POST '/api/v1/auth/refresh' 403

    docker compose --profile dev exec -T core-api alembic current --check-heads
    if ($LASTEXITCODE) { throw 'Database is behind the current migration.' }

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
