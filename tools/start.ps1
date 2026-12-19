param([switch]$Demo,[switch]$Background)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {throw 'Create the virtual environment first. See README.'}
$state = if ($Demo) {'.demo'} else {'.state'}
$arguments = @('-m','gateway.main')
if ($Demo) {
    $arguments += '--demo'
    if (-not (Test-Path -LiteralPath '.demo/gateway.json')) {
        & $python -m gateway.pair --demo
        if ($LASTEXITCODE -ne 0) {throw 'Demo setup failed'}
    }
    if (-not (Test-Path -LiteralPath '.demo/seeded')) {
        & $python -m tools.seed
        if ($LASTEXITCODE -ne 0) {throw 'Demo data setup failed'}
    }
}
if (-not (Test-Path -LiteralPath "$state/gateway.json")) {throw 'Run python -m gateway.pair first. See README.'}
if ($Background) {
    $p = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardError "$root\$state\gateway.log" -RedirectStandardOutput "$root\$state\run.log"
    Start-Sleep -Seconds 2
    if ($p.HasExited) {throw "Gateway failed. Check $state/gateway.log"}
    Write-Host "Started gateway PID $($p.Id). Password file $state/admin.txt"
} else {
    & $python @arguments
    exit $LASTEXITCODE
}
