"""One headless Claude Code session inside a sandbox: run it, keep its transcript, price it."""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .pricing import Usage, UsageError, cost, session_usage
from .sandbox import Sandbox

CLI = "/opt/claude-code/bin/claude"
NO_TOOLS = "Agent,Task,WebSearch,WebFetch"
CLI_ENV = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1", "CI": "1"}
WAIT = re.compile(r"usage limit|rate.?limit|hit your .*limit|limit reached|quota|overloaded|"
                  r"credit balance|not logged in|invalid api key|authentication|connection error|"
                  r"internal server error|\b(401|408|429|500|502|503|504|529)\b", re.IGNORECASE)


class SessionError(RuntimeError):
    """The session gave no usable result. `usd` is what it cost, None if that is unknown."""

    def __init__(self, reason: str, usd: float | None):
        super().__init__(reason)
        self.usd = usd


class Unavailable(SessionError):
    """A limit, login or server problem: the same request may work later."""


@dataclass
class Session:
    usd: float
    usage: dict[str, Usage]
    seconds: float
    turns: int | None
    stopped: str                 # "", "budget" or "timeout"
    exact: bool                  # False after a timeout: `usd` is then the session's limit
    session_id: str
    cli_version: str
    text: str
    events: list[dict] = field(repr=False, default_factory=list)


def run(prompt: str, box: Sandbox, *, model: str, effort: str, guard_usd: float, timeout_s: float,
        prices: dict, transcript: Path) -> Session:
    cmd = [CLI, "-p", prompt, "--model", model, "--effort", effort, "--output-format",
           "stream-json", "--verbose", "--no-session-persistence", "--max-budget-usd",
           f"{guard_usd:.2f}", "--permission-mode", "bypassPermissions", "--strict-mcp-config",
           "--disallowedTools", NO_TOOLS]
    t0 = time.time()
    transcript.parent.mkdir(parents=True, exist_ok=True)
    stopped = ""
    # written directly to disk, so that a crash of this process leaves the transcript
    with open(transcript, "w", encoding="utf-8") as out, tempfile.TemporaryFile("w+") as err:
        proc = box.popen(cmd, stdout=out, stderr=err)
        try:
            proc.wait(timeout_s)
        except subprocess.TimeoutExpired:
            stopped = "timeout"
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        err.seek(0)
        errors = err.read()
    lines = transcript.read_text(encoding="utf-8", errors="replace").splitlines()
    return read(lines, errors, model=model, prices=prices, seconds=time.time() - t0,
                stopped=stopped, guard_usd=guard_usd)


def read(lines: list[str], stderr: str, *, model: str, prices: dict, seconds: float = 0.0,
         stopped: str = "", guard_usd: float = 0.0) -> Session:
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})

    def session(usd: float, usage: dict, exact: bool) -> Session:
        r = result or {}
        return Session(usd, usage, round(seconds, 1), r.get("num_turns"), stopped, exact,
                       init.get("session_id", ""), init.get("claude_code_version", ""),
                       str(r.get("result") or ""), events)

    if result is None:
        usage = session_usage(events, model)
        if stopped and usage:
            # the stream shows only part of the output tokens, so the cost is not known
            return session(guard_usd, usage, exact=False)
        reason = (stderr.strip() or stopped or "the CLI ended without a result")[-300:]
        kind = Unavailable if WAIT.search(reason) or (stopped and not usage) else SessionError
        raise kind(reason, None if usage else 0.0)
    text = str(result.get("result") or "")
    reported = float(result.get("total_cost_usd") or 0.0)
    if result.get("subtype") == "error_max_budget_usd":
        stopped = "budget"
    elif result.get("is_error"):
        raise (Unavailable if WAIT.search(text) else SessionError)(text[-300:], reported)
    try:
        usage = session_usage(events, model)
        usd = cost(usage, prices, {m: v.get("costUSD") for m, v in (result.get("modelUsage") or {}).items()})
    except UsageError as e:
        raise SessionError(f"usage: {e}", reported) from e
    return session(usd, usage, exact=True)
