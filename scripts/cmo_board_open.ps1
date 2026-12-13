# PC only: at logon, download the latest TRL blog market post (and CMO board) built by Oracle and open it in the default browser (2026-12-14).
# Why PC only: it opens a browser window on this PC's screen, which Oracle cannot do.
# Keep this file ASCII-only: Windows PowerShell 5.1 reads BOM-less UTF-8 as CP949 and breaks Korean text.
# Register once: powershell -ExecutionPolicy Bypass -File scripts\cmo_board_open.ps1 -Register
param([switch]$Register, [switch]$Board, [string]$Slot = '', [string]$Day = '')
$ErrorActionPreference = 'Stop'
if ($Register) {
  # Logon trigger for the current user only, so no administrator rights are needed.
  $me = "$env:USERDOMAIN\$env:USERNAME"
  $arg = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
  try {
    $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
    $trg = New-ScheduledTaskTrigger -AtLogOn -User $me
    $trg.Delay = 'PT1M'
    $pr = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName 'TRL-CMO-Board' -Action $act -Trigger $trg -Principal $pr -Force -ErrorAction Stop | Out-Null
    Write-Host 'OK: TRL-CMO-Board scheduled task registered (opens 1 minute after logon)'
  } catch {
    # Fallback without Task Scheduler: a launcher in the user's Startup folder.
    $startup = [Environment]::GetFolderPath('Startup')
    $cmd = Join-Path $startup 'TRL-CMO-Board.cmd'
    Set-Content -Path $cmd -Encoding ascii -Value "@echo off`r`ntimeout /t 60 /nobreak >nul`r`npowershell.exe $arg"
    Write-Host "OK: Task Scheduler denied, added Startup launcher instead: $cmd"
  }
}
# Default: the blog-ready market post (copy all -> paste into Naver). -Board opens the CMO data board instead.
# -Slot 1200 (morning) / 1540 (close): the copy Oracle saved at that time today; -Day 20261214 for another day.
if ($Slot) { if (-not $Day) { $Day = Get-Date -Format 'yyyyMMdd' }; $name = "cmo-posts/$Day-$Slot.html" }
elseif ($Board) { $name = 'cmo-board.html' } else { $name = 'cmo-post.html' }
$out = Join-Path $env:LOCALAPPDATA ('trendlab\' + ($name -replace '/', '_'))
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$b64 = gh api ('repos/ingforme82-commits/market-site/contents/' + $name + '?ref=ops-stats') --jq '.content'
if ($LASTEXITCODE -ne 0 -or -not $b64) { Write-Host ($name + ' not found yet - run tools/cmo_board.py --push on Oracle first'); exit 1 }
[IO.File]::WriteAllBytes($out, [Convert]::FromBase64String(($b64 -join '')))
Start-Process $out
