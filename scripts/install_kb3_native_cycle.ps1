param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$Repo,
    [Parameter(Mandatory=$true)][string]$Config,
    [Parameter(Mandatory=$true)][switch]$PreviousWriterStopped
)
$ErrorActionPreference = 'Stop'
$Python = (Resolve-Path -LiteralPath $Python).Path
$Repo = (Resolve-Path -LiteralPath $Repo).Path
$Config = (Resolve-Path -LiteralPath $Config).Path
if (!(Test-Path -LiteralPath (Join-Path $Repo 'scripts\kb3_p2_native_owner_cycle.py'))) {
    throw 'Missing verified owner cycle script'
}
$settings = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
if (!$settings.state) { throw 'Missing state directory' }
if (!$PreviousWriterStopped) { throw 'Stop previous writer before registration' }
if (($settings.step17_publish_with_gh -ne $true) -and !$settings.step17_secret_token_file) {
    throw 'Missing Step17 publication setting'
}
if ($settings.require_existing_ledger -ne $true) { throw 'Enable require_existing_ledger in owner config' }
if ((Get-ScheduledTask -TaskName 'KB3-Native-A8-A9' -ErrorAction SilentlyContinue).State -eq 'Running') {
    throw 'An existing task is still running'
}
Push-Location $Repo
try {
    $revision = git rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $revision -ne $settings.code_sha) { throw 'Code pin mismatch' }
    $diagnostic = & $Python -m scripts.kb3_p2_native_owner_cycle --config $Config --diagnose
    if ($LASTEXITCODE -ne 0) { throw 'Verify transferred ledger before registration' }
    $status = $diagnostic | ConvertFrom-Json
    if ($status.worker.active -or $status.frozen -le 0 -or $status.last_attempt.status -ne 'COMPLETE') {
        throw 'Require successful preflight and idle host'
    }
} finally { Pop-Location }
# Keep config, key and state on the owner computer; never copy them to GitHub.
$action = New-ScheduledTaskAction -Execute $Python -Argument ('-m scripts.kb3_p2_native_owner_cycle --config "' + $Config + '" --follow') -WorkingDirectory $Repo
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 1)
$logon = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$options = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'KB3-Native-A8-A9' -Action $action -Trigger @($repeat,$logon) -Settings $options -Principal $principal -Description 'Local native PitchAPI research only; existing Step17 data; no new sports API requests' -Force | Out-Null
Write-Host 'KB3-Native-A8-A9: task registered; starts hourly while owner session is available.'
