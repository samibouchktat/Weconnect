# Generate unique credentials without displaying or rotating existing values.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$destination = Join-Path $root '.env'
$encoding = [Text.UTF8Encoding]::new($false)
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
function New-LocalSecret {
    $bytes = New-Object byte[] 32
    $rng.GetBytes($bytes)
    [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
}

try {
    if (Test-Path -LiteralPath $destination) {
        $stream = [IO.File]::Open(
            $destination, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None
        )
        try {
            $reader = [IO.StreamReader]::new($stream, $encoding, $true, 1024, $true)
            try { $content = $reader.ReadToEnd() } finally { $reader.Dispose() }
            if ($content -match '(?m)^JWT_SECRET=(?![ \t]*(?:#|\r?$))[^\r\n]+') {
                Write-Host '.env exists. Reusing it.'
                return
            }
            $secret = 'JWT_SECRET=' + (New-LocalSecret)
            if ($content -match '(?m)^JWT_SECRET=') {
                $updated = [regex]::Replace($content, '(?m)^JWT_SECRET=[^\r\n]*', $secret)
                $stream.Position = 0
                $bytes = $encoding.GetBytes($updated)
                $stream.Write($bytes, 0, $bytes.Length)
                $stream.SetLength($bytes.Length)
            } else {
                $bytes = $encoding.GetBytes("`n" + $secret + "`n")
                $stream.Write($bytes, 0, $bytes.Length)
            }
            Write-Host 'Created an authentication signing key for the existing environment.'
        } finally {
            $stream.Dispose()
        }
        return
    }

    $template = [IO.File]::ReadAllText((Join-Path $root '.env.example'))
    $settings = [regex]::Replace($template, '(?m)^(POSTGRES_PASSWORD|REDIS_PASSWORD|MOSQUITTO_PASSWORD|JWT_SECRET)=\r?$', {
        param($match)
        $match.Groups[1].Value + '=' + (New-LocalSecret)
    })
    $file = [IO.File]::Open($destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try {
        $bytes = $encoding.GetBytes($settings)
        $file.Write($bytes, 0, $bytes.Length)
    } finally {
        $file.Dispose()
    }
    Write-Host 'Created local .env with unique credentials.'
} finally {
    $rng.Dispose()
}
