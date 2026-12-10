# -*- coding: utf-8 -*-
r"""Proves the exe in dist is the one this build just wrote.

Why this file exists: a build printed DONE while the folder still showed an exe from
an earlier date, and nothing in the build output said which file had just been made.
This prints the produced exe's full path, size, modified time and sha256, and stops
the build when that file is older than the moment the build started.

Usage (build_exe.bat calls it twice: after the copies, and again at the end):
    python verify_build_output.py dist\JIAS\JIAS.exe

The build start time is read from jias_build_start.txt in the folder the build runs in,
written by build_exe.bat with one python call. It is not passed on the command line and
not read back through a for /f loop: a project path with a space in it
(C:\Users\Gigabyte HP\Desktop\...) breaks inside a quoted for /f command.
An explicit start time may still be given as a second argument, for tests.
"""
import hashlib
import os
import sys
import time


def human(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


START_FILE = "jias_build_start.txt"


def read_started(argv):
    """(seconds, problem). The argument wins; otherwise the file the build wrote."""
    if len(argv) > 2:
        try:
            return float(argv[2]), ""
        except ValueError:
            return None, "the build start time was not a number: %r" % (argv[2],)
    path = os.path.abspath(START_FILE)
    if not os.path.isfile(path):
        return None, ("no build start time: %s is missing, so this run cannot prove the exe "
                      "is new. Run build_exe.bat, which writes it before building." % path)
    try:
        with open(path, encoding="utf-8") as handle:
            return float(handle.read().strip()), ""
    except (OSError, ValueError) as exc:
        return None, "could not read %s (%s: %s)" % (path, type(exc).__name__, exc)


def main(argv):
    if len(argv) < 2:
        print("[STOP] usage: verify_build_output.py <exe path> [build start unix seconds]")
        return 2
    exe = os.path.abspath(argv[1])
    started, problem = read_started(argv)
    if problem:
        print("[STOP] " + problem)
        return 2

    if not os.path.isfile(exe):
        print("[STOP] no exe at %s" % exe)
        print("       The build did not produce a program. Nothing can be shipped.")
        return 1

    size = os.path.getsize(exe)
    mtime = os.path.getmtime(exe)
    digest = hashlib.sha256()
    with open(exe, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    folder = os.path.dirname(exe)
    try:
        file_count = sum(len(files) for _root, _dirs, files in os.walk(folder))
    except OSError:
        file_count = -1

    print("")
    print("BUILD PROOF (this is the file the build just wrote)")
    print("  build started    : %s" % stamp(started))
    print("  exe full path    : %s" % exe)
    print("  exe size         : %s bytes (%s)" % ("{:,}".format(size), human(size)))
    print("  exe modified     : %s" % stamp(mtime))
    print("  exe sha256       : %s" % digest.hexdigest())
    print("  files beside it  : %s in %s" % (file_count, folder))
    print("  ship this folder : %s" % folder)
    print("")

    if size <= 0:
        print("[STOP] the exe is empty (0 bytes).")
        return 1
    if mtime < started - 2:
        print("[STOP] this exe is OLDER than the build that just ran.")
        print("       exe modified %s, build started %s." % (stamp(mtime), stamp(started)))
        print("       So the build did not replace it. Do not ship it.")
        print("       If Explorer shows a different date, you are looking at another folder:")
        print("       the build wrote only %s" % exe)
        return 1
    print("OK: the exe is newer than the build start, so it came from this build.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
