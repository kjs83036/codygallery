"""개발 PC에 운영용 상시 작업을 도입하지 못하도록 저장소 계약을 검사한다."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
EPHEMERAL_SCHEDULER_TESTS = {
    "spikes/sp-09/verify_windows_scheduler.ps1",
    "spikes/sp-09/verify_pg_scheduler.ps1",
}
LEGACY_INSTALLERS = (
    "spikes/sp-10/register_host_monitor.ps1",
    "spikes/sp-10/register_host_discord_dispatch.ps1",
)
SCHEDULER_CREATION = re.compile(
    r"\bRegister-ScheduledTask\b|\bschtasks(?:\.exe)?\b[^\r\n]*(?:/create|/sc\s+)",
    re.IGNORECASE,
)


def test_only_disposable_scheduler_rehearsals_may_register_windows_tasks():
    offenders = []
    for path in ROOT.rglob("*.ps1"):
        relative = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="utf-8-sig")
        if SCHEDULER_CREATION.search(source) and relative not in EPHEMERAL_SCHEDULER_TESTS:
            offenders.append(relative)
    assert offenders == [], f"개발 PC 상시 예약 등록 경로 금지: {offenders}"


def test_scheduler_creation_detector_rejects_reintroduced_installation():
    assert SCHEDULER_CREATION.search("Register-ScheduledTask -TaskName Example")
    assert SCHEDULER_CREATION.search("schtasks.exe /create /tn Example")
    assert not SCHEDULER_CREATION.search("Unregister-ScheduledTask -TaskName Example")


def test_disposable_rehearsals_are_one_shot_and_always_cleanup():
    for relative in EPHEMERAL_SCHEDULER_TESTS:
        source = (ROOT / relative).read_text(encoding="utf-8-sig")
        assert "New-ScheduledTaskTrigger -Once" in source
        assert "RepetitionInterval" not in source
        assert "finally {" in source
        assert "Unregister-ScheduledTask" in source


def test_legacy_host_installers_are_remove_only():
    for relative in LEGACY_INSTALLERS:
        source = (ROOT / relative).read_text(encoding="utf-8-sig")
        assert "Unregister-ScheduledTask" in source
        assert not SCHEDULER_CREATION.search(source)
        assert "운영 예약 등록 금지" in source


def test_development_pc_is_excluded_by_current_decision_and_agent_rules():
    decisions = (ROOT / "docs/DECISIONS.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    plan = (ROOT / "docs/P0_EXECUTION_PLAN.md").read_text(encoding="utf-8")
    assert "D-011 개발 PC 운영 의존성 금지 (ACCEPTED)" in decisions
    assert "개발 PC는 운영 호스트가 아니다" in agents
    assert "개발 PC는 운영 감시·알림·백업의 실행 주체가 아니다" in plan
