"""os and pathlib: stat, permissions, links, scandir, files by number, system; and the module stat."""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from typing import Any

with tempfile.TemporaryDirectory() as root:
    a = os.path.join(root, "a.txt")
    with open(a, "w") as f:
        f.write("12345")
    info = os.stat(a)
    print(info.st_size, info[6], info[stat.ST_SIZE], len(info), stat.S_ISREG(info.st_mode), stat.S_ISDIR(info.st_mode))
    print(info.st_mtime_ns // 10**9 == int(info.st_mtime) == info[8], info.st_uid == os.getuid(), info.st_nlink)
    print(repr(info).startswith("os.stat_result(st_mode=33"), info == os.stat(a), tuple(info) == tuple(os.stat(a)))
    os.chmod(a, 0o640)
    print(oct(stat.S_IMODE(os.stat(a).st_mode)), stat.filemode(os.stat(a).st_mode), stat.filemode(os.stat(root).st_mode))
    print(os.access(a, os.R_OK), os.access(a, os.R_OK | os.W_OK), os.access(a, os.X_OK), os.access(a + "x", os.F_OK))
    os.utime(a, (1_000_000_000, 1_000_000_000.5))
    print(os.stat(a).st_mtime, os.path.getmtime(a), os.stat(a).st_atime_ns)
    link = os.path.join(root, "link")
    os.symlink("a.txt", link)
    print(os.readlink(link), os.path.islink(link), stat.S_ISLNK(os.lstat(link).st_mode), os.stat(link).st_size)
    os.link(a, os.path.join(root, "hard"))
    print(os.stat(a).st_nlink, os.path.samefile(a, os.path.join(root, "hard")))
    os.mkdir(os.path.join(root, "sub"), 0o700)
    print(stat.filemode(os.stat(os.path.join(root, "sub")).st_mode))
    os.symlink("nowhere", os.path.join(root, "broken"))
    with os.scandir(root) as entries:
        for e in sorted(entries, key=lambda e: e.name):
            print(e, e.name, e.path == os.path.join(root, e.name), e.is_dir(), e.is_file(), e.is_symlink(),
                  e.is_file(follow_symlinks=False), e.inode() == os.lstat(e.path).st_ino)
    print(sum(e.stat().st_size for e in os.scandir(root) if e.is_file()), sorted(os.path.basename(x) for x in os.scandir(root)))
    os.truncate(a, 2)
    print(Path(a).read_text())

    lock = os.path.join(root, "lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    print(os.write(fd, b"locked"), os.isatty(fd))
    os.fsync(fd)
    os.close(fd)
    fd = os.open(lock, os.O_RDONLY)
    print(os.read(fd, 4), os.read(fd, 100), os.read(fd, 100))
    os.close(fd)
    r, w = os.pipe()
    os.write(w, b"through")
    os.close(w)
    print(os.read(r, 100))
    os.close(r)

    p = Path(root) / "a.txt"
    p.chmod(0o755)
    print(stat.filemode(p.stat().st_mode), p.stat().st_size, p.samefile(link))
    q = Path(root, "other")
    q.symlink_to(p)
    print(q.readlink() == p, q.is_symlink(), stat.filemode(q.lstat().st_mode), q.stat(follow_symlinks=False).st_size == len(str(p)))

    boxed: Any = os.stat(a)
    print(boxed.st_size, boxed[6], [e.name for e in list[Any](os.scandir(root)) if e.name == "sub" and e.is_dir()])
    for what in ("stat", "open", "close", "scandir", "symlink", "chmod"):
        try:
            if what == "stat":
                os.stat("/no/such")
            elif what == "open":
                os.open(lock, os.O_CREAT | os.O_EXCL)
            elif what == "close":
                os.close(987)
            elif what == "scandir":
                os.scandir("/no/such")
            elif what == "symlink":
                os.symlink("x", link)
            else:
                Path("/no/such").chmod(0o600)
        except OSError as e:
            print(what, type(e).__name__, str(e).replace(root, "ROOT"))
    os.environ["OWN_NUMBER"] = "3"
    status = os.system(f"test -e '{a}' && exit $OWN_NUMBER")
    print(status, os.waitstatus_to_exitcode(status), os.system("kill -9 $$"), os.waitstatus_to_exitcode(9))

print(os.devnull, os.strerror(2), os.uname().sysname, len(os.uname()), os.uname()[0], os.getppid() > 0)
old = os.umask(0o022)
print(os.umask(old) == 0o022, len(os.getloadavg()))
print(stat.filemode(0o104755), stat.filemode(0o41777), stat.filemode(0o20666), stat.S_IRUSR | stat.S_IWUSR == 0o600)
