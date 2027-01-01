"""Publish complete ZIPs and restore SQLite through its online backup API."""

import os
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from contextlib import closing
from pathlib import Path

_lock = threading.RLock()
_nodes = ("node.db", "nodes.db")
_sidecars = (".db-wal", ".db-shm", ".db-journal")


def _validate(db, name):
    if not db.execute("PRAGMA page_count").fetchone()[0]:
        raise ValueError(f"Empty database: {name}")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError(f"Invalid database: {name}")
    table = "nodes" if name in _nodes else "bot_config" if name == "bot.db" else None
    if table and not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone():
        raise ValueError(f"Missing table: {table}")


def _check_live_schema(db, target):
    if target.name not in (*_nodes, "bot.db") or not target.exists():
        return
    # Replacing a running ORM's schema with an older one requires offline migrations.
    columns = """
        SELECT m.name, c.name FROM sqlite_master AS m, pragma_table_info(m.name) AS c
        WHERE m.type='table' AND m.name NOT LIKE 'sqlite_%'
    """
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as live:
        if set(live.execute(columns)) - set(db.execute(columns)):
            raise ValueError(f"Incompatible schema: {target.name}")


def _copy_database(source, target, *, restoring=False):
    deadline = time.monotonic() + 60

    def progress(status, remaining, total):
        if status != getattr(sqlite3, "SQLITE_DONE", 101) and time.monotonic() >= deadline:
            raise TimeoutError(f"SQLite backup timed out: {source.name}")

    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst, pages=256, progress=progress, sleep=0.1)
            if not restoring:
                dst.execute("PRAGMA journal_mode=DELETE")
                _validate(dst, source.name)


def _raise_walk_error(error):
    raise error


def _sources(directory, kind, skip_dirs):
    if kind == "nodes":
        for name in _nodes:
            if (directory / name).is_file():
                yield directory / name, Path("node.db")
                return
        raise FileNotFoundError("Missing node database")
    for root, dirs, files in os.walk(directory, onerror=_raise_walk_error):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for name in files:
            path = Path(root) / name
            if path.is_symlink() or name == "ssh_known_hosts" or name.endswith(_sidecars):
                continue
            if path == directory / "nodes.db" and (directory / "node.db").exists():
                continue
            yield path, path.relative_to(directory)


def create_archive(backup_dir, kind, source_dir, skip_dirs=()):
    output = Path(backup_dir)
    output.mkdir(parents=True, exist_ok=True)
    with _lock, tempfile.TemporaryDirectory(dir=output) as temp:
        archive = Path(temp) / "backup.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path, relative in _sources(Path(source_dir), kind, skip_dirs):
                if path.suffix == ".db" and kind != "logs":
                    snapshot = Path(temp) / "snapshot.db"
                    _copy_database(path, snapshot)
                    zf.write(snapshot, relative)
                    snapshot.unlink()
                else:
                    zf.write(path, relative)
            if not zf.filelist:
                raise ValueError("No files to back up")
        final = output / f"{kind}_backup_{time.time_ns()}.zip"
        archive.replace(final)
        return str(final)


def restore_archive(filepath, kind, directory):
    root = Path(directory).resolve()
    with _lock, tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(filepath) as zf:
        names = set(zf.namelist())
        if len(names) != len(zf.filelist):
            raise ValueError("Duplicate archive entry")
        if kind == "nodes" and not names.intersection(_nodes):
            raise ValueError("Missing node database in archive")
        files = []
        for member in zf.infolist():
            name = member.filename
            if member.is_dir() or name.endswith((".db-shm", ".db-journal")):
                continue
            if name == "ssh_known_hosts":
                continue
            base = name.removesuffix("-wal")
            if kind == "nodes" and base not in _nodes:
                continue
            if base == "nodes.db" and "node.db" in names:
                continue
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or str(relative) != name:
                raise ValueError("Invalid archive entry")
            target = root / ("node.db" if name == "nodes.db" else relative)
            if not target.resolve().is_relative_to(root) or target.is_symlink():
                raise ValueError("Invalid restore destination")
            source = Path(zf.extract(member, temp))
            # Legacy config ZIPs may contain a WAL. Read it only in staging.
            if not name.endswith(".db-wal"):
                files.append((source, target))
        if not files:
            raise ValueError("Empty backup")
        for source, target in files:
            if source.suffix == ".db" and kind != "logs":
                with closing(sqlite3.connect(source)) as db:
                    _validate(db, target.name)
                    _check_live_schema(db, target)
        for source, target in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.suffix == ".db" and kind != "logs":
                _copy_database(source, target, restoring=True)
            else:
                shutil.copyfile(source, target)
