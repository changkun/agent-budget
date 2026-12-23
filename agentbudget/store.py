"""Code states of one chain of work, kept as commits in a bare git repository.

A state is a named ref. Saving under a parent records the history, so two branches that fork
from one state share it. `export`/`restore_from` move a whole store through one bundle file,
which is how states survive the loss of the machine.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path

NOT_CODE = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", "node_modules",
            ".mypy_cache", ".ruff_cache"}
WHO = {"GIT_AUTHOR_NAME": "agentbudget", "GIT_AUTHOR_EMAIL": "agentbudget@localhost",
       "GIT_COMMITTER_NAME": "agentbudget", "GIT_COMMITTER_EMAIL": "agentbudget@localhost"}


class Store:
    def __init__(self, repo: Path):
        self.repo = Path(repo)
        if not (self.repo / "HEAD").exists():
            self.repo.mkdir(parents=True, exist_ok=True)
            self._git("init", "-q", "--bare")

    def _git(self, *args: str, tree: Path | None = None, index: Path | None = None) -> str:
        env = {"PATH": os.environ["PATH"], "HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_DIR": str(self.repo), **WHO}
        if tree:
            env.update(GIT_WORK_TREE=str(tree), GIT_INDEX_FILE=str(index))
        r = subprocess.run(["git", *args], cwd=tree or self.repo, env=env, text=True,
                           capture_output=True)
        if r.returncode:
            raise RuntimeError(f"git {args[0]}: {r.stderr.strip()}")
        return r.stdout.strip()

    @contextmanager
    def _index(self):
        """A private index file: several branches of a chain use the store at the same time."""
        path = self.repo / f"index.{uuid.uuid4().hex}"
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)

    def states(self) -> dict[str, str]:
        out = self._git("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", "refs/states")
        return dict(line.split() for line in out.splitlines())

    def save(self, name: str, workdir: Path, parent: str | None = None) -> str:
        """Commit every file of `workdir`. Caches, environments and nested repositories are
        deleted from it first; ignore files written by the agent have no effect."""
        for top, dirs, files in os.walk(workdir):
            for name_ in [d for d in dirs if d in NOT_CODE]:
                path = Path(top) / name_
                path.unlink() if path.is_symlink() else shutil.rmtree(path)
                dirs.remove(name_)
            if ".git" in files:
                (Path(top) / ".git").unlink()
        with self._index() as index:
            self._git("add", "-A", "-f", ".", tree=workdir, index=index)
            tree = self._git("write-tree", tree=workdir, index=index)
        parents = ["-p", self.states()[parent]] if parent else []
        sha = self._git("commit-tree", tree, *parents, "-m", name)
        self._git("update-ref", f"refs/states/{name}", sha)
        return sha

    def checkout(self, name: str, dest: Path) -> Path:
        """Write a state's files into a new directory, without any git metadata."""
        dest = Path(dest)
        dest.mkdir(parents=True)
        with self._index() as index:
            self._git("read-tree", f"refs/states/{name}", tree=dest, index=index)
            self._git("checkout-index", "-a", "-f", tree=dest, index=index)
        return dest

    def diff_stat(self, a: str, b: str) -> dict[str, int]:
        """Lines of `a` and lines added and removed on the way to `b`, code files only."""
        added = removed = 0
        for line in self._git("diff", "--numstat", "-M", f"refs/states/{a}",
                              f"refs/states/{b}", "--", "*.py").splitlines():
            x, y, _ = line.split("\t", 2)
            added, removed = added + int(x), removed + int(y)
        listing = self._git("ls-tree", "-r", "--name-only", f"refs/states/{a}").splitlines()
        before = sum(self._git("show", f"refs/states/{a}:{f}").count("\n") + 1
                     for f in listing if f.endswith(".py"))
        return {"before": before, "added": added, "removed": removed}

    def export(self, bundle: Path) -> Path:
        bundle = Path(bundle)
        bundle.parent.mkdir(parents=True, exist_ok=True)
        tmp = bundle.with_name(f"{uuid.uuid4().hex}.tmp")
        self._git("bundle", "create", "-q", str(tmp), "--all")
        tmp.replace(bundle)
        return bundle

    @classmethod
    def restore_from(cls, bundle: Path, repo: Path) -> "Store":
        store = cls(repo)
        store._git("fetch", "-q", str(Path(bundle).resolve()), "refs/states/*:refs/states/*")
        return store
