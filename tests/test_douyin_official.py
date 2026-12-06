import json
import sys
import threading
from pathlib import Path

import pytest

from creatorlab import douyin_official as cli


@pytest.fixture
def provider():
    return cli.DouyinOfficialProvider(Path(sys.executable))


def test_list_own_works_sends_allowlisted_arguments_and_preserves_zero(provider, monkeypatch):
    calls = []

    def run(executable, args, **kwargs):
        calls.append(args)
        if args == ("--version",):
            return b"douyin-open-cli version 1.0.12\r\n", 0
        payload = {"ok": True, "data": {"some_count": 0, "unknown": None}}
        return json.dumps(payload).encode("utf-8"), 0

    monkeypatch.setattr(cli, "_run", run)
    assert provider.list_own_works(count=7, cursor_ms=1_785_000_000_000) == {
        "some_count": 0, "unknown": None,
    }
    assert calls == [
        ("--version",),
        ("video", "list", "--count", "7", "--max-time", "1785000000000", "--output", "json"),
    ]


@pytest.mark.parametrize("count", [0, 31, True, "1", "--yes"])
def test_count_must_be_valid_before_starting_cli(provider, count):
    with pytest.raises(ValueError, match="count"):
        provider.list_own_works(count=count)


def test_unknown_version_makes_no_business_call(provider, monkeypatch):
    def run(_, args, **kwargs):
        assert args == ("--version",)
        return b"douyin-open-cli version 1.0.13\n", 0

    monkeypatch.setattr(cli, "_run", run)
    assert provider.connection_status().state == "unsupported_version"
    with pytest.raises(cli.CliError, match="UNSUPPORTED_VERSION"):
        provider.list_own_works()


@pytest.mark.parametrize(("response", "status", "expected"), [
    (b'{"ok":false,"error":{"code":"AUTH_REQUIRED","message":"secret"}}', 1, "AUTH_REQUIRED"),
    (b'{"ok":false,"error":{"code":"secret"}}', 1, "API_ERROR"),
    (b'{"ok":true,"data":{}}', 1, "PROCESS_FAILED"),
    (b'["unexpected"]', 0, "INVALID_RESPONSE"),
    (b'\xffsecret', 0, "INVALID_RESPONSE"),
])
def test_response_failures_expose_only_safe_codes(provider, monkeypatch, response, status, expected):
    monkeypatch.setattr(cli, "_run", lambda *args, **kwargs: (response, status))
    with pytest.raises(cli.CliError) as caught:
        provider._request(("auth", "status"), timeout=1)
    assert str(caught.value) == expected


def test_runner_reads_utf8_without_echoing_stderr():
    args = ("-c", "import sys; sys.stderr.write('private'); sys.stdout.buffer.write('抖音'.encode())")
    assert cli._run(sys.executable, args, timeout=3) == ("抖音".encode("utf-8"), 0)


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_runner_enforces_output_limit(monkeypatch, stream):
    monkeypatch.setattr(cli, "_MAX_OUTPUT", 256)
    args = ("-c", f"import sys, time; sys.{stream}.buffer.write(b'x' * 65536); time.sleep(5)")
    with pytest.raises(cli.CliError, match="OUTPUT_LIMIT"):
        cli._run(sys.executable, args, timeout=3)


def test_runner_times_out_and_cancels():
    args = ("-c", "import time; time.sleep(5)")
    with pytest.raises(cli.CliError, match="REQUEST_TIMEOUT"):
        cli._run(sys.executable, args, timeout=0.15)

    cancel = threading.Event()
    timer = threading.Timer(0.15, cancel.set)
    timer.start()
    try:
        with pytest.raises(cli.CliError, match="REQUEST_CANCELED"):
            cli._run(sys.executable, args, timeout=3, cancel=cancel)
    finally:
        timer.cancel()
        timer.join()
