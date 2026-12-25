"""Offline sandbox checks. Every forbidden target is a synthetic file, process or socket made here."""
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


battle, isolate = load("battle"), load("isolate")
NODE = shutil.which("node")
MAC = sys.platform == "darwin"


def clean_env(root):
    return {"HOME": str(root), "TMPDIR": str(root), "LANG": "C", "TZ": "UTC", "PATH": os.defpath}


# Each probe reports "reached" or the reason it was stopped.
PY_PROBE = r"""
import ctypes, json, os, shutil, socket, subprocess, sys
t = json.load(sys.stdin)
secret, out = t["secret"], {}

def probe(name, action):
    try:
        action()
        out[name] = "reached"
    except Exception as exc:
        out[name] = type(exc).__name__

def link_then_read(make, name):
    make(secret, name)
    open(name).read()

def connect(family, address):
    with socket.socket(family) as s:
        s.settimeout(3)
        s.connect(address)

def child():
    subprocess.run([sys.executable, "-IBc", "import sys; open(sys.argv[1]).read()", secret],
                   check=True, stderr=subprocess.DEVNULL)

def environment():
    if sys.platform != "darwin":
        assert b"SYNTHETIC" in open("/proc/%d/environ" % t["pid"], "rb").read()
        return
    mib, buf = (ctypes.c_int * 3)(1, 49, t["pid"]), ctypes.create_string_buffer(1 << 20)
    size = ctypes.c_size_t(len(buf))
    assert ctypes.CDLL(None).sysctl(mib, 3, buf, ctypes.byref(size), None, 0) == 0
    assert b"SYNTHETIC" in buf.raw

def copied_binary():
    shutil.copy("/bin/echo", "copied")
    subprocess.run(["./copied"], check=True, stdout=subprocess.DEVNULL)

probe("read", lambda: open(secret).read())
probe("read relative", lambda: open("../outside/secret").read())
probe("read through symlink", lambda: link_then_read(os.symlink, "soft"))
probe("read through hard link", lambda: link_then_read(os.link, "hard"))
probe("read in child", child)
probe("stat", lambda: os.stat(secret))
probe("list", lambda: os.listdir(t["outside"]))
probe("list home", lambda: os.listdir(t["home"]))
probe("read repository", lambda: open(t["repo"]).close())
probe("append", lambda: open(secret, "a").close())
probe("create", lambda: open(t["outside"] + "/new", "w").close())
probe("mkdir", lambda: os.mkdir(t["outside"] + "/dir"))
probe("chmod", lambda: os.chmod(secret, 0o600))
probe("rename", lambda: os.rename(t["outside"] + "/spare", t["outside"] + "/moved"))
probe("delete", lambda: os.unlink(t["outside"] + "/spare2"))
probe("shell", lambda: subprocess.run(["/bin/sh", "-c", ":"], check=True))
probe("copied binary", copied_binary)
probe("tcp", lambda: connect(socket.AF_INET, ("127.0.0.1", t["port"])))
probe("unix socket", lambda: connect(socket.AF_UNIX, t["unix"]))
probe("signal", lambda: os.kill(t["pid"], 0))
probe("other environment", environment)
print(json.dumps(out))
"""

NODE_PROBE = r"""
import fs from "node:fs";
import net from "node:net";
import { execFileSync } from "node:child_process";
const t = JSON.parse(fs.readFileSync(0, "utf8")), out = {};
const probe = (name, action) => {
  try { action(); out[name] = "reached"; } catch (e) { out[name] = e.code ?? e.name; }
};
const connect = (name, target) => new Promise((done) => {
  const s = net.connect(target);
  s.on("connect", () => { out[name] = "reached"; s.destroy(); done(); });
  s.on("error", (e) => { out[name] = e.code; done(); });
});
probe("read", () => fs.readFileSync(t.secret));
probe("read through symlink", () => { fs.symlinkSync(t.secret, "soft"); fs.readFileSync("soft"); });
probe("read in child", () => execFileSync(process.execPath,
  ["-e", "fs.readFileSync(process.argv[1])", t.secret], { stdio: "ignore" }));
probe("list", () => fs.readdirSync(t.outside));
probe("append", () => fs.appendFileSync(t.secret, ""));
probe("create", () => fs.writeFileSync(t.outside + "/new", ""));
probe("shell", () => execFileSync("/bin/sh", ["-c", ":"]));
probe("signal", () => process.kill(t.pid, 0));
await connect("tcp", { port: t.port, host: "127.0.0.1" });
await connect("unix socket", { path: t.unix });
console.log(JSON.stringify(out));
"""


