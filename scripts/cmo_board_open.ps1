# PC 전용: 켜고 로그인하면 오라클이 만든 최신 CMO 보드를 받아 기본 브라우저로 연다 (12/14 운영자).
# 이 일만 PC에서 하는 이유 = 이 PC 화면에 브라우저를 띄우는 일이라 오라클에서는 할 수 없음.
# 등록(한 번): powershell -ExecutionPolicy Bypass -File scripts\cmo_board_open.ps1 -Register
param([switch]$Register)
$ErrorActionPreference = 'Stop'
if ($Register) {
  $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
  $trg = New-ScheduledTaskTrigger -AtLogOn
  $trg.Delay = 'PT1M'
  Register-ScheduledTask -TaskName 'TRL-CMO-Board' -Action $act -Trigger $trg -Force | Out-Null
  Write-Host '등록 완료: 로그인 1분 뒤 CMO 보드를 엽니다'
}
$out = Join-Path $env:LOCALAPPDATA 'trendlab\cmo-board.html'
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$b64 = gh api 'repos/ingforme82-commits/market-site/contents/cmo-board.html?ref=ops-stats' --jq .content
[IO.File]::WriteAllBytes($out, [Convert]::FromBase64String(($b64 -join '')))
Start-Process $out
