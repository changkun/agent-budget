"""One headless Claude Code session inside a sandbox: run it, keep its transcript, price it."""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .pricing import Usage, UsageError, cost, session_usage
from .sandbox import Sandbox

CLI = "/opt/claude-code/bin/claude"
NO_TOOLS = "Agent,Task,WebSearch,WebFetch"
CLI_ENV = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1", "CI": "1"}
LIMIT = re.compile(r"usage limit|rate.?limit|hit your .*limit|limit reached|quota|overloaded|"
                   r"credit balance|not logged in|invalid api key|authentication|api error|"
                   r"\b(401|429|500|502|503|529)\b", re.IGNORECASE)


class Unavailable(RuntimeError):
    """The model could not be used (limit, login or API error). The session is no result."""

    def __init__(self, reason: str, usd: float):
        super().__init__(reason)
        self.usd = usd


@dataclass
class Session:
    usd: float
    usage: dict[str, Usage]
    seconds: float
    turns: int | None
    stopped: str                 # "", "budget" or "timeout"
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
    proc = box.popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                     errors="replace")
    lines: list[str] = []
    errors: list[str] = []
    readers = [threading.Thread(target=lambda f, out: out.extend(f), args=a, daemon=True)
               for a in ((proc.stdout, lines), (proc.stderr, errors))]
    for r in readers:
        r.start()
    stopped = ""
    try:
        proc.wait(timeout_s)
    except subprocess.TimeoutExpired:
        stopped = "timeout"
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
    for r in readers:
        r.join(20)
    proc.stdout.close()
    proc.stderr.close()
    transcript.parent.mkdir(parents=True, exist_ok=True)
    transcript.write_text("".join(lines), encoding="utf-8")
    return read(lines, "".join(errors), model=model, prices=prices, seconds=time.time() - t0,
                stopped=stopped)


def read(lines: list[str], stderr: str, *, model: str, prices: dict, seconds: float = 0.0,
         stopped: str = "") -> Session:
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    cli_costs = {m: v.get("costUSD") for m, v in (result.get("modelUsage") or {}).items()}
    if result.get("subtype") == "error_max_budget_usd":
        stopped = "budget"
    text = str(result.get("result") or "")
    try:
        usage = session_usage(events, model)
        usd = cost(usage, prices, cli_costs)
        problem = ""
    except UsageError as e:
        usage, usd, problem = {}, float(result.get("total_cost_usd") or 0.0), str(e)
    if not stopped and (result.get("is_error") or not result):
        reason = text or stderr or "no result"
        if LIMIT.search(reason) or not usage:
            raise Unavailable(reason[-300:], usd)
    if problem:
        raise Unavailable(f"usage: {problem}", usd)
    return Session(usd, usage, round(seconds, 1), result.get("num_turns"), stopped,
                   init.get("session_id", ""), init.get("claude_code_version", ""), text, events)
