<#
SP-10 과거 Windows 예약 GitHub 호출 작업 정리 전용.
개발 PC는 운영 호스트가 아니므로 신규 등록을 허용하지 않는다.
#>
param(
    [switch]$Install,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$taskName = 'Codygallery-SP10-GitHub-Discord-Dispatch'

if ($Remove -and -not $Install) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
    return
}

throw '운영 예약 등록 금지: 개발 PC는 운영 호스트가 아닙니다. 이 스크립트는 -Remove만 허용합니다.'
