import sys
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import httpx
import django
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "scripts")]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.test import Client
from django.db import DatabaseError
from measure_http import measure

def test_probe_and_health():
    c = Client(HTTP_HOST="localhost")
    for path, marker in [("/probe/", b'id="probe"'), ("/healthz/", b'"ok"'), ("/readyz/", b'"ready"')]:
        r = c.get(path)
        assert r.status_code == 200 and marker in r.content
        assert r["Cache-Control"] == "no-store"
        assert datetime.fromisoformat(r["X-Spike-Server-UTC"]).tzinfo is not None
    assert "db;dur=" in c.get("/readyz/")["Server-Timing"]

def test_db_failure_isolated():
    c = Client(HTTP_HOST="localhost")
    with patch("config.views.connection.cursor", side_effect=DatabaseError):
        assert c.get("/readyz/").status_code == 503
        assert c.get("/healthz/").status_code == 200

def test_loading_page_rejected():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="Loading"))) as c:
        assert measure(c,"https://example.invalid","probe")["outcome"] == "invalid_response"

def test_marker_without_spike_header_rejected():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text='<main id="probe">loading</main>'))) as c:
        assert measure(c, "https://example.invalid", 'id="probe"')["outcome"] == "invalid_response"

def test_real_probe_marker_and_header_accepted():
    server_utc = "2026-11-29T15:00:00+00:00"
    headers = {"X-Spike": "codygallery-sp01", "X-Spike-Server-UTC": server_utc}
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text='<main id="probe">Django probe</main>', headers=headers))) as c:
        result = measure(c, "https://example.invalid", 'id="probe"')
        assert result["outcome"] == "ok"
        assert result["server_utc"] == server_utc

def test_timeout_retained():
    def timeout(r):
        raise httpx.ReadTimeout("test")
    with httpx.Client(transport=httpx.MockTransport(timeout)) as c:
        assert measure(c,"https://example.invalid","probe")["outcome"] == "timeout"
