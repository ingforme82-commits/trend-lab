# NH is Oracle-only. Disable legacy Windows task; do not register or start it.
$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName 'TRL_NH_Quotes' -ErrorAction SilentlyContinue
if ($task) {
    Stop-ScheduledTask -InputObject $task -ErrorAction SilentlyContinue
    Disable-ScheduledTask -InputObject $task | Out-Null
}
Write-Output 'NH Oracle only: Windows quote task disabled'
