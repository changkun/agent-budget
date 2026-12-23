"""Keep a run's files in a git repository elsewhere, so the run survives losing the machine.

The mirror is a normal clone with push access. `put` copies files in, commits and pushes to
the current branch; whatever could not be pushed goes out with the next call.
"""
from __future__ import annotations

import lzma
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .store import WHO


class Mirror:
    def __init__(self, clone: Path, tries: int = 4, wait_s: float = 2):
        self.dir, self.tries, self.wait = Path(clone), tries, wait_s
        self.lock = threading.Lock()
        if not (self.dir / ".git").exists():
            raise RuntimeError(f"{self.dir} is not a git clone")

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.dir, env={**os.environ, **WHO}, text=True,
                              capture_output=True)

    def put(self, files: dict[str, Path], message: str) -> None:
        """files: path in the mirror -> local file. A name ending in .xz is compressed."""
        with self.lock:
            for name, src in files.items():
                dest = self.dir / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if name.endswith(".xz") and not str(src).endswith(".xz"):
                    dest.write_bytes(lzma.compress(Path(src).read_bytes()))
                else:
                    shutil.copy2(src, dest)
            for args in (("add", "-A"), ("commit", "-q", "--allow-empty", "-m", message)):
                if (r := self._git(*args)).returncode:
                    raise RuntimeError(f"git {args[0]}: {r.stderr.strip()}")
            for i in range(self.tries):
                r = self._git("push", "-q", "origin", "HEAD")
                if r.returncode == 0:
                    return
                time.sleep(self.wait * 2 ** i)
            raise RuntimeError(f"push failed, kept locally: {r.stderr.strip()[-300:]}")

    def get(self, name: str, dest: Path) -> Path:
        src, dest = self.dir / name, Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".xz":
            dest.write_bytes(lzma.decompress(src.read_bytes()))
        else:
            shutil.copy2(src, dest)
        return dest

    def names(self, prefix: str = "") -> list[str]:
        return sorted(str(p.relative_to(self.dir)) for p in self.dir.rglob("*")
                      if p.is_file() and ".git" not in p.relative_to(self.dir).parts
                      and str(p.relative_to(self.dir)).startswith(prefix))
