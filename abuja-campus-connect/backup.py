"""Copy a stopped instance's state to a new directory."""
import argparse
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def copy_state(source, destination, database="campus.db"):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if Path(database).name != database or database in {"", ".", ".."}:
        raise ValueError("Use the name of a database file inside the source directory.")
    if source == destination or source in destination.parents:
        raise ValueError("Choose a destination outside the source directory.")
    if destination.exists():
        raise FileExistsError(destination)
    if not (source / database).is_file():
        raise FileNotFoundError(source / database)
    with TemporaryDirectory(prefix=".campus-copy-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "state"
        staging.mkdir(mode=0o700)
        uri = (source / database).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as origin, closing(sqlite3.connect(staging / database)) as target:
            origin.backup(target)
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Backup integrity check failed.")
        for directory in ("uploads", "attachments"):
            if (source / directory).is_dir():
                shutil.copytree(source / directory, staging / directory)
        secret = source / ".secret_key"
        if secret.is_file():
            shutil.copyfile(secret, staging / secret.name)
            (staging / secret.name).chmod(0o600)
        os.rename(staging, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("--database", default="campus.db")
    args = parser.parse_args()
    copy_state(args.source, args.destination, args.database)
