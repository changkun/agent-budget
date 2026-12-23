"""Run a command in its own file, process and network view, built with bubblewrap.

The sandbox starts empty: only system directories (read-only), the given mounts and the
working directory (at /work) exist inside. There is no network except loopback; with a gate
socket, HTTPS goes through agentbudget.gate and reaches only the hosts it allows. Each
sandbox has its own loopback, so programs in parallel jobs cannot collide on ports.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SYSTEM_DIRS = ("/usr", "/etc/ssl", "/etc/alternatives", "/etc/ld.so.cache", "/etc/nsswitch.conf",
               "/etc/mime.types")
HERE = Path(__file__).resolve().parent
GATE_PORT = 3128
WORK, HOME = "/work", "/home/agent"


@dataclass(frozen=True)
class Sandbox:
    workdir: Path
    ro: tuple[tuple[str, str], ...] = ()     # (host path, path inside), read-only
    rw: tuple[tuple[str, str], ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    gate: Path | None = None                 # socket of a running Gate; None = no network

    def argv(self, command: list[str]) -> list[str]:
        out = ["bwrap", "--die-with-parent", "--new-session", "--unshare-all", "--cap-drop", "ALL",
               "--uid", "1000", "--gid", "1000", "--hostname", "sandbox", "--clearenv",
               "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", HOME,
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
               "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64"]
        for d in SYSTEM_DIRS:
            if os.path.exists(d):
                out += ["--ro-bind", d, d]
        for f in sorted((HERE / "rootfs").iterdir()):       # user name and localhost
            out += ["--ro-bind", str(f), f"/etc/{f.name}"]
        for src, dst in self.ro:
            out += ["--ro-bind", src, dst]
        for src, dst in self.rw:
            out += ["--bind", src, dst]
        out += ["--bind", str(self.workdir), WORK, "--chdir", WORK]
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": HOME, "LANG": "C.UTF-8",
               "TMPDIR": "/tmp", **self.env}
        if self.gate:
            out += ["--ro-bind", str(HERE / "forward.py"), "/run/forward.py",
                    "--bind", str(self.gate), "/run/gate.sock"]
            env.setdefault("HTTPS_PROXY", f"http://127.0.0.1:{GATE_PORT}")
            env.setdefault("https_proxy", env["HTTPS_PROXY"])
            env.setdefault("NO_PROXY", "localhost,127.0.0.1")
            command = ["/usr/bin/env", "python3", "/run/forward.py", str(GATE_PORT),
                       "/run/gate.sock", *command]
        for k, v in sorted(env.items()):
            out += ["--setenv", k, v]
        return [*out, "--", *command]

    def popen(self, command: list[str], **kw) -> subprocess.Popen:
        return subprocess.Popen(self.argv(command), start_new_session=True, env={"PATH": os.environ["PATH"]},
                                stdin=subprocess.DEVNULL, **kw)

    def run(self, command: list[str], timeout: float = 120) -> subprocess.CompletedProcess:
        """Like subprocess.run; on timeout the whole sandbox is killed and returncode is 124."""
        p = self.popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       errors="replace")
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, err = p.communicate()
            return subprocess.CompletedProcess(command, 124, out, err + "\nTIMEOUT")
        return subprocess.CompletedProcess(command, p.returncode, out, err)


def available() -> bool:
    return shutil.which("bwrap") is not None
