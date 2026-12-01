<#
SP-10 합성 Pages의 Windows 반복 읽기 점검 작업을 현재 사용자로 등록한다.
영속 SQLite·실행 JSON은 저장소 밖 LOCALAPPDATA에 보존한다.
#>
param(
    [switch]$Install,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$taskName = 'Codygallery-SP10-ReadOnly-Monitor'

if ($Remove -and -not $Install) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    return
}
if (-not $Install -or $Remove) {
    throw 'Install 또는 Remove 중 한 가지만 지정해야 합니다.'
}
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    throw '같은 이름의 작업이 이미 있습니다. 임의로 덮어쓰지 않습니다.'
}

$pythonPath = (Get-Command python.exe -ErrorAction Stop).Source
$scriptPath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'run_host_monitor.py')).Path
$stateDir = Join-Path $env:LOCALAPPDATA 'Codygallery\SP10\monitor'
$action = New-ScheduledTaskAction -Execute $pythonPath -WorkingDirectory $PSScriptRoot -Argument ('"{0}" --state-dir "{1}"' -f $scriptPath, $stateDir)
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Description 'SP-10 공개 합성 Pages의 HTTPS 무결성 및 SQLite 영속 관찰' -Action $action -Trigger $trigger -Settings $settings | Out-Null
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State
