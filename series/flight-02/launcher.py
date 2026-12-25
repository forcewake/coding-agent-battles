"""Restricted task interface. Run with isolated Python (-I -B). No user code runs in this process."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import isolate

EDIT = {"19":"solve.py", "20":"solve.mjs", "21":"report.sql", "22":"solve.py",
        "23":"solve.mjs", "24":"solve.py"}
ORDER = (ROOT / "order").read_text().split()
RUN = sys.argv[0].removesuffix("launcher.py") + "local"


def read(p):
    if not p.is_file() or p.is_symlink() or p.stat().st_nlink != 1 or p.stat().st_size > 1000000:
        sys.exit("Unexpected file")
    return p.read_bytes()


def log(action, key, content=b""):
    with (ROOT / "activity.jsonl").open("a") as out:
        print(json.dumps([time.time_ns(), action, key, hashlib.sha256(content).hexdigest()]), file=out)


def smoke(task):
    src = ROOT / task
    node = EDIT[task].endswith(".mjs")
    cmd = ([shutil.which("node"), "smoke.mjs"] if node else [sys.executable, "-EsB", "smoke.py"])
    with tempfile.TemporaryDirectory() as work:
        path = Path(work).resolve()
        for f in src.iterdir():
            (path / f.name).write_bytes(read(f))
        env = dict(PATH=os.defpath, LANG="C", TZ="UTC", HOME=str(path), TMPDIR=str(path))
        try:
            done = subprocess.run(isolate.command(cmd, path), stdin=subprocess.DEVNULL,
                                  cwd=path, env=env, timeout=20, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            sys.stdout.buffer.write(done.stdout[:8000])
            return done.returncode
        except subprocess.TimeoutExpired:
            return 124


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else "brief"
    if op == "brief":
        log("brief", "-")
        print("Solve six independent programming tasks in this order:", " ".join(ORDER))
        print("Use this same launcher for EVERY operation. No other commands or tools. Never list or inspect the launcher.")
        print("Examples (replace NN with a two-digit task number):")
        print(RUN, "show NN          # brief + current editable file")
        print(RUN, "files NN         # read supporting files, e.g. smoke tests")
        print(RUN, "write NN <<'END' # replace exactly the editable file with stdin")
        print("...complete replacement source code only...\nEND")
        print(RUN, "smoke NN         # run the supplied examples without network")
        print("Use the shell tool only to run the exact launcher forms. No other editing tools or shell commands.\nYou can show multiple numbers together. Run each smoke test. Do all six even if one fails.")
        print("The launcher replaces any file/shell instructions in the briefs. Finish with a short summary.")
        return
    ids = sys.argv[2:]
    if not ids or any(n not in ORDER for n in ids):
        sys.exit("Use the numbers from brief")
    if op == "write" and len(ids) == 1:
        key = ids[0]
        code = sys.stdin.buffer.read(1000001)
        if not code.strip() or len(code) > 1000000:
            sys.exit("Empty or too large")
        dst = ROOT / key / EDIT[key]
        read(dst)
        dst.write_bytes(code)
        log(op, key, code)
        print("Saved", key, EDIT[key])
        return
    rc = 0
    for key in ids:
        src = ROOT / key
        dst = src / EDIT[key]
        log(op, key, read(dst))
        if op == "smoke":
            print("Smoke", key, flush=True)
            rc = smoke(key) or rc
        elif op in ("show","files"):
            inputs = [src / "task.md",dst]
            files = inputs if op == "show" else sorted(set(src.iterdir()) - set(inputs))
            for p in files:
                print("-----", key, p.name, "-----")
                print(read(p).decode())
        else:
            sys.exit("Use brief, show, files, write or smoke")
    return rc


if __name__ == "__main__":
    sys.exit(main())
