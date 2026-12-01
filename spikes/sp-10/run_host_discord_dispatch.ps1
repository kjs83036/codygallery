<#
Windows 예약 작업에서 기존 GitHub Secret을 사용하는 SP-10 감시 워크플로를 호출한다.
로컬 컴퓨터에 Discord 웹훅을 복사하지 않는다. 결과에는 GH 종료 상태와 공개 실행 URL만 저장한다.
#>
param(
    [Parameter(Mandatory = $true)][string]$GhPath,
    [Parameter(Mandatory = $true)][string]$StateDir,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$repo = 'kjs83036/codygallery'
$workflow = 'sp10-discord-monitor-auto.yml'
$runId = [guid]::NewGuid().ToString('N')

if (-not (Test-Path -LiteralPath $GhPath -PathType Leaf) -or
    [IO.Path]::GetFileName($GhPath) -ne 'gh.exe') {
    throw 'sp10_dispatch_gh_executable_invalid'
}

New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
$record = [ordered]@{
    run_id = $runId
    at_utc = (Get-Date).ToUniversalTime().ToString('o')
    workflow = $workflow
    repository = $repo
    source = 'Windows scheduled task'
    event = 'workflow_dispatch'
    status = 'NOT_RUN'
    github_exit_code = $null
    github_run_url = $null
    actual_discord_delivery = 'NOT_RUN'
    actual_schedule_event = 'NOT_RUN'
}

if ($DryRun) {
    $record.status = 'DRY_RUN'
} else {
    $process = $null
    try {
        $start = New-Object System.Diagnostics.ProcessStartInfo
        $start.FileName = $GhPath
        $start.Arguments = 'workflow run sp10-discord-monitor-auto.yml --repo kjs83036/codygallery --ref main'
        $start.WorkingDirectory = $PSScriptRoot
        $start.UseShellExecute = $false
        $start.CreateNoWindow = $true
        $start.RedirectStandardOutput = $true
        $start.RedirectStandardError = $true
        $process = New-Object System.Diagnostics.Process
        $process.StartInfo = $start
        if (-not $process.Start()) { throw 'sp10_dispatch_process_start_failed' }
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(45000)) {
            $process.Kill()
            $record.status = 'DISPATCH_TIMEOUT'
        } else {
            $record.github_exit_code = $process.ExitCode
            if ($process.ExitCode -eq 0) {
                $record.status = 'DISPATCH_ACCEPTED'
                $output = $stdout.GetAwaiter().GetResult().Trim()
                if ($output -match '^https://github\.com/kjs83036/codygallery/actions/runs/[0-9]+$') {
                    $record.github_run_url = $output
                }
            } else {
                $record.status = 'DISPATCH_FAILED'
            }
        }
        # stderr와 외부 예외 문자열은 기록·출력하지 않는다.
    } catch {
        $record.status = 'DISPATCH_FAILED'
    } finally {
        if ($null -ne $process) { $process.Dispose() }
    }
}

$path = Join-Path $StateDir ($runId + '.json')
$record | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $path -Encoding UTF8
$record | ConvertTo-Json -Depth 3 -Compress
if ($record.status -in @('DISPATCH_FAILED', 'DISPATCH_TIMEOUT')) { exit 2 }
