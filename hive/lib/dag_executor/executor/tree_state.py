"""Did an agent change the repository? Asked of Git, never of the agent.

Local agents work straight in the project folder, so there is no fetched commit
to prove they did anything (the Multica path has one). The agent handler takes a
fingerprint before and after each local agent step and the /execute gates read
the answer.

That only works while one agent at a time writes in the checkout, so
``claim_folder`` keeps a second local run out of it.

What Git does not show here is not seen: files Git ignores, Hive's own state
folder, commits in another worktree or branch, edits in a submodule that was
already dirty, and files in an untracked nested repository. In the other
direction, any file and even an empty commit counts as a change.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Iterator

from hive.lib.config import resolve_state_dir

from .errors import FolderBusyError

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # type: ignore[assignment]

_GIT_TIMEOUT_S = 60
# Hive's own bookkeeping. Writing it is not doing the story.
_MARKER_FILES = (".hive-task-status.json",)


def _git(root: Path, *args: str) -> bytes:
    # A caller's GIT_DIR / GIT_INDEX_FILE would point us at another repository.
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"}
    }
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return subprocess.run(
        ["git", "-C", str(root), *args],
        env=env,
        check=True,
        capture_output=True,
        timeout=_GIT_TIMEOUT_S,
    ).stdout


def _bookkeeping_paths(root: Path) -> list[str]:
    paths = {".pHive", *_MARKER_FILES}
    state_dir = Path(resolve_state_dir(cwd=root, env=dict(os.environ)))
    try:
        relative = state_dir.relative_to(root.resolve()).as_posix()
    except ValueError:
        relative = "."
    if relative != ".":
        paths.add(relative)
    return sorted(paths)


def _hash_file(path: Path) -> str:
    if path.is_symlink():
        return "link:" + os.readlink(path)
    if not path.is_file():
        return "absent-or-dir"
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return f"{path.stat().st_mode:o}:{digest.hexdigest()}"


def tree_fingerprint(root: Path | str) -> str | None:
    """Fingerprint HEAD plus every uncommitted file's content in ``root``'s repository.

    Returns ``None`` when Git cannot answer (no repository, no git, timeout).
    """
    root = Path(root)
    try:
        top = Path(os.fsdecode(_git(root, "rev-parse", "--show-toplevel")).rstrip("\n"))
        try:
            head = _git(root, "rev-parse", "--verify", "-q", "HEAD")
        except subprocess.CalledProcessError:
            head = b"unborn"  # a repository without its first commit
        excludes = [
            f":(exclude,top,literal){(root.resolve() / p).relative_to(top.resolve()).as_posix()}"
            for p in _bookkeeping_paths(root)
        ]
        status = _git(
            root,
            "status",
            "--porcelain=v1",
            "-z",
            "--no-renames",
            "--untracked-files=all",
            "--",
            ":(top)",  # a monorepo agent may edit a sibling package
            *excludes,
        )
        digest = hashlib.sha256(head)
        for entry in filter(None, status.split(b"\0")):
            digest.update(entry + b"\0")
            digest.update(_hash_file(top / os.fsdecode(entry[3:])).encode())
        return digest.hexdigest()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def tree_changed(before: str | None, after: str | None) -> bool:
    """True only when both fingerprints exist and differ. Unknown is not a yes."""
    return before is not None and after is not None and before != after


def _try_lock(handle: IO[str]) -> None:
    """Raise ``OSError`` when someone else holds it. Released when it is closed."""
    if fcntl is not None:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:  # pragma: no cover
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)


@contextmanager
def claim_folder(root: Path | str) -> Iterator[None]:
    """Hold this checkout for one local run; refuse if another run holds it.

    Two agents in one checkout would each be credited with the other's work. The
    lock file lives in the checkout's own Git folder, so every subfolder shares it
    and every worktree has its own. The system drops the lock if the run dies.
    Without Git there is nothing to lock: the gate fails there anyway.
    """
    try:
        git_dir = Path(os.fsdecode(_git(Path(root), "rev-parse", "--absolute-git-dir")).rstrip("\n"))
    except (OSError, subprocess.SubprocessError):
        yield
        return
    lock = git_dir / "hive-local-run.lock"
    try:
        handle = lock.open("a", encoding="utf-8")
    except OSError as exc:
        raise FolderBusyError(f"could not open {lock} to claim this checkout: {exc}") from exc
    with handle:
        try:
            _try_lock(handle)
        except OSError as exc:
            raise FolderBusyError(
                f"another local Hive run is already working in the checkout of {root}. "
                "Wait for it to finish, or run this story in a separate Git worktree."
            ) from exc
        yield