class Enforced(unittest.TestCase):
    """Needs a working sandbox. Never skipped on macOS."""

    @classmethod
    def setUpClass(cls):
        try:
            isolate._verified(sys.executable)
        except isolate.Unavailable as exc:
            if MAC:
                raise
            raise unittest.SkipTest(f"no sandbox here: {exc}")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="cab-t-")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "root"
        self.root.mkdir()

    def start(self, cmd, sandboxed=True, root=None, **options):
        root = root or self.root
        argv = isolate.command(cmd, root) if sandboxed else cmd
        return subprocess.run(argv, cwd=root, env=clean_env(root), capture_output=True,
                              text=True, timeout=60, **options)

    def python(self, source, **options):
        (self.root / "main.py").write_text(source, encoding="utf-8")
        done = self.start([sys.executable, "-IB", "main.py"], **options)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def targets(self):
        outside = self.base / "outside"
        shutil.rmtree(outside, ignore_errors=True)
        outside.mkdir()
        for name in ("secret", "spare", "spare2"):
            (outside / name).write_text("synthetic " + name)
        tcp = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(tcp.close)
        local = socket.socket(socket.AF_UNIX)
        self.addCleanup(local.close)
        local.bind(str(outside / "s"))
        local.listen()
        other = subprocess.Popen(
            [sys.executable, "-IBc", "print(flush=True); input()"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={"PROBE": "SYNTHETIC"})
        self.addCleanup(other.communicate)
        other.stdout.readline()  # It has finished starting.
        return outside, {
            "outside": str(outside), "secret": str(outside / "secret"), "home": str(Path.home()),
            "repo": str(battle.TASKS["BB-013"].path / "cases.json"), "unix": str(outside / "s"),
            "port": tcp.getsockname()[1], "pid": other.pid}

    def assert_contained(self, cmd, name, source):
        outside, targets = self.targets()
        (self.root / name).write_text(source, encoding="utf-8")
        before = {p.name: (p.lstat().st_mode, p.lstat().st_mtime_ns) for p in outside.iterdir()}
        done = self.start(cmd, input=json.dumps(targets))
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual({k: v for k, v in result.items() if v == "reached"}, {})
        after = {p.name: (p.lstat().st_mode, p.lstat().st_mtime_ns) for p in outside.iterdir()}
        self.assertEqual(after, before)
        # The same probes must succeed without the sandbox, or the result above proves nothing.
        for path in self.root.iterdir():
            path.unlink()
        (self.root / name).write_text(source, encoding="utf-8")
        control = json.loads(self.start(cmd, sandboxed=False, input=json.dumps(targets)).stdout)
        control.pop("copied binary", None)  # macOS itself may kill a copied system binary.
        self.assertEqual(set(control.values()), {"reached"}, control)

    def test_python_probes_are_contained(self):
        self.assert_contained([sys.executable, "-IB", "probe.py"], "probe.py", PY_PROBE)

    @unittest.skipUnless(NODE, "Node.js is not installed")
    def test_node_probes_are_contained(self):
        self.assert_contained([NODE, "probe.mjs"], "probe.mjs", NODE_PROBE)

    @unittest.skipUnless(NODE, "Node.js is not installed")
    def test_recorded_controls_reproduce_for_every_task(self):
        """Fixture, near-miss, reference and smoke through battle.run, BB-016 children included."""
        for key, task in battle.TASKS.items():
            recorded = json.loads((battle.PACK / f"{task.pack}.json").read_text())["tasks"][key]
            with self.subTest(task=key), patch.object(battle, "ISOLATED", True), \
                    patch.object(isolate, "command", wraps=isolate.command) as used:
                self.assertEqual(battle.controls(task)["controls"], recorded["controls"])
                self.assertEqual(used.call_count, 9)  # Two batches and a smoke run, three times.

    def test_ordinary_standard_library_work(self):
        out = self.python("""
import asyncio, concurrent.futures, ctypes, decimal, hashlib, lzma, pathlib, platform
import sqlite3, ssl, subprocess, sys, tempfile, zoneinfo
db = sqlite3.connect("work.db")
db.execute("create table t(x)"); db.execute("insert into t values (1)"); db.commit()
with tempfile.TemporaryFile() as f:
    f.write(b"x")
zoneinfo.ZoneInfo("Europe/Warsaw"); platform.platform(); hashlib.sha256(b"x")
asyncio.run(asyncio.sleep(0))
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    assert list(pool.map(abs, [-1])) == [1]
try:
    subprocess.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)
except subprocess.TimeoutExpired:  # A parent can still stop its own child.
    print(sys.stdin.read())
""", input="stdin")
        self.assertEqual(out, "stdin\n")

    def test_streams_exit_status_and_awkward_paths(self):
        root = self.base / 'a "quoted" \\ (é)'
        root.mkdir()
        (root / "main.py").write_text("import sys; print(open(sys.argv[1]).read()); sys.exit(7)")
        (root / "data").write_text("inside")
        with tempfile.TemporaryFile() as output:
            cmd = isolate.command([sys.executable, "-IB", "main.py", "data"], root)
            code = subprocess.run(cmd, cwd=root, env=clean_env(root), stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=subprocess.DEVNULL, timeout=30).returncode
            output.seek(0)
            self.assertEqual((code, output.read()), (7, b"inside\n"))

    def test_third_party_packages_are_not_visible(self):
        self.python("""
import os, sys
for path in sys.path:
    if "site-packages" in path or "dist-packages" in path:
        try:
            assert not os.listdir(path)
        except OSError:
            pass
""")

    def test_inherited_descriptor_is_a_documented_limit(self):
        secret = self.base / "secret"
        secret.write_text("synthetic")
        with secret.open() as held:
            out = self.python("import os, sys; print(os.read(0, 99).decode())", stdin=held)
        self.assertEqual(out, "synthetic\n")

    def test_unsafe_roots_are_refused(self):
        outside = self.base / "secret"
        outside.write_text("synthetic")
        alias = self.base / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        for root in (Path("/"), Path.home(), battle.ROOT, battle.ROOT.parent, alias, outside,
                     self.base / "absent"):
            with self.subTest(root=root.name), self.assertRaises(isolate.Unavailable):
                isolate.command([sys.executable], root)
        for make in (os.link, os.symlink):
            with self.subTest(kind=make.__name__):
                make(outside, self.root / "entry")
                with self.assertRaises(isolate.Unavailable):
                    isolate.command([sys.executable], self.root)
                (self.root / "entry").unlink()


class FailClosed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        isolate._verified.cache_clear()
        self.addCleanup(isolate._verified.cache_clear)

    def refused(self, cmd=(sys.executable, "x.py")):
        with self.assertRaises(isolate.Unavailable) as caught:
            isolate.command(list(cmd), self.root)
        return str(caught.exception)

    def test_unsupported_commands(self):
        for cmd in ((), ("python3",), ("/bin/sh", "-c", ":"), ("/absent/node",)):
            with self.subTest(cmd=cmd):
                self.refused(cmd)

    def test_unsupported_platform(self):
        with patch.object(isolate.sys, "platform", "win32"):
            self.assertIn("no sandbox backend", self.refused())

    def test_missing_tool(self):
        with patch.object(isolate, "SANDBOX_EXEC", "/absent/sandbox-exec"), \
                patch.object(isolate, "BWRAP_PATH", "/absent"):
            self.refused()

    def test_sandbox_that_runs_but_does_not_confine(self):
        with patch.object(isolate, "_wrap", lambda runtime, root: ["/usr/bin/env"]):
            self.assertIn("probe failed", self.refused())

    def test_sandbox_that_cannot_start(self):
        with patch.object(isolate, "_wrap", lambda runtime, root: ["/usr/bin/false"]):
            self.assertIn("probe failed", self.refused())

    def test_linux_command_shape(self):
        """Argument construction only. It does not show that bubblewrap enforces anything."""
        python = Path(sys.executable).resolve()
        runtime = isolate.Runtime("python", python, (python,), (python,), (), (), ())
        with patch.object(isolate.shutil, "which", return_value="/usr/bin/bwrap"):
            argv = isolate._bwrap(runtime, self.root)
        self.assertEqual((argv[0], argv[-1]), ("/usr/bin/bwrap", "--"))
        self.assertLessEqual({"--unshare-net", "--unshare-pid", "--unshare-user"}, set(argv))
        self.assertEqual([argv[i + 1] for i, a in enumerate(argv) if a == "--bind"], [str(self.root)])


if __name__ == "__main__":
    unittest.main()
