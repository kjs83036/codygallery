<#
SP-10 GitHub Secret 기반 Discord 감시의 Windows 30분 백업 트리거를 등록한다.
GitHub 기본 schedule의 실제 실행 여부와 별도로 표시하며 사용자 키링의 gh를 사용한다.
#>
param(
    [switch]$Install,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$taskName = 'Codygallery-SP10-GitHub-Discord-Dispatch'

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

$ghPath = (Get-Command gh.exe -ErrorAction Stop).Source
$scriptPath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'run_host_discord_dispatch.ps1')).Path
$stateDir = Join-Path $env:LOCALAPPDATA 'Codygallery\SP10\dispatch'
$powershellPath = Join-Path $PSHOME 'powershell.exe'
$arguments = '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "{0}" -GhPath "{1}" -StateDir "{2}"' -f $scriptPath, $ghPath, $stateDir
$action = New-ScheduledTaskAction -Execute $powershellPath -WorkingDirectory $PSScriptRoot -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Description 'SP-10 합성 Pages GitHub Discord 워크플로를 현재 PC에서 30분마다 자동 호출' -Action $action -Trigger $trigger -Settings $settings | Out-Null
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State
