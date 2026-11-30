param(
    [Parameter(Mandatory = $true)]
    [string]$EvidencePath
)

# 실제 합성 PostgreSQL17 덤프와 격리 복원 실행을 Windows 예약 작업으로 검증한다.
# 무작위 이름의 일회용 작업과 임시 결과만 생성한다. 운영 작업을 등록하지 않는다.
$ErrorActionPreference = 'Stop'
$token = [guid]::NewGuid().ToString('N').Substring(0, 12)
$taskName = "Codygallery-SP09-PgSynthetic-$token"
$tempRoot = Join-Path ([IO.Path]::GetTempPath()) "cg-sp09-pgscheduler-$token"
$resultFile = Join-Path $tempRoot 'pg-result.json'
$runner = Join-Path $PSScriptRoot 'run_backup_restore.py'
$python = (Get-Command python -ErrorAction Stop).Source
$registered = $false
$report = [ordered]@{
    scope = 'one-shot Windows Task Scheduler; owned Docker PG17 and synthetic images'
    status = 'IN_PROGRESS'
    task_registered = $false
    task_triggered = $false
    task_last_result = $null
    actual_postgres_dump_restore = $false
    scenario_passed = 0
    scenario_total = 0
    pg_docker_cleanup = $false
    task_removed = $false
    scratch_removed = $false
    persistent_daily_schedule = $false
    external_backup_storage = $false
}
try {
    [IO.Directory]::CreateDirectory($tempRoot) | Out-Null
    $taskArguments = '"{0}" --output "{1}"' -f $runner, $resultFile
    $action = New-ScheduledTaskAction -Execute $python -Argument $taskArguments
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Description 'Codygallery SP09 one-shot disposable PostgreSQL restore' | Out-Null
    $registered = $true
    $report.task_registered = $true
    Start-ScheduledTask -TaskName $taskName
    $report.task_triggered = $true

    $finished = $false
    for ($count = 0; $count -lt 200; $count++) {
        if (Test-Path -LiteralPath $resultFile) {
            $taskState = (Get-ScheduledTask -TaskName $taskName).State
            if ($taskState -ne 'Running') { $finished = $true; break }
        }
        Start-Sleep -Milliseconds 300
    }
    if (-not $finished) { throw 'pg_task_not_completed' }
    $payload = Get-Content -LiteralPath $resultFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $details = Get-ScheduledTaskInfo -TaskName $taskName
    $report.task_last_result = $details.LastTaskResult
    $report.scenario_total = @($payload.checks).Count
    $report.scenario_passed = @($payload.checks | Where-Object { $_.pass }).Count
    $report.pg_docker_cleanup = [bool]$payload.cleanup_confirmed
    $report.actual_postgres_dump_restore = $payload.status -eq 'PASS' -and
        $report.scenario_total -eq 26 -and $report.scenario_passed -eq 26 -and
        $report.pg_docker_cleanup
    if (-not $report.actual_postgres_dump_restore -or $report.task_last_result -ne 0) {
        throw 'pg_scheduler_scenario_failed'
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
            if ((Get-ScheduledTask -TaskName $taskName).State -eq 'Running') {
                # 미완료 실행은 증거로 남기고 정리 성공을 주장하지 않는다.
                $report.status = 'FAIL_RUNNING_TASK'
            } else {
                Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
                $report.task_removed = -not (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue)
            }
        } catch {
            $report.status = 'FAIL_TASK_CLEANUP'
        }
    } else {
        $report.task_removed = $true
    }
    if ($report.task_removed) {
        try {
            if (Test-Path -LiteralPath $tempRoot) {
                Remove-Item -LiteralPath $tempRoot -Recurse -Force
            }
            $report.scratch_removed = -not (Test-Path -LiteralPath $tempRoot)
        } catch { $report.scratch_removed = $false }
    }
    if (-not $report.task_removed -or -not $report.scratch_removed) {
        $report.status = 'FAIL_CLEANUP'
    }
    $destination = [IO.Path]::GetFullPath($EvidencePath)
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination)) | Out-Null
    $report | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $destination -Encoding UTF8
    $report | ConvertTo-Json -Compress -Depth 4
}
if ($report.status -ne 'PASS') { exit 2 }
