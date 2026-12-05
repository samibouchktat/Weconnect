# Generate unique local credentials without printing them or overwriting existing configuration.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$destination = Join-Path $root '.env'
if (Test-Path -LiteralPath $destination) {
    Write-Host '.env exists. Reusing it.'
    return
}

$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $template = [IO.File]::ReadAllText((Join-Path $root '.env.example'))
    $settings = [regex]::Replace($template, '(?m)^(POSTGRES_PASSWORD|REDIS_PASSWORD|MOSQUITTO_PASSWORD)=\r?$', {
        param($match)
        $bytes = New-Object byte[] 32
        $rng.GetBytes($bytes)
        $hex = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
        $match.Groups[1].Value + '=' + $hex
    })
    $file = [IO.File]::Open($destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try {
        $bytes = [Text.UTF8Encoding]::new($false).GetBytes($settings)
        $file.Write($bytes, 0, $bytes.Length)
    } finally {
        $file.Dispose()
    }
} finally {
    $rng.Dispose()
}
Write-Host 'Created local .env with unique credentials.'
