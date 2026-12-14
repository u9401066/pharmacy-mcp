"""Optional same-host admission for trusted Linux workers on a local filesystem."""

import os
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager


def _claim(directory: str) -> int | None:
    if not sys.platform.startswith("linux") or not os.path.isabs(directory):
        raise OSError("A local absolute Linux slot directory is required")
    import fcntl

    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    root = os.open(directory, flags | os.O_DIRECTORY)
    try:
        if os.fstat(root).st_mode & 0o022:
            raise OSError("Unsafe slot directory")
        # Contiguous, pre-provisioned files define the limit for all workers.
        # Never create a second pool when the configured mount is absent.
        for i in range(512):
            try:
                fd = os.open(f"{i}.slot", flags | os.O_NONBLOCK, dir_fd=root)
            except FileNotFoundError:
                if i == 0:
                    raise
                return None
            try:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or info.st_mode & 0o022
                ):
                    raise OSError("Unsafe slot file")
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
            except BaseException:
                os.close(fd)
                raise
            else:
                return fd
        return None
    finally:
        os.close(root)


@contextmanager
def host_slot(directory: str | None) -> Iterator[bool | None]:
    """No queue, writes or patient data. Closing the descriptor releases the lock."""
    if directory is None:
        yield True
        return
    try:
        fd = _claim(directory)
    except (OSError, ValueError):
        yield None
        return
    try:
        yield fd is not None
    finally:
        if fd is not None:
            os.close(fd)
