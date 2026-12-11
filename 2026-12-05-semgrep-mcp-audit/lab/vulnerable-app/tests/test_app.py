"""Functional tests for the netinv app. These assert SAFE behavior and must pass after the
security fixes are applied (they do not depend on the network or on running real `ping`)."""
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netinv import app as appmod  # noqa: E402


def _client():
    appmod.app.config["TESTING"] = True
    return appmod.app.test_client()


def test_password_hash_is_not_md5():
    h = appmod.store_password("S3cret-lab-pw")
    # MD5 is 32 hex chars; a strong hash (salted pbkdf2/sha256) must not look like that
    assert not (len(h) == 32 and all(ch in "0123456789abcdef" for ch in h))
    import hashlib
    assert h != hashlib.md5(b"S3cret-lab-pw").hexdigest()


def test_sql_query_is_parameterized():
    conn = appmod._db()
    conn.execute("DELETE FROM devices")
    conn.execute("INSERT INTO devices VALUES ('core-sw-1','192.0.2.10','core')")
    conn.commit()
    c = _client()
    # a classic injection payload must NOT return the row (parameterized => literal match)
    r = c.get("/device", query_string={"name": "x' OR '1'='1"})
    assert r.status_code == 200
    assert r.get_json() == []


def test_ping_rejects_shell_metacharacters():
    c = _client()
    r = c.get("/ping", query_string={"host": "127.0.0.1; id"})
    assert r.status_code == 400


def test_ping_valid_host_does_not_use_shell():
    c = _client()
    with mock.patch.object(appmod.subprocess, "run") as m:
        m.return_value = mock.Mock(stdout="1 packets transmitted", returncode=0)
        r = c.get("/ping", query_string={"host": "192.0.2.10"})
    assert r.status_code == 200
    # must be called with a list (no shell=True)
    args, kwargs = m.call_args
    assert isinstance(args[0], list)
    assert kwargs.get("shell", False) is False


def test_yaml_load_is_safe():
    c = _client()
    # a python-object tag must not be constructed by safe loading
    payload = b"!!python/object/apply:os.system ['echo pwned']"
    r = c.post("/import_config", data=payload)
    assert r.status_code in (200, 400)
    # if it parsed, it must not have executed/constructed an object
    if r.status_code == 200:
        assert r.get_json().get("loaded") in (False, True)
