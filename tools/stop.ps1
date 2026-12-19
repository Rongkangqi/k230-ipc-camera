# Stop the gateway running from this checkout's venv, including Windows' venv launcher.
param([switch]$Demo)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$expected = Join-Path $root '.venv\Scripts\python.exe'
$pattern = if ($Demo) { '\s-m\s+gateway\.main\s+--demo\s*$' } else { '\s-m\s+gateway\.main\s*$' }
$processes = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match $pattern })
$found = $false
foreach ($launcher in $processes) {
    if ($launcher.ExecutablePath -ne $expected) { continue }
    $found = $true
    $workers = @($processes | Where-Object { $_.ParentProcessId -eq $launcher.ProcessId })
    if ($workers.Count -eq 0) { $workers = @($launcher) }
    foreach ($worker in $workers) {
        $live = Get-CimInstance Win32_Process -Filter "ProcessId=$($worker.ProcessId)"
        if ($live -and $live.CreationDate -eq $worker.CreationDate -and $live.CommandLine -eq $worker.CommandLine) {
            Stop-Process -Id $worker.ProcessId -ErrorAction Stop
        }
    }
}
if ($found) { Write-Host 'Local gateway stopped.' } else { Write-Host 'No gateway for this checkout.' }
