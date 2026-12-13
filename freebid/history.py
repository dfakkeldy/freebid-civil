"""One directory per job. The caller retains the trusted head separately."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NamedTuple

from .codec import canonical, decode, digest, nonblank, require
from .record import validate


class Head(NamedTuple):
    version: int
    digest: str


def verify(job, entries, head):
    """Verify framing, links and the exact trusted end of the chain."""
    nonblank(job)
    require(isinstance(head, Head) and type(head.version) is int and head.version > 0,
            "trusted_head_required")
    previous = None
    for index, row in enumerate(entries, 1):
        require(isinstance(row, dict) and set(row) == {"job", "version", "previous", "data", "digest"}
                and isinstance(row["data"], dict), "entry_shape")
        require(row["job"] == job, "wrong_job")
        require(type(row["version"]) is int and row["version"] == index, "version_sequence")
        require(row["previous"] == previous, "broken_link")
        previous = digest({key: value for key, value in row.items() if key != "digest"})
        require(previous == row["digest"], "digest_mismatch")
    require(entries and Head(len(entries), previous) == head, "head_mismatch")
    return head


def _read(directory):
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), "job_directory")
    paths = sorted(p for p in directory.iterdir()
                   if not p.name.startswith(".pending-")
                   and not (p.name == ".DS_Store" and not p.is_symlink() and p.is_file()))
    entries = []
    for index, path in enumerate(paths, 1):
        require(path.name == f"{index:012d}.json" and not path.is_symlink() and path.is_file(),
                "unexpected_history_file")
        raw = path.read_bytes()
        row = decode(raw)
        require(raw == canonical(row) + b"\n", "noncanonical_entry")
        entries.append(row)
    return entries


def history(directory, job, head):
    entries = _read(directory)
    verify(job, entries, head)
    for row in entries:
        validate(job, row["data"])
    return entries


def save(directory, job, data, head):
    """Use None only to create a history. A racing save cannot replace a version."""
    directory = Path(directory)
    snapshot = decode(canonical(data))
    validate(job, snapshot)
    if head is None:
        directory.mkdir(mode=0o700, exist_ok=True)
        require(not _read(directory), "history_exists")
        version, previous = 1, None
    else:
        history(directory, job, head)
        version, previous = head.version + 1, head.digest
    row = dict(job=job, version=version, previous=previous, data=snapshot)
    row["digest"] = digest(row)
    payload = canonical(row) + b"\n"
    target = directory / f"{version:012d}.json"
    # The hard link publishes a complete file and fails if that number already exists.
    with NamedTemporaryFile(dir=directory, prefix=".pending-") as pending:
        pending.write(payload)
        pending.flush()
        os.fsync(pending.fileno())
        try:
            os.link(pending.name, target)
        except FileExistsError as exc:
            raise ValueError("concurrent_save") from exc
    return Head(version, row["digest"])
