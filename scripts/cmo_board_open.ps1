# PC only: at logon, download the latest TRL CMO board built by Oracle and open it in the default browser (2026-12-14).
# Why PC only: it opens a browser window on this PC's screen, which Oracle cannot do.
# Keep this file ASCII-only: Windows PowerShell 5.1 reads BOM-less UTF-8 as CP949 and breaks Korean text.
# Register once: powershell -ExecutionPolicy Bypass -File scripts\cmo_board_open.ps1 -Register
param([switch]$Register)
$ErrorActionPreference = 'Stop'
if ($Register) {
  $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
  $trg = New-ScheduledTaskTrigger -AtLogOn
  $trg.Delay = 'PT1M'
  Register-ScheduledTask -TaskName 'TRL-CMO-Board' -Action $act -Trigger $trg -Force | Out-Null
  Write-Host 'OK: TRL-CMO-Board registered (opens 1 minute after logon)'
}
$out = Join-Path $env:LOCALAPPDATA 'trendlab\cmo-board.html'
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$b64 = gh api 'repos/ingforme82-commits/market-site/contents/cmo-board.html?ref=ops-stats' --jq '.content'
if (-not $b64) { Write-Host 'cmo-board.html not found yet - run scripts/cmo_board_install.sh on Oracle first'; exit 1 }
[IO.File]::WriteAllBytes($out, [Convert]::FromBase64String(($b64 -join '')))
Start-Process $out
