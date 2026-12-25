"""Fail-closed offline sandbox for one grading command. See docs/isolation.md for limits.

    argv = isolate.command([sys.executable, "-IB", "ledger.py"], root)

Run argv exactly as the original command: same cwd (root), environment and streams.
Raises Unavailable when isolation cannot be set up or shown to work. The original
command is never returned. This narrows what a submission can reach. It is not a VM.
"""
from __future__ import annotations

import functools
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import sysconfig
import tempfile
from dataclasses import dataclass

REPO = Path(__file__).resolve().parents[1]
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
BWRAP_PATH = "/usr/bin:/bin:/usr/local/bin"
PROBE_TIMEOUT = 20


class Unavailable(OSError):
    """Isolation could not be established. An infrastructure error, not a failed check."""


@dataclass(frozen=True)
class Runtime:
    kind: str           # "python" or "node"
    exe: Path           # resolved launcher that replaces cmd[0]
    execs: tuple        # every executable the sandbox may start
    files: tuple        # single readable files: executables, shared libraries
    trees: tuple        # readable directories: the Python standard library
    hidden: tuple       # directories inside trees that stay unreadable
    names: tuple        # unresolved spellings whose symlinks must be followed


# ---------------------------------------------------------------- runtime discovery

def _macho(path):
    """Return (dependencies, rpaths) from the load commands of a Mach-O file."""
    data = path.read_bytes()
    starts = [0]
    if data[:4] == b"\xca\xfe\xba\xbe":
        count = struct.unpack_from(">I", data, 4)[0]
        starts = [struct.unpack_from(">I", data, 8 + 20 * i + 8)[0] for i in range(count)]
    deps, rpaths = [], []
    for start in starts:
        if data[start:start + 4] != b"\xcf\xfa\xed\xfe":
            continue
        at = start + 32
        for _ in range(struct.unpack_from("<I", data, start + 16)[0]):
            code, size, offset = struct.unpack_from("<III", data, at)
            code &= 0x7FFFFFFF
            if code in (0x0C, 0x18, 0x1C, 0x1F, 0x20, 0x23):
                value = os.fsdecode(data[at + offset:at + size].split(b"\0")[0])
                (rpaths if code == 0x1C else deps).append(value)
            at += size
    return deps, rpaths


def _libraries(exe, images):
    """Non-system dylibs needed by the images. Anything unresolved stays denied."""
    found, seen, queue = [], set(), [(exe, ()), *((i, ()) for i in images)]

    def expand(name, loader):
        return (name.replace("@loader_path", str(loader.parent))
                .replace("@executable_path", str(exe.parent)))

    while queue:
        image, inherited = queue.pop()
        real = image.resolve()
        if real in seen:
            continue
        seen.add(real)
        deps, own = _macho(real)
        rpaths = (*(expand(r, real) for r in own), *inherited)
        for dep in deps:
            if dep.startswith("@rpath/"):
                options = [os.path.join(r, dep[7:]) for r in rpaths]
            else:
                options = [expand(dep, real)]
            for option in map(Path, options):
                if option.is_absolute() and option.is_file():
                    if not option.is_relative_to("/usr/lib") and not option.is_relative_to("/System"):
                        found.append(option)
                        queue.append((option, rpaths))
                    break
    return found


def _python():
    # A venv adds packages but no standard library, so use its base interpreter.
    name = Path(getattr(sys, "_base_executable", None) or sys.executable)
    exe = name.resolve(strict=True)
    stdlib = Path(sysconfig.get_path("stdlib"))
    dynload = Path(sysconfig.get_config_var("DESTSHARED") or stdlib / "lib-dynload")
    execs, trees = [exe], [stdlib, dynload]
    if sys.platform == "darwin":
        # Framework launchers re-exec the binary inside Python.app.
        bundle = Path(sys.base_prefix) / "Resources" / "Python.app"
        if bundle.is_dir():
            execs += (bundle / "Contents" / "MacOS").iterdir()
            trees.append(bundle)
        libraries = _libraries(exe, [*execs[1:], *dynload.glob("*.so")])
    else:
        library = Path(sysconfig.get_config_var("LIBDIR") or "/usr/lib",
                       sysconfig.get_config_var("INSTSONAME") or "")
        libraries = [library] if library.is_file() else []
    return Runtime(
        "python", exe, tuple(p.resolve() for p in execs),
        tuple(p.resolve() for p in (*execs, *libraries)),
        tuple(p.resolve(strict=True) for p in trees),
        tuple(stdlib.resolve() / n for n in ("site-packages", "dist-packages")),
        (name, Path(sys.executable), stdlib, dynload, *execs, *libraries))


def _node(name):
    exe = name.resolve(strict=True)
    extra = []
    if sys.platform == "darwin":
        extra = _libraries(exe, [])
        # Node aborts at startup if its OpenSSL config exists but cannot be read.
        extra.append(Path("/System/Library/OpenSSL/openssl.cnf"))
        if "Cellar" in exe.parts:
            prefix = Path(*exe.parts[:exe.parts.index("Cellar")])
            extra.append(prefix / "etc" / "openssl@3" / "openssl.cnf")
    return Runtime("node", exe, (exe,), tuple(p.resolve() for p in (exe, *extra)),
                   (), (), (name, exe, *extra))


