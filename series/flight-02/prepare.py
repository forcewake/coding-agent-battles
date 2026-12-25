"""Prepare one macOS pilot session. Only starter files, launcher and OS policy enter it."""
import argparse
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
import battle
from hard import TASKS


def prepare(dest, rep):
    design = json.loads((HERE / "design.json").read_text())
    order = design["orders"][rep - 1]
    if dest.resolve().is_relative_to(REPO):
        raise SystemExit("Use a new folder outside the verifier checkout")
    for number in order:
        battle.frozen(TASKS["BB-0" + number])
    dest.mkdir()
    for number in order:
        battle.prepare(TASKS["BB-0" + number], dest / number)
    (dest / "order").write_text(" ".join(order))
    shutil.copyfile(REPO / "scripts/isolate.py", dest / "isolate.py")
    shutil.copyfile(HERE / "launcher.py", dest / "launcher.py")
    (dest / "local").write_text("""#!/bin/sh
set -eu
exec /usr/bin/env -i PATH=/opt/homebrew/opt/node@22/bin:/usr/local/bin:/usr/bin:/bin LANG=en_US.UTF-8 TZ=UTC /usr/local/bin/python3 -IB "${0%/*}/launcher.py" "$@"
""")
    (dest / "local").chmod(0o755)
    for name in ("order", "launcher.py", "isolate.py"):
        (dest / name).chmod(0o444)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rep", type=int, choices=[1, 2, 3])
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    prepare(args.dest, args.rep)
