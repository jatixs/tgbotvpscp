"""Apply a pinned revision between processes, under the existing service account."""
import json
import logging
import os
import re
import shutil
import signal
import subprocess  # nosec B404
import sys
import time
from pathlib import Path

GIT = "/usr/bin/git"
AGENT_PYTHON = "venv/bin/python"


def run(*argv):
    return subprocess.run(  # nosec B603
        argv, check=True, timeout=600, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, text=True,
    ).stdout.strip()


def save_state(root, backup):
    required = sum(f.stat().st_size for name in ("config", "venv", "migrations")
                   for f in (root / name).rglob("*") if not f.is_symlink() and f.is_file())
    if shutil.disk_usage(root).free < required + 64 * 1024 * 1024:
        raise OSError("Insufficient space for rollback")
    backup.mkdir(mode=0o700)
    for name in ("config", "venv", "migrations", ".env"):
        source = root / name
        if source.is_dir():
            shutil.copytree(source, backup / name, symlinks=True)
        elif source.is_file():
            shutil.copy2(source, backup / name)


def restore(root, backup, job, node):
    run(GIT, "reset", "--hard", job["previous"])
    if node:
        os.environ["TGBOT_FAILED_JOB"] = str(job["id"])
    else:
        for name in ("config", "venv", "migrations", ".env"):
            saved = backup / name
            live = root / name
            failed = backup / ("failed-" + name)
            if saved.exists():
                if live.exists():
                    live.rename(failed)
                saved.rename(live)
            elif name == "migrations" and live.exists() and not failed.exists():
                live.rename(failed)
        (root / "config/restart_flag.txt").unlink(missing_ok=True)
        run(GIT, "update-ref", "refs/tgbot/installed", job["previous"])
    (backup / "pending").unlink(missing_ok=True)
    shutil.rmtree(backup)


def migrate(root):
    python = str(root / AGENT_PYTHON)
    run(python, "-m", "pip", "install", "--upgrade", "-r", "requirements.txt")
    aerich = [str(root / "venv/bin/aerich"), "-c", "aerich.ini"]
    if (root / "migrations/models").is_dir():
        run(*aerich, "migrate", "--name", "update")
        run(*aerich, "upgrade")
    else:
        run(*aerich, "init-db")
    run(python, "migrate.py", "--lang", os.getenv("DEFAULT_LANGUAGE", "ru"))


def launch(role):
    node = role == "node"
    root = Path.cwd()
    if node:
        os.environ["TGBOT_NODE_STATE"] = str(root)
        (root / "config/.node-ready").unlink(missing_ok=True)
        root = root / "client"
        os.chdir(root)
    os.environ["TGBOT_GUARD"] = role
    os.environ.pop("TGBOT_READY", None)
    python = sys.executable if node else str(root / AGENT_PYTHON)
    program = [python, "node/node.py" if node else "bot.py"]
    request = root / ".next-release"
    backup = root / ".release-rollback"
    pending = backup / "pending"
    ready = root / ".release-ready"
    if pending.exists():
        # A previous trial was interrupted, e.g. by a host reboot.
        restore(root, backup, json.loads(pending.read_text()), node)
    if not request.exists():
        os.execv(program[0], program)
    child = None
    try:
        payload = request.read_text()
        request.unlink()
        job = json.loads(payload)
        for key in ("previous", "commit"):
            if not re.fullmatch("[0-9a-f]{40}", job[key]):
                raise ValueError("Invalid revision")
        if job["previous"] != run(GIT, "rev-parse", "HEAD") or time.time() >= job["expires"]:
            raise ValueError("Stale deployment request")
        if backup.exists():
            shutil.rmtree(backup)
        if node:
            backup.mkdir(mode=0o700)
        else:
            save_state(root, backup)
        temporary = backup / "job"
        temporary.write_text(json.dumps(job))
        temporary.replace(pending)
        run(GIT, "reset", "--hard", job["commit"])
        if not node:
            migrate(root)
        ready.unlink(missing_ok=True)
        child = subprocess.Popen(program, env={**os.environ, "TGBOT_READY": str(ready)})  # nosec B603

        def stop(signum, frame):
            child.terminate()
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, stop)
        stable_since = None
        for _ in range(120):
            if child.poll() is not None:
                raise RuntimeError("New revision stopped during startup")
            if ready.is_file() and ready.read_text() == str(child.pid):
                if stable_since is None:
                    stable_since = time.monotonic()
                if node or time.monotonic() - stable_since >= 5:
                    break
            else:
                stable_since = None
            time.sleep(1)
        else:
            raise TimeoutError("New revision did not confirm startup")
        if not node:
            run(GIT, "update-ref", "refs/tgbot/installed", job["commit"])
        pending.unlink()
    except Exception:
        logging.exception("Release activation failed")
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if pending.exists():
            restore(root, backup, json.loads(pending.read_text()), node)
        elif not node:
            (root / "config/restart_flag.txt").unlink(missing_ok=True)
            shutil.rmtree(backup, ignore_errors=True)
        os.execv(program[0], program)
    ready.unlink(missing_ok=True)
    shutil.rmtree(backup, ignore_errors=True)
    return child.wait()


if __name__ == "__main__":
    sys.exit(launch(sys.argv[1]))
