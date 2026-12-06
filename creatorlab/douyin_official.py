"""Read-only boundary for the reviewed Douyin Open CLI release."""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path


SUPPORTED_VERSION = "1.0.12"
MAX_WORK_PAGE_SIZE = 30
_MAX_OUTPUT = 4 * 1024 * 1024
_KNOWN_ERRORS = {
    "AUTH_REQUIRED", "AUTH_REFRESH_FAILED", "INVALID_ARGUMENT",
    "REQUEST_TIMEOUT", "REQUEST_CANCELED", "RATE_LIMITED",
}


class CliError(RuntimeError):
    """Safe to show in diagnostics. Never includes child output or arguments."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ConnectionStatus:
    version: str
    state: str


def find_cli():
    name = "douyin-open-cli.exe" if os.name == "nt" else "douyin-open-cli"
    if configured := os.environ.get("CREATORLAB_DOUYIN_CLI"):
        path = Path(configured)
        return path if path.is_absolute() and path.is_file() else None
    if os.name == "nt" and (local := os.environ.get("LOCALAPPDATA")):
        default = Path(local) / "douyin-open-cli" / "bin" / name
        if default.is_file():
            return default
    if os.name != "nt":
        default = Path.home() / ".local" / "bin" / name
        if default.is_file():
            return default
    found = shutil.which(name)
    return Path(found) if found and Path(found).is_absolute() else None


class DouyinOfficialProvider:
    def __init__(self, executable=None):
        path = Path(executable) if executable is not None else find_cli()
        if path is None or not path.is_absolute() or not path.is_file():
            raise CliError("CLI_NOT_FOUND")
        if os.name == "nt" and path.suffix.lower() != ".exe":
            raise CliError("INVALID_EXECUTABLE")
        self._executable = path

    def connection_status(self):
        version = self._version()
        if version != SUPPORTED_VERSION:
            return ConnectionStatus(version, "unsupported_version")
        data = self._request(("auth", "status"), timeout=3)
        states = {"missing": "login_required", "expired": "token_expired"}
        credential = data.get("credential_status")
        state = states.get(credential) if isinstance(credential, str) else None
        if state is None and data.get("logged_in") is True:
            if data.get("reauthorization_required") is True:
                state = "review_permissions"
            elif data.get("reauthorization_required") is False:
                state = "signed_in"
        return ConnectionStatus(version, state or "unknown")

    def list_own_works(self, *, count=10, cursor_ms=None, cancel=None):
        """Return the official response in memory for schema verification."""
        if type(count) is not int or not 1 <= count <= MAX_WORK_PAGE_SIZE:
            raise ValueError(f"count must be an integer from 1 to {MAX_WORK_PAGE_SIZE}")
        parts = ["video", "list", "--count", str(count)]
        if cursor_ms is not None:
            if type(cursor_ms) is not int or not 1 <= cursor_ms < 2**63:
                raise ValueError("cursor_ms must be a positive millisecond timestamp")
            parts.extend(("--max-time", str(cursor_ms)))
        if self._version(cancel=cancel) != SUPPORTED_VERSION:
            raise CliError("UNSUPPORTED_VERSION")
        return self._request(parts, timeout=20, cancel=cancel)

    def work_owner(self):
        if self._version() != SUPPORTED_VERSION:
            raise CliError("UNSUPPORTED_VERSION")
        data = self._request(("auth", "status"), timeout=3)
        owner = data.get("open_id")
        if not isinstance(owner, str) or not owner or len(owner) > 256:
            raise CliError("AUTH_REQUIRED")
        return owner

    def _version(self, cancel=None):
        raw, code = _run(self._executable, ("--version",), timeout=3, cancel=cancel)
        match = re.fullmatch(rb"douyin-open-cli version (\d{1,6}\.\d{1,6}\.\d{1,6})\s*", raw)
        if code != 0 or not match:
            raise CliError("INVALID_VERSION")
        return match[1].decode("ascii")

    def _request(self, args, *, timeout, cancel=None):
        raw, exit_code = _run(
            self._executable, (*args, "--output", "json"), timeout=timeout, cancel=cancel,
        )
        try:
            result = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeError, ValueError, RecursionError):
            raise CliError("INVALID_RESPONSE" if exit_code == 0 else "PROCESS_FAILED") from None
        if not isinstance(result, dict):
            raise CliError("INVALID_RESPONSE")
        if result.get("ok") is False:
            error = result.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            raise CliError(code if isinstance(code, str) and code in _KNOWN_ERRORS else "API_ERROR")
        if exit_code != 0:
            raise CliError("PROCESS_FAILED")
        if result.get("ok") is not True or not isinstance(result.get("data"), dict):
            raise CliError("INVALID_RESPONSE")
        return result["data"]


def _run(executable, args, *, timeout, cancel=None):
    if cancel is not None and cancel.is_set():
        raise CliError("REQUEST_CANCELED")
    deadline = time.monotonic() + timeout
    stdout = bytearray()
    output_limit = threading.Event()
    read_failed = threading.Event()

    def drain(stream, capture):
        size = 0
        try:
            while chunk := stream.read(32 * 1024):
                size += len(chunk)
                if size > _MAX_OUTPUT:
                    output_limit.set()
                    return
                if capture:
                    stdout.extend(chunk)
        except OSError:
            read_failed.set()

    try:
        process = subprocess.Popen(
            [str(executable), *args], shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except OSError:
        raise CliError("CLI_UNAVAILABLE") from None

    with process:
        readers = [
            threading.Thread(target=drain, args=(stream, capture), daemon=True)
            for stream, capture in ((process.stdout, True), (process.stderr, False))
        ]
        try:
            for reader in readers:
                reader.start()
            while True:
                if output_limit.is_set():
                    raise CliError("OUTPUT_LIMIT")
                if read_failed.is_set():
                    raise CliError("PROCESS_FAILED")
                if cancel is not None and cancel.is_set():
                    raise CliError("REQUEST_CANCELED")
                if process.poll() is not None and not any(reader.is_alive() for reader in readers):
                    return bytes(stdout), process.returncode
                if time.monotonic() >= deadline:
                    raise CliError("REQUEST_TIMEOUT")
                time.sleep(0.02)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
