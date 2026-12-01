"""신규 격리 Workers/DO 안전 게이트의 원격 전환 검증.

제어 토큰은 메모리에만 보유하고 기존 Pages·운영 자원은 변경하지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


BASE = "https://cg-sp04-do-gate-1201.sktlrkan.workers.dev"
PATHS = ("/gallery/", "/catalog.json", "/images/card.svg", "/sitemap.xml")
OLD = b"SP04-GATE-SYNTHETIC-DELETE-CANDIDATE"
SAFE = b"SP04-GATE-SAFE-V2"


def expected_body(mode: str, path: str) -> bytes:
    """실제 Worker 코드에서 생성하는 정확한 합성 본문을 해시 비교한다."""
    if mode == "blocked":
        return b"maintenance"
    if mode not in ("v1", "v2") or path not in PATHS:
        raise ValueError("invalid_expected_fixture")
    marker = OLD.decode("ascii") if mode == "v1" else SAFE.decode("ascii")
    if path == "/gallery/":
        body = f'<!doctype html><html lang="ko"><head><meta charset="utf-8"></head><body>{marker}</body></html>'
    elif path == "/catalog.json":
        items = [{"id": "synthetic", "label": marker}] if mode == "v1" else []
        body = json.dumps({"version": mode, "items": items}, ensure_ascii=False,
                          separators=(",", ":"))
    elif path == "/images/card.svg":
        body = f'<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><title>{marker}</title></svg>'
    else:
        body = f'<?xml version="1.0"?><urlset><generation>{marker}</generation></urlset>'
    return body.encode("utf-8")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call(path: str, secret: str = "", change: dict | None = None,
         *, nonce: int | None = None) -> dict:
    if path not in (*PATHS, "/__control") or (change is not None and path != "/__control"):
        raise ValueError("probe_scope_invalid")
    if (nonce is not None and (path == "/__control" or type(nonce) is not int
                               or not 0 <= nonce <= 20)):
        raise ValueError("probe_nonce_invalid")
    headers = {"User-Agent": "codygallery-sp04-synthetic/1"}
    payload = None
    if change is not None:
        headers.update({"Authorization": f"Bearer {secret}",
                        "Content-Type": "application/json"})
        payload = json.dumps(change).encode("utf-8")
    url = BASE + path + (f"?sp04-probe={nonce}" if nonce is not None else "")
    request = Request(url, headers=headers, data=payload,
                      method="POST" if change is not None else "GET")
    start = time.monotonic()
    try:
        with build_opener(NoRedirect()).open(request, timeout=12) as response:
            status, body, meta = response.status, response.read(4097), response.headers
    except HTTPError as error:
        status, body, meta = error.code, error.read(4097), error.headers
    except (URLError, OSError, TimeoutError):
        return {"utc": datetime.now(timezone.utc).isoformat(), "path": path,
                "status": "ERROR", "error": "network_unavailable"}
    return {
        "utc": datetime.now(timezone.utc).isoformat(), "path": path,
        "status": status, "body_sha256": sha256(body).hexdigest(),
        "old_marker": OLD in body, "safe_marker": SAFE in body,
        "body_bytes": len(body), "generation": meta.get("X-Synthetic-Safety-Generation", ""),
        "cache_control": meta.get("Cache-Control", ""),
        "colo": meta.get("CF-Ray", "").rsplit("-", 1)[-1],
        "elapsed_ms": round((time.monotonic() - start) * 1000, 2), "error": "",
    }


def update(secret: str, expected: int, mode: str) -> dict:
    return call("/__control", secret, {"expected_generation": expected,
                                      "next_generation": expected + 1, "mode": mode})


def update_after_secret_rotation(secret: str, expected: int, mode: str) -> dict:
    """Wrangler secret 버전 전파 중의 임시 403만 짧게 재시도한다."""
    for attempt in range(20):
        result = update(secret, expected, mode)
        if result["status"] != 403:
            result["auth_propagation_attempts"] = attempt + 1
            return result
        time.sleep(0.75)
    result["auth_propagation_attempts"] = 20
    return result


def check_phase(name: str, status: int, samples: list[dict]) -> dict:
    passed = 0
    for n in range(5):
        for path in PATHS:
            item = call(path, nonce=n if n % 2 else None)
            item.update({"phase": name, "attempt": n + 1})
            expected = expected_body("blocked" if status == 503 else name, path)
            correct = (item["status"] == status
                       and item.get("cache_control", "").startswith("no-store")
                       and item.get("body_sha256") == sha256(expected).hexdigest()
                       and item.get("body_bytes") == len(expected)
                       and item.get("old_marker", False) == (name == "v1")
                       and item.get("safe_marker", False) == (name == "v2" and path != "/catalog.json"))
            item["passed"] = correct
            samples.append(item)
            passed += int(correct)
    return {"case": name, "passed": passed, "total": 20, "pass": passed == 20}


def register_secret(config: Path, secret: str) -> None:
    result = subprocess.run(
        ["npx.cmd", "--no-install", "wrangler", "secret", "put", "CONTROL_TOKEN",
         "--config", str(config)], input=secret + "\n", capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=90,
    )
    if result.returncode:
        raise RuntimeError("wrangler_secret_registration_failed")


def run(config: Path, output: Path, *, resume_v2: bool = False) -> dict:
    if (output.exists() or config.name != "wrangler.jsonc"
            or config.parent.name != "gate-worker"):
        raise ValueError("fresh_evidence_and_fixed_worker_required")
    secret = secrets.token_hex(32)
    samples: list[dict] = []
    checks: list[dict] = []
    commands: list[dict] = []
    generation = 3 if resume_v2 else 0
    t0 = None
    t_verified = None
    failure = ""
    try:
        initial = check_phase("v2" if resume_v2 else "initial_blocked",
                              200 if resume_v2 else 503, samples)
        checks.append(initial)
        if not initial["pass"]:
            raise RuntimeError("initial_known_state_not_verified")
        register_secret(config, secret)
        commands.append({"name": "secret_put", "status": "PASS", "secret_saved": False})

        changes = (("blocked", 503), ("v2", 200)) if resume_v2 else (
            ("v1", 200), ("blocked", 503), ("v2", 200))
        for mode, status in changes:
            if mode == "blocked":
                t0 = datetime.now(timezone.utc)
            result = (update_after_secret_rotation(secret, generation, mode)
                      if mode == changes[0][0] else update(secret, generation, mode))
            commands.append({"name": "transition", "mode": mode,
                             "expected_generation": generation,
                             "http_status": result["status"], "utc": result["utc"],
                             "auth_propagation_attempts": result.get("auth_propagation_attempts", 1)})
            if result["status"] != 200:
                raise RuntimeError(f"transition_{mode}_failed")
            generation += 1
            phase = check_phase(mode, status, samples)
            checks.append(phase)
            if not phase["pass"]:
                raise RuntimeError(f"phase_{mode}_failed")
            if mode == "blocked":
                t_verified = datetime.fromisoformat(samples[-1]["utc"])

        for name, expected, requested in (
            ("stale_generation_rejected", generation - 1, "v1"),
            ("unsafe_rollback_rejected", generation, "v1"),
        ):
            item = update(secret, expected, requested)
            checks.append({"case": name, "pass": item["status"] == 409,
                           "http_status": item["status"]})
        checks.append(check_phase("v2", 200, samples))
        if not all(item["pass"] for item in checks):
            raise RuntimeError("replay_or_final_verification_failed")
    except Exception as exc:
        failure = type(exc).__name__ + ":" + str(exc)
    finally:
        # 예외가 V1 노출 중 발생한 경우 이번 합성 공개를 다시 차단한다.
        if generation == 1:
            rescue = update_after_secret_rotation(secret, generation, "blocked")
            commands.append({"name": "emergency_block", "http_status": rescue["status"]})
        secret = ""  # 자격증명 값/해시는 원시 증거에 보관하지 않는다.

    result = {
        "experiment": "sp04-do-gate-live-002" if resume_v2 else "sp04-do-gate-live-001",
        "project": "cg-sp04-do-gate-1201",
        "scope": "one_new_free_synthetic_worker_sqlite_durable_object",
        "resume_from_known_safe_v2": resume_v2,
        "status": "PASS_LOCAL_VANTAGE_ONLY" if not failure else "FAIL",
        "checks": checks,
        "commands": commands,
        "samples": samples,
        "t0_utc": t0.isoformat() if t0 else None,
        "t_verified_utc": t_verified.isoformat() if t_verified else None,
        "t_verified_minus_t0_seconds": round((t_verified - t0).total_seconds(), 3)
        if t0 and t_verified else None,
        "failure": failure,
        "secret_material_recorded": False,
        "existing_pages_deployments_modified": False,
        "multi_pop_sla": "NOT_RUN",
        "real_product_data_and_discord": "NOT_RUN",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path,
                        default=Path(__file__).with_name("wrangler.jsonc"))
    parser.add_argument("--resume-v2", action="store_true")
    args = parser.parse_args()
    result = run(args.config, args.output, resume_v2=args.resume_v2)
    print(json.dumps({"status": result["status"],
                      "checks": len(result["checks"]),
                      "passed": sum(x["pass"] for x in result["checks"]),
                      "t_verified_minus_t0_seconds": result["t_verified_minus_t0_seconds"]},
                     ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS_LOCAL_VANTAGE_ONLY" else 2)
