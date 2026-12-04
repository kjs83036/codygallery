"""별도 합성 Cron Worker의 무료 사용·운영 격리 계약을 배포 전 고정한다."""

from __future__ import annotations

import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "cron-worker" / "wrangler.jsonc"
EXPECTED_NAME = "cg-sp10-synthetic-cron-probe"
EXPECTED_CRON = "17,47 * * * *"


def check_config(source: dict) -> None:
    if not isinstance(source, dict) or source.get("name") != EXPECTED_NAME:
        raise ValueError("unexpected_worker_name")
    if source.get("main") != "src/worker.mjs":
        raise ValueError("unexpected_worker_entry")
    if source.get("workers_dev") is not False or source.get("preview_urls") is not False:
        raise ValueError("worker_public_access_forbidden")
    if set(source.get("triggers", {})) != {"crons"} or source["triggers"]["crons"] != [EXPECTED_CRON]:
        raise ValueError("unexpected_cron_triggers")
    for forbidden in ("routes", "route", "assets", "r2_buckets", "kv_namespaces", "d1_databases",
                      "services", "vars", "unsafe", "queues", "tail_consumers", "hyperdrive"):
        if forbidden in source:
            raise ValueError(f"unexpected_binding_{forbidden}")
    bindings = source.get("durable_objects", {}).get("bindings")
    if bindings != [{"name": "ALERT_STATE", "class_name": "AlarmState"}]:
        raise ValueError("unexpected_durable_object_binding")
    exports = source.get("exports")
    if exports != {"AlarmState": {"type": "durable-object", "storage": "sqlite"}}:
        raise ValueError("nonfree_durable_object_backend")
    if "DISCORD_WEBHOOK_URL" in json.dumps(source):
        raise ValueError("webhook_material_in_config")
    if "SP10_MONITOR_ADMIN_SECRET" in json.dumps(source):
        raise ValueError("admin_secret_material_in_config")


def main() -> int:
    try:
        check_config(json.loads(CONFIG.read_text(encoding="utf-8")))
    except (ValueError, OSError, TypeError) as exc:
        print(f"BLOCKED_FREE_CRON_CONFIG:{type(exc).__name__}", file=sys.stderr)
        return 2
    print("PASS_FREE_CRON_CONFIG")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
