"""
Copyright start
MIT License
Copyright (c) 2025 Fortinet Inc
Copyright end

Local regression tests (NOT to be committed) for the PATCH body format bug
affecting the update_*_status operations.

Verifies that every update_*_status operation sends a real JSON body
(json= kwarg) consistent with the hard-coded Content-Type: application/json
header, instead of a form-urlencoded body (data= kwarg).

Run: pytest tests/test_update_status_body_format.py
"""

import sys
import types
import json as jsonlib
from unittest import mock

import pytest
import requests as requests_lib

# ---------------------------------------------------------------- imports shim
# The connector imports `connectors.core.connector`, which is only available
# inside the FortiSOAR runtime. Stub it so we can import operations.py.
connectors = types.ModuleType("connectors")
core = types.ModuleType("connectors.core")
connector_mod = types.ModuleType("connectors.core.connector")


class ConnectorError(Exception):
    pass


def get_logger(name):
    import logging
    return logging.getLogger(name)


connector_mod.ConnectorError = ConnectorError
connector_mod.get_logger = get_logger
connector_mod.Connector = object
sys.modules.setdefault("connectors", connectors)
sys.modules.setdefault("connectors.core", core)
sys.modules.setdefault("connectors.core.connector", connector_mod)

sys.path.insert(0, str(__file__.rsplit("/", 2)[0]))
import operations as ops  # noqa: E402


CONFIG = {
    "server_url": "https://api.example.com",
    "org_id": "123",
    "api_key": "KEY",
    "verify_ssl": False,
}

THREAT_ID = "3ea187c02369d8d1de43f034aee07409"

ALL_UPDATE_OPS = [
    ("update_code_repo_status", "repo_id"),
    ("update_domain_threat_status", "domain_threat_id"),
    ("update_open_bucket_exposure_status", "open_bucket_exposure_id"),
    ("update_rogue_app_exposure_status", "rogue_app_exposure_id"),
    ("update_social_media_threat_status", "social_media_threat_id"),
]


class FakeResponse:
    ok = True
    headers = {"Content-Type": "application/json"}
    text = "{}"

    def json(self):
        return {}


@pytest.fixture()
def captured():
    cap = {}

    def fake_request(method, url, **kwargs):
        cap.update(kwargs)
        cap["method"] = method
        cap["url"] = url
        return FakeResponse()

    with mock.patch.object(ops.requests, "request", fake_request):
        yield cap


def _run_op(op_name, id_key):
    fn = getattr(ops, op_name)
    params = {"status": "FALSE_POSITIVE", id_key: THREAT_ID}
    fn(dict(CONFIG), params)
    # after popping the ID and status, no stray params should remain
    return params


def _assert_json_body(cap):
    # (a) json kwarg carries the payload dict
    assert cap.get("json") == {"status": "FALSE_POSITIVE"}, \
        "expected json={'status': 'FALSE_POSITIVE'}, got json=%r data=%r" % (cap.get("json"), cap.get("data"))
    # (b) no form-encoded body
    assert not cap.get("data"), \
        "expected data to be empty/None, got %r (form-urlencoded PATCH body)" % (cap.get("data"),)
    # (c) body parses as JSON
    body = cap["json"]
    jsonlib.loads(body if isinstance(body, (str, bytes)) else jsonlib.dumps(body))
    # (d) Content-Type header is application/json
    assert "application/json" in cap["headers"]["Content-Type"]
    # (e) wire-level check: prepared request body is valid JSON
    req = requests_lib.Request(
        cap["method"], cap["url"], headers=cap.get("headers"),
        json=cap.get("json"), params=cap.get("params"), data=cap.get("data"),
    )
    prep = req.prepare()
    assert prep.body is not None
    jsonlib.loads(prep.body if isinstance(prep.body, bytes) else prep.body.encode())
    return prep


@pytest.mark.parametrize("op_name,id_key", ALL_UPDATE_OPS)
def test_update_status_sends_json_body(op_name, id_key, captured):
    """Every update_*_status op must send a JSON body, not form-urlencoded."""
    _run_op(op_name, id_key)
    _assert_json_body(captured)
    # PATCH method and /bp/<org_id>/<resource>/<id> URL shape
    assert captured["method"] == "PATCH"
    assert captured["url"] == "https://api.example.com/bp/123" + \
        _endpoint_for(op_name, id_key)


def _endpoint_for(op_name, id_key):
    resource = {
        "update_code_repo_status": "code_repos",
        "update_domain_threat_status": "domain_threats",
        "update_open_bucket_exposure_status": "open_bucket_exposures",
        "update_rogue_app_exposure_status": "rogue_apps",
        "update_social_media_threat_status": "social_media_threats",
    }[op_name]
    return f"/{resource}/{THREAT_ID}"


@pytest.mark.parametrize("op_name,id_key", ALL_UPDATE_OPS)
def test_update_status_body_byte_equivalent(op_name, id_key, captured):
    """All five update ops must produce byte-equivalent body shapes."""
    _run_op(op_name, id_key)
    req = requests_lib.Request(
        "PATCH", captured["url"], headers=captured.get("headers"),
        json=captured.get("json"), params=captured.get("params"), data=captured.get("data"),
    )
    body = req.prepare().body
    assert body == b'{"status": "FALSE_POSITIVE"}', \
        "body %r is not the canonical JSON body" % (body,)


@pytest.mark.parametrize("op_name,id_key", ALL_UPDATE_OPS)
def test_update_status_no_stray_query_params(op_name, id_key, captured):
    """After popping the ID, remaining params must not leak into the query string."""
    _run_op(op_name, id_key)
    req = requests_lib.Request(
        "PATCH", captured["url"], headers=captured.get("headers"),
        json=captured.get("json"), params=captured.get("params"), data=captured.get("data"),
    )
    prep = req.prepare()
    assert prep.url == captured["url"], \
        "unexpected query string appended: %s" % prep.url


@pytest.mark.parametrize("status_value,expected", [
    ("FALSE_POSITIVE", b'{"status": "FALSE_POSITIVE"}'),
    ("RESOLVED", b'{"status": "RESOLVED"}'),
    ("ACTIVE", b'{"status": "ACTIVE"}'),
])
def test_update_status_passes_value_verbatim(status_value, expected):
    """Status select values must pass through verbatim (no case/space munging)."""
    cap = {}

    def fake_request(method, url, **kwargs):
        cap.update(kwargs)
        cap["method"] = method
        cap["url"] = url
        return FakeResponse()

    with mock.patch.object(ops.requests, "request", fake_request):
        params = {"status": status_value, "domain_threat_id": THREAT_ID}
        ops.update_domain_threat_status(dict(CONFIG), params)

    assert cap.get("json") == {"status": status_value}
    req = requests_lib.Request(
        "PATCH", cap["url"], headers=cap.get("headers"), json=cap.get("json"),
        params=cap.get("params"), data=cap.get("data"),
    )
    assert req.prepare().body == expected
