"""사용자의 현재 유효 결정을 과거 기술적 FAIL과 혼동하는 문서 회귀를 차단한다.

실험 결과는 보존하면서 운영상 수용한 위험을 필수 우선순위로 되살리지 않는지
SP-10 필수 GitHub CI에서 검사한다. 사용자 결정을 대신 내리지는 않는다.
"""

from copy import deepcopy
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "decisions": "docs/DECISIONS.md",
    "handoff": "docs/NEXT_SESSION.md",
    "readme": "spikes/sp-10/README.md",
    "result": "spikes/sp-10/RESULT.md",
    "access": "spikes/sp-10/CI_PAGES_ACCESS.md",
    "validation": "docs/TECHNICAL_VALIDATION.md",
    "plan": "docs/P0_EXECUTION_PLAN.md",
}

EXPECTED = {
    "정상 배포": "REQUIRED_CI_AND_APPROVAL",
    "관리자 직접 Pages Write": "ACCEPTED_RISK",
    "관리자 직접 쓰기 기술적 차단": "NOT_REQUIRED",
    "공급자 직접 배포 우회 실험": "FAIL",
    "다음 검증": "10-C, 10-D",
}


def load_documents() -> dict[str, str]:
    return {name: (ROOT / path).read_text(encoding="utf-8")
            for name, path in FILES.items()}


def decision_errors(documents: dict[str, str]) -> list[str]:
    """문서의 현재 선언과 작업 우선순위만 검사하고 과거 이력은 수정하지 않는다."""
    errors = []
    decisions = documents["decisions"]
    match = re.search(
        r"<!-- ACTIVE_POLICY:D-009 BEGIN -->\s*(.*?)\s*<!-- ACTIVE_POLICY:D-009 END -->",
        decisions, re.DOTALL,
    )
    if match is None or decisions.count("<!-- ACTIVE_POLICY:D-009 BEGIN -->") != 1:
        errors.append("D-009 현재 유효 정책 블록 누락/중복")
    else:
        active = match.group(1)
        fields = re.findall(r"^- \*\*(.+?):\*\* `([^`]+)`", active, re.MULTILINE)
        if len(fields) != len({name for name, _ in fields}):
            errors.append("D-009 현재 정책 필드 중복")
        policy = dict(fields)
        for field, expected in EXPECTED.items():
            if policy.get(field) != expected:
                errors.append(f"D-009 {field} 변경: 기대={expected}")
        if "SUPERSEDED" not in active or "재검토 트리거" not in active:
            errors.append("D-009 대체 범위/재검토 조건 누락")

    if ("provider-bypass-001" not in decisions
            or "provider-bypass-001" not in documents["result"]
            or "FAIL" not in documents["result"]):
        errors.append("공급자 우회 FAIL 원시 증거 연결 훼손")

    # 상세 이력은 보존하되, 현재 상태를 요약하는 문서들은 정책을 분명히 표기해야 한다.
    for name in ("readme", "result", "access", "validation", "plan", "handoff"):
        source = documents[name]
        if "ACCEPTED_RISK" not in source or "NOT_REQUIRED" not in source:
            errors.append(f"{name} 현재 위험 수용/필수 제외 상태 누락")

    readme_current = documents["readme"].split("## 운영 전 미충족", 1)[-1]
    if ("CI 전용 배포 자격증명/권한 경계가 필요하다" in readme_current
            or "직접 쓰기 권한이 GitHub CI/안전 게이트를 우회하지 못하게" in readme_current):
        errors.append("SP-10 README에 대체된 관리자 권한 차단 필수 문구 부활")

    handoff = documents["handoff"]
    if "## 다음 3개 행동" not in handoff or "## 차단·금지 경계" not in handoff:
        errors.append("다음 작업/차단 경계 섹션 누락")
    else:
        next_actions = handoff.split("## 다음 3개 행동", 1)[1].split(
            "## 차단·금지 경계", 1,
        )[0]
        first = next((line for line in next_actions.splitlines()
                      if line.lstrip().startswith("1.")), "")
        if not ("10-C" in first and "10-D" in first
                and first.index("10-C") < first.index("10-D")):
            errors.append("다음 우선순위가 10-C 안전 롤백 → 10-D 감지·알림과 불일치")
        old_mandatory = (
            "직접 Pages Write 우회 FAIL** 해소를 먼저",
            "관리자 직접 배포 차단을 최우선",
            "Pages Write 우회 해결을 최우선",
            "CI 전용 Pages Write 권한 경계가 필요하다",
        )
        if any(phrase in next_actions for phrase in old_mandatory):
            errors.append("위험 수용한 관리자 우회를 필수/최우선 작업으로 재지정")

    workflow = (ROOT / ".github/workflows/sp10-synthetic-ci.yml").read_text(
        encoding="utf-8",
    )
    if ("spikes/sp-10/tests -q" not in workflow
            or "python -m pytest spikes/sp-10/tests/test_decision_consistency.py -q"
            not in workflow):
        errors.append("SP-10 필수 CI에서 결정 정합성 회귀가 제외됨")
    return errors


def test_current_decision_and_priority_documents_match():
    assert decision_errors(load_documents()) == []


@pytest.mark.parametrize("scenario, expected", [
    ("remove_current", "현재 유효 정책 블록"),
    ("force_admin_block", "기술적 차단 변경"),
    ("erase_fail", "우회 실험 변경"),
    ("erase_risk", "현재 위험 수용/필수 제외 상태"),
    ("restore_old_readme", "대체된 관리자 권한 차단"),
    ("restore_old_priority", "다음 우선순위가"),
    ("remove_override", "대체 범위/재검토"),
])
def test_regressions_are_detected(scenario, expected):
    documents = deepcopy(load_documents())
    if scenario == "remove_current":
        documents["decisions"] = re.sub(
            r"<!-- ACTIVE_POLICY:D-009 BEGIN -->.*?<!-- ACTIVE_POLICY:D-009 END -->",
            "", documents["decisions"], count=1, flags=re.DOTALL,
        )
    elif scenario == "force_admin_block":
        documents["decisions"] = documents["decisions"].replace(
            "**관리자 직접 쓰기 기술적 차단:** `NOT_REQUIRED`",
            "**관리자 직접 쓰기 기술적 차단:** `REQUIRED`",
        )
    elif scenario == "erase_fail":
        documents["decisions"] = documents["decisions"].replace(
            "**공급자 직접 배포 우회 실험:** `FAIL`",
            "**공급자 직접 배포 우회 실험:** `PASS`",
        )
    elif scenario == "erase_risk":
        documents["validation"] = documents["validation"].replace(
            "`ACCEPTED_RISK`", "미확정",
        )
    elif scenario == "restore_old_readme":
        documents["readme"] += "\nCI 전용 배포 자격증명/권한 경계가 필요하다\n"
    elif scenario == "restore_old_priority":
        documents["handoff"] = re.sub(
            r"(?m)^1\. \*\*SP-10 다음 우선순위[^\n]+",
            "1. **SP-10 직접 Pages Write 우회 FAIL** 해소를 먼저 검토한다.",
            documents["handoff"], count=1,
        )
    elif scenario == "remove_override":
        documents["decisions"] = documents["decisions"].replace(
            "**대체(SUPERSEDED) 범위:**", "**이전 이력:**",
        )
    errors = decision_errors(documents)
    assert any(expected in error for error in errors), (scenario, errors)
