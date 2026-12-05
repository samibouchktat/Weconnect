param([ValidateRange(30, 900)][int]$WaitTimeout = 180)

$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & (Join-Path $PSScriptRoot 'Initialize-Dev.ps1')
    Write-Host 'Active Docker containers and published TCP ports'
    docker ps --format 'table {{.Names}}\t{{.Ports}}'
    if ($LASTEXITCODE) { throw 'Docker Engine is inaccessible from this terminal.' }

    $raw = docker compose --profile dev config --format json
    if ($LASTEXITCODE) { throw 'Invalid WEConnect Compose configuration.' }
    $ports = ($raw -join "`n" | ConvertFrom-Json).services
    $seen = @{}
    foreach ($service in @('frontend', 'mosquitto', 'mailpit')) {
        $binding = @($ports.$service.ports)[0]
        $port = [int]$binding.published
        if ($seen.ContainsKey($port)) { throw "WEConnect declares TCP port $port more than once." }
        $seen[$port] = $service

        $running = docker compose --profile dev ps --status running -q $service
        if ($LASTEXITCODE) { throw "Unable to inspect WEConnect service $service." }
        if ($running) {
            $current = docker compose --profile dev port $service $binding.target
            if (($LASTEXITCODE -eq 0) -and ($current -eq "127.0.0.1:$port")) { continue }
        }

        $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
        try {
            $listener.ExclusiveAddressUse = $true
            $listener.Start()
        } catch {
            throw "TCP port $port for $service is unavailable. Set a free port in .env."
        } finally {
            $listener.Stop()
        }
    }

    docker compose --profile dev up -d --build --wait --wait-timeout $WaitTimeout
    if ($LASTEXITCODE) { throw 'WEConnect startup failed. Check docker compose --profile dev ps and logs.' }
    & ./tests/integration/Test-Dev.ps1
} finally {
    Pop-Location
}