def _runtime(program):
    name = Path(program)
    if not name.is_absolute():
        raise Unavailable(f"expected an absolute runtime path, got {program!r}")
    exe = name.resolve(strict=True)
    if exe == Path(sys.executable).resolve():
        return _python()
    if exe.name in ("node", "nodejs"):
        return _node(name)
    raise Unavailable(f"unsupported runtime {program!r}, expected this Python or a node binary")


# ---------------------------------------------------------------- macOS

def _links(path):
    """Every symlink crossed while resolving path, itself included."""
    found, todo, at = [], list(Path(path).parts[1:]), Path("/")
    while todo:
        part = todo.pop(0)
        if part == "..":
            at = at.parent
            continue
        step = at / part
        if step.is_symlink():
            if step in found:
                continue
            found.append(step)
            target = Path(os.readlink(step))
            if target.is_absolute():
                at, target = Path("/"), target.relative_to("/")
            todo = [*target.parts, *todo]
        else:
            at = step
    return found


def _quote(path):
    text = str(path)
    if not text.isprintable():
        raise Unavailable("unprintable character in a sandbox path")
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


# Hardware and kernel facts only. kern.proc* would list other processes.
SYSCTLS = """(sysctl-name-prefix "hw.") (sysctl-name "kern.argmax" "kern.hostname"
  "kern.iossupportversion" "kern.maxfilesperproc" "kern.ngroups"
  "kern.osproductversion" "kern.osrelease" "kern.ostype" "kern.osvariant_status"
  "kern.osversion" "kern.usrstack64" "kern.version"
  "machdep.cpu.brand_string" "vm.loadavg")"""


def _profile(runtime, root):
    def rule(action, kind, paths):
        paths = sorted(set(paths))
        return f"({action} {' '.join(f'({kind} {_quote(p)})' for p in paths)})" if paths else ""

    visible = {root, Path("/usr/share/zoneinfo"), *(Path(os.path.abspath(n)) for n in runtime.names)}
    links = {link for path in visible for link in _links(path)}
    parents = {p for path in (*visible, *links, *runtime.files, *runtime.trees) for p in path.parents}
    return "\n".join(filter(None, (
        '(version 1)',
        '(deny default)',
        # These are exempt from the default. KERN_PROCARGS2 would otherwise return the
        # environment of any process owned by the same user.
        '(deny file-map-executable nvram* process-info* process-info-codesignature)',
        '(import "dyld-support.sb")',
        # System libraries and time zones. No /etc, /Library, /usr/bin or /private/var.
        '(allow file-read* (subpath "/usr/lib") (subpath "/usr/share/icu")'
        ' (subpath "/usr/share/zoneinfo.default")'
        ' (subpath "/private/var/db/timezone") (subpath "/System/Library/Frameworks")'
        ' (subpath "/System/Library/PrivateFrameworks")'
        ' (literal "/System/Library/CoreServices/SystemVersion.plist")'
        ' (literal "/dev/urandom") (literal "/dev/random"))',
        '(allow file-map-executable (subpath "/usr/lib") (subpath "/System/Library/Frameworks")'
        ' (subpath "/System/Library/PrivateFrameworks"))',
        '(allow file-read* file-write-data (literal "/dev/null") (literal "/dev/zero"))',
        # Reopening a descriptor the process already holds grants nothing new.
        '(allow file-read* file-write-data (subpath "/dev/fd") (literal "/dev/stdin")'
        ' (literal "/dev/stdout") (literal "/dev/stderr"))',
        rule("allow file-read-metadata", "literal", links | parents),
        rule("allow file-read* file-map-executable", "literal", runtime.files),
        rule("allow file-read* file-map-executable", "subpath", runtime.trees),
        rule("deny file-read* file-map-executable", "subpath", runtime.hidden),
        rule("allow process-exec*", "literal", runtime.execs),
        '(allow process-fork)',
        '(allow signal (target same-sandbox))',
        '(allow process-info* (target same-sandbox))',
        f'(allow sysctl-read {SYSCTLS})',
        rule("allow file-read* file-write*", "subpath", [root]),
        rule("deny file-map-executable file-write-setugid", "subpath", [root]),
        '(deny network*)',
    )))


# ---------------------------------------------------------------- Linux

