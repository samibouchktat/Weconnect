# Run from the extracted kit. Copies reference files only; no application code, no push.
param([string]$ProjectPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Weconnect'))
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $ProjectPath -PathType Container)) {
    throw "Project folder not found: $ProjectPath. Extract original Weconnect.zip first or pass -ProjectPath."
}
$ProjectPath = (Resolve-Path -LiteralPath $ProjectPath).Path
$files = @('AGENTS.md','CAHIER_DES_CHARGES.md','ARCHITECTURE.md','ROADMAP.md','PROMPT_CODEX.md')
foreach ($name in $files) {
    $src = Join-Path $PSScriptRoot $name
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw "Missing kit file: $src" }
    $dst = Join-Path $ProjectPath $name
    if (Test-Path -LiteralPath $dst) {
        if ((Get-FileHash -LiteralPath $src).Hash -eq (Get-FileHash -LiteralPath $dst).Hash) { Write-Host "Already identical: $name"; continue }
        throw "Existing file differs: $dst. Back up and merge manually; no overwrite performed for this file."
    }
}
foreach ($name in $files) {
    $dst = Join-Path $ProjectPath $name
    if (-not (Test-Path -LiteralPath $dst)) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $dst; Write-Host "Copied: $name" }
}
Set-Location -LiteralPath $ProjectPath
Write-Host "Project: $ProjectPath"
if (Get-Command git -ErrorAction SilentlyContinue) {
    if (Test-Path -LiteralPath (Join-Path $ProjectPath '.git')) { git status --short; git remote -v }
    else { Write-Host 'No .git folder found. Initialize Git manually if this is your intended repository.' }
} else { Write-Host 'Git is not available on PATH.' }
foreach ($tool in @('docker','python','node','npm','codex','code')) {
    if (Get-Command $tool -ErrorAction SilentlyContinue) { Write-Host "$tool available" } else { Write-Host "$tool not found on PATH (may be optional)" }
}
Write-Host 'Open the project in Codex and submit PROMPT_CODEX.md. No Git push or commit was performed.'
