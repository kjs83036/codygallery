param(
    [Parameter(Mandatory = $true)]
    [string]$EvidencePath
)

# 소유한 일회용 테스트 작업만 등록·수동 실행하고 즉시 해제한다.
# 운영 서비스의 지속적 일일 예약 작업이나 알림 전송을 설정하지 않는다.
$ErrorActionPreference = 'Stop'
$token = [guid]::NewGuid().ToString('N').Substring(0, 12)
$taskName = "Codygallery-SP09-Synthetic-$token"
$tempRoot = Join-Path ([IO.Path]::GetTempPath()) "cg-sp09-scheduler-$token"
$store = Join-Path $tempRoot 'store'
$taskResult = Join-Path $tempRoot 'daily.json'
$pyScript = Join-Path $PSScriptRoot 'daily_automation.py'
$python = (Get-Command python -ErrorAction Stop).Source
$registered = $false
$taskRemoved = $false
$scratchRemoved = $false
$report = [ordered]@{
    scope = 'one-shot Windows Task Scheduler; synthetic, local storage'
    status = 'IN_PROGRESS'
    registered = $false
    triggered = $false
    last_task_result = $null
    backup_pass = $false
    expected_missing_day_alert = $false
    scheduler_auto_daily_deployed = $false
    external_alert_delivered = $false
    task_removed = $false
    scratch_removed = $false
}

try {
    $init = & $python $pyScript init --store $store
    if ($LASTEXITCODE -ne 0) { throw 'synthetic_store_init_failed' }
    $argument = '"{0}" backup --store "{1}" --report "{2}"' -f $pyScript, $store, $taskResult
    $action = New-ScheduledTaskAction -Execute $python -Argument $argument
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Description 'Codygallery SP09 synthetic one-shot check' | Out-Null
    $registered = $true
    $report.registered = $true
    Start-ScheduledTask -TaskName $taskName
    $report.triggered = $true

    for ($count = 0; $count -lt 60; $count++) {
        if (Test-Path -LiteralPath $taskResult) { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not (Test-Path -LiteralPath $taskResult)) { throw 'scheduler_result_not_created' }
    $payload = Get-Content -LiteralPath $taskResult -Raw -Encoding UTF8 | ConvertFrom-Json
    $info = Get-ScheduledTaskInfo -TaskName $taskName
    $report.last_task_result = $info.LastTaskResult
    $report.backup_pass = $payload.status -eq 'PASS'
    $report.expected_missing_day_alert = $payload.alerts -contains 'DAILY_BACKUP_MISSING'
    if (-not ($report.backup_pass -and $report.expected_missing_day_alert -and $info.LastTaskResult -eq 0)) {
        throw 'scheduler_contract_failed'
    }
    $report.status = 'PASS'
}
catch {
    $report.status = 'FAIL'
    $firstLine = ($_.Exception.Message -split "`r?`n")[0]
    $report.failure_code = $_.Exception.GetType().Name + ':' + $firstLine.Substring(0, [Math]::Min(80, $firstLine.Length))
}
finally {
    if ($registered) {
        try {
            Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
            $taskRemoved = -not (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue)
        } catch { $taskRemoved = $false }
    } else {
        $taskRemoved = $true
    }
    if (Test-Path -LiteralPath $tempRoot) {
        # GUID로 생성해 소유권이 알려진 임시 하위 경로만 정리한다.
        try { Remove-Item -LiteralPath $tempRoot -Force -Recurse } catch { $scratchRemoved = $false }
    }
    $scratchRemoved = -not (Test-Path -LiteralPath $tempRoot)
    $report.task_removed = [bool]$taskRemoved
    $report.scratch_removed = [bool]$scratchRemoved
    if (-not ($taskRemoved -and $scratchRemoved)) { $report.status = 'FAIL_CLEANUP' }
    $output = [IO.Path]::GetFullPath($EvidencePath)
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($output)) | Out-Null
    $report | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $output -Encoding UTF8
    $report | ConvertTo-Json -Compress -Depth 4
}
if ($report.status -ne 'PASS') { exit 2 }
