"""Apply a confirmed client revision to a systemd-managed node."""
import json
import logging
import os
import re
import subprocess  # nosec B404
import threading
import time
from pathlib import Path

REPOSITORY = "https://github.com/jatixs/tgbotvpscp.git"
SERVICE = "tg-node.service"
GIT = "/usr/bin/git"
COMMIT = re.compile(r"[0-9a-f]{40}")
BRANCH = re.compile(r"(?![-/])(?!.*(?:\.\.|//))(?!.*[./]$)[A-Za-z0-9._/-]{1,255}")


class ClientUpdater:
    def __init__(self, root: str):
        self.root = Path(root)
        self.commit = ""
        self.version = self._read_version()
        self.supported = False
        self.failed = None
        self.worker = None
        self.restart_requested = threading.Event()
        self.guarded = os.environ.get("TGBOT_GUARD") == "node"
        if self.guarded and os.getenv("TGBOT_FAILED_JOB", "").isdigit():
            self.failed = int(os.environ["TGBOT_FAILED_JOB"])
        self.restarting = False
        self.lock = threading.Lock()
        if not (self.root / ".git").is_dir():
            return
        try:
            self.commit = self._git("rev-parse", "HEAD").decode().strip()
            if self.guarded:
                self.supported = bool(COMMIT.fullmatch(self.commit)) and os.access(self.root / ".git", os.W_OK)
                return
            if not COMMIT.fullmatch(self.commit) or not hasattr(os, "geteuid") or os.geteuid() != 0:
                return
            main_pid = self._systemctl("show", "--property=MainPID", "--value")
            self.supported = main_pid.decode().strip() == str(os.getpid())
        except (OSError, subprocess.SubprocessError):
            logging.debug("Node client updates are unavailable", exc_info=True)

    def _git(self, *args, timeout=30):
        # The update path validates the branch and commit before passing them as Git arguments.
        return subprocess.run(  # nosec B603
            [GIT, *args], cwd=self.root, stdin=subprocess.DEVNULL,
            shell=False, capture_output=True,
            timeout=timeout, check=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        ).stdout

    def _systemctl(self, *args):
        # Callers use fixed show/restart options for this service.
        return subprocess.run(  # nosec B603
            ["/usr/bin/systemctl", *args, SERVICE], cwd=self.root, stdin=subprocess.DEVNULL,
            shell=False, capture_output=True, timeout=30, check=True,
        ).stdout

    def _read_version(self) -> str:
        try:
            for p in (self.root / "CHANGELOG.md", self.root / "docs" / "CHANGELOG.md"):
                if p.is_file():
                    content = p.read_text(encoding="utf-8")
                    m = re.search(r"## \[(\d+\.\d+\.\d+)\]", content)
                    if m:
                        return f"v{m.group(1)}"
            if (self.root / ".git").is_dir():
                content = self._git("show", "HEAD:docs/CHANGELOG.md", timeout=5).decode()
                m = re.search(r"## \[(\d+\.\d+\.\d+)\]", content)
                if m:
                    return f"v{m.group(1)}"
        except (OSError, UnicodeError, subprocess.SubprocessError):
            logging.debug("Unable to read node client version", exc_info=True)
        return ""

    def report(self):
        # A trial has not yet received and verified the agent's reply.
        trial = self.guarded and (self.root / ".release-rollback/pending").exists()
        return {
            "commit": self.commit,
            "version": self.version,
            "supported": self.supported,
            "failed": self.failed,
            "busy": trial or self.restarting or bool(self.worker and self.worker.is_alive()),
        }

    def offer(self, job):
        if not self.supported or not isinstance(job, dict):
            return
        job_id, branch, commit, expires = (job.get(key) for key in ("id", "branch", "commit", "expires_at"))
        if type(job_id) is not int or job_id <= 0 or not isinstance(commit, str) or not COMMIT.fullmatch(commit):
            return
        if not isinstance(branch, str) or not BRANCH.fullmatch(branch):
            return
        if type(expires) not in (int, float) or not expires > time.time():
            return
        with self.lock:
            if (
                self.restarting
                or job_id == self.failed
                or commit == self.commit
                or (self.worker and self.worker.is_alive())
            ):
                return
            self.worker = threading.Thread(target=self._update, args=(job_id, branch, commit, expires), daemon=True)
            self.worker.start()

    def _update(self, job_id: int, branch: str, commit: str, expires: float):
        try:
            if self._git("status", "--porcelain", "--untracked-files=no"):
                raise RuntimeError("The node checkout has local changes")
            ref = f"refs/heads/{branch}"
            self._git("check-ref-format", ref)
            self._git("fetch", "--no-tags", "--no-recurse-submodules", "--depth=32", REPOSITORY, ref, timeout=240)
            self._git("merge-base", "--is-ancestor", commit, "FETCH_HEAD")
            for file in (
                "node/node.py",
                "node/software_update.py",
                "node/endpoint_migration.py",
                "node/operation_journal.py",
                "network_validation.py",
            ):
                compile(self._git("show", f"{commit}:{file}"), file, "exec")
            if time.time() >= expires:
                return
            if self._git("rev-parse", "HEAD").decode().strip() != self.commit:
                raise RuntimeError("The node revision changed during the update")
            if self._git("status", "--porcelain", "--untracked-files=no"):
                raise RuntimeError("The node checkout changed during the update")
            if self.guarded:
                request = self.root / ".next-release"
                temporary = request.with_suffix(".tmp")
                temporary.write_text(json.dumps({"id": job_id, "commit": commit, "previous": self.commit,
                                                 "expires": expires}), encoding="ascii")
                temporary.replace(request)
                self.restarting = True
                self.restart_requested.set()
                return
            self._git("checkout", "--detach", "--no-overwrite-ignore", commit)
            try:
                self.restarting = True
                self._systemctl("--no-block", "restart")
            except (OSError, subprocess.SubprocessError):
                self.restarting = False
                self._git("checkout", "--detach", "--no-overwrite-ignore", self.commit)
                raise
        except Exception:
            logging.exception("Node client update %s failed", job_id)
            self.failed = job_id
