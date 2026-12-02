"""SP-10 합성 CI가 운영 배포/쓰기 권한 없이 종속 작업만 생성하는지 검사."""

from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "sp10-synthetic-ci.yml"


def test_workflow_has_read_only_checkout_and_no_deploy_command():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "permissions:\n  contents: read" in source
    assert source.count("persist-credentials: false") == 2
    assert "contents: write" not in source
    assert "id-token: write" not in source
    for danger in ("secrets.", "wrangler deploy", "wrangler pages deploy",
                   "aws deploy", "ssh ", "docker push", "git push"):
        assert danger not in source.lower()


def test_workflow_supports_required_checks_for_merge_queue():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "  merge_group:\n    types: [checks_requested]" in source


def test_candidate_job_requires_successful_tests():
    source = WORKFLOW.read_text(encoding="utf-8")
    tests_job = source.index("  required-tests:")
    candidate_job = source.index("  candidate-only:")
    assert tests_job < candidate_job
    body = source[candidate_job:]
    assert "needs: required-tests" in body
    assert "ci_candidate.py --output sp10-ci-candidate" in body
    assert "actions/upload-artifact@v4" in body


def test_workflow_checks_rollback_and_safety_regression():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "python spikes/sp-01/app/manage.py check --deploy" in source
    assert "spikes/sp-03/tests spikes/sp-04/tests spikes/sp-08/tests spikes/sp-09/tests spikes/sp-10/tests" in source
    assert "-r spikes/sp-08/requirements.txt" in source
    assert "run_rehearsal.py --output" in source
    assert "run_local_app_off_rehearsal.py --output sp10-ci-app-off" in source
    assert "run_django_migration_rehearsal.py --output sp10-ci-django-migration/result.json" in source
    assert "retention-days: 7" in source


def test_ci_checks_free_cron_candidate_without_deploying_it():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "node --test spikes/sp-10/cron-worker/tests/monitor.test.mjs" in source
    assert "wrangler deploy" not in source