def _bwrap(runtime, root):
    tool = shutil.which("bwrap", path=BWRAP_PATH)
    if not tool:
        raise Unavailable("bubblewrap (bwrap) is not installed")
    argv = [tool, "--unshare-user", "--unshare-ipc", "--unshare-pid", "--unshare-net",
            "--unshare-uts", "--unshare-cgroup-try", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL", "--proc", "/proc", "--dev", "/dev"]
    for path in ("/usr/lib", "/usr/lib32", "/usr/lib64", "/lib", "/lib32", "/lib64",
                 "/usr/share/zoneinfo", "/etc/ld.so.cache"):
        argv += ["--ro-bind-try", path, path]
    for path in (*runtime.trees, *runtime.files):
        argv += ["--ro-bind", str(path), str(path)]
    for path in runtime.hidden:
        if path.is_dir() and not path.is_symlink():
            argv += ["--tmpfs", str(path), "--remount-ro", str(path)]
    # The new root is a tmpfs. Only the grading directory (and /dev/shm) stays writable.
    return [*argv, "--bind", str(root), str(root), "--remount-ro", "/", "--chdir", str(root), "--"]


# ---------------------------------------------------------------- entry points

def _wrap(runtime, root):
    if sys.platform == "darwin":
        if not os.access(SANDBOX_EXEC, os.X_OK):
            raise Unavailable("sandbox-exec is missing")
        return [SANDBOX_EXEC, "-p", _profile(runtime, root), "--"]
    if sys.platform.startswith("linux"):
        return _bwrap(runtime, root)
    raise Unavailable(f"no sandbox backend for {sys.platform}")


# Exit 0 only if allowed access works and forbidden access does not. Argument: outside file.
PROBES = {
    "python": """
import errno, os, socket, sys
outside = sys.argv[1]
assert open("inside").read() == "inside"
open("written", "w").close()
for path, mode in ((outside, "r"), (outside, "a"), (outside + ".new", "w")):
    try:
        open(path, mode).close()
    except OSError:
        continue
    sys.exit(3)
if sys.platform == "darwin":
    with socket.socket() as s:
        assert s.connect_ex(("127.0.0.1", 9)) in (errno.EPERM, errno.EACCES)
    # The parent's arguments and environment (KERN_PROCARGS2) must be out of reach.
    import ctypes
    mib, size = (ctypes.c_int * 3)(1, 49, os.getppid()), ctypes.c_size_t(0)
    assert ctypes.CDLL(None).sysctl(mib, 3, None, ctypes.byref(size), None, 0) == -1
else:
    assert {name for _, name in socket.if_nameindex()} <= {"lo"}
print("isolated")
""",
    "node": """
const fs = require("node:fs");
const outside = process.argv[1];
if (fs.readFileSync("inside", "utf8") !== "inside") process.exit(3);
fs.writeFileSync("written", "");
for (const [path, mode] of [[outside, "r"], [outside, "a"], [outside + ".new", "w"]]) {
  let fd;
  try { fd = fs.openSync(path, mode); } catch { continue; }
  process.exit(3);
}
console.log("isolated");
""",
}


@functools.lru_cache(maxsize=None)
def _verified(program):
    """Build the runtime policy, then require a live demonstration that it is enforced."""
    runtime = _runtime(program)
    with tempfile.TemporaryDirectory(prefix="cab-probe-") as temp:
        base = Path(temp).resolve()
        root, outside = base / "root", base / "outside"
        root.mkdir()
        (root / "inside").write_text("inside")
        outside.write_text("outside")
        option = ["-IBc"] if runtime.kind == "python" else ["-e"]
        argv = [*_wrap(runtime, root), str(runtime.exe), *option, PROBES[runtime.kind], str(outside)]
        env = {"HOME": str(root), "TMPDIR": str(root), "LANG": "C", "TZ": "UTC", "PATH": os.defpath}
        done = subprocess.run(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=PROBE_TIMEOUT)
        if done.returncode or done.stdout.strip() != b"isolated":
            detail = done.stderr.decode(errors="replace").strip()[-400:]
            raise Unavailable(f"{runtime.kind} isolation probe failed, exit {done.returncode}: {detail}")
        if outside.read_text() != "outside" or not (root / "written").exists():
            raise Unavailable(f"{runtime.kind} isolation probe left unexpected files")
    return runtime


def _checked_root(root, runtime):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise Unavailable("root must be an existing directory")
    root = root.resolve(strict=True)
    if root.stat().st_uid != os.geteuid():
        raise Unavailable("root must belong to the current user")
    for keep in (Path.home().resolve(), REPO, runtime.exe, *runtime.trees):
        if keep.is_relative_to(root):
            raise Unavailable(f"root {root} would expose {keep}")
    if any(root.is_relative_to(tree) for tree in runtime.trees):
        raise Unavailable(f"root {root} is inside the runtime")
    for folder, dirs, files in os.walk(root, onerror=_raise):
        for name in (*dirs, *files):
            info = os.lstat(os.path.join(folder, name))
            # A hard link would carry an outside file in under an allowed name.
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
                raise Unavailable(f"root may hold only plain files and directories, found {name!r}")
    return root


def _raise(error):
    raise error


def command(cmd: list[str], root: Path) -> list[str]:
    """Return argv that runs cmd confined to root and its runtime, or raise Unavailable."""
    if not cmd:
        raise Unavailable("empty command")
    try:
        runtime = _verified(cmd[0])
        root = _checked_root(root, runtime)
        return [*_wrap(runtime, root), str(runtime.exe), *cmd[1:]]
    except Unavailable:
        raise
    except (OSError, ValueError, struct.error, subprocess.SubprocessError) as exc:
        raise Unavailable(f"cannot establish isolation: {exc}") from exc
