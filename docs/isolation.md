# Offline isolation for grading

`scripts/isolate.py` confines one grading command to its temporary directory and the language runtime. It narrows what a submission can reach. It is not a virtual machine and does not make hostile code safe. For code you have real reason to distrust, use a disposable VM as well.

```sh
python3 scripts/battle.py --isolate grade BB-013 /path/to/workspace
python3 -m unittest discover -s tests -p test_isolate.py
```

## Interface

```python
isolate.command(cmd: list[str], root: Path) -> list[str]
```

Pass the returned list to `Popen` in place of `cmd`, with the same `cwd=root`, environment and streams. Call it after all files are in `root`.

- `cmd[0]` must be an absolute path to the running Python or to a `node` binary. A virtual environment is replaced by its base interpreter.
- `root` must be a fresh directory owned by the current user, holding only plain files and directories. Symlinks and hard links are refused. So is any root that contains the home directory, this repository or the runtime.
- Any problem raises `isolate.Unavailable`, a subclass of `OSError`. The original command is never returned.

The first use of each runtime in a process runs a short probe inside the sandbox. It must be able to use its own directory and must fail to read, append to or create a synthetic file outside it. The Python probe also checks the network and, on macOS, the parent's process information. If the probe does not behave exactly that way, `command` raises.

## What is allowed

| | macOS (`sandbox-exec`) | Linux (`bwrap`) |
|---|---|---|
| Read and write | `root` | `root`, private `/dev/shm` |
| Read only | The runtime executable, the shared libraries it links to, the Python standard library, system libraries and frameworks, time zones. Node also gets its `openssl.cnf`. | The runtime executable, the Python standard library, `/usr/lib*`, `/lib*`, time zones |
| Execute | The runtime only, so a judge can start Python children. No shell. | Any executable visible above |
| Network | None, loopback and Unix sockets included | Empty network namespace |
| Other processes | No signals, no arguments or environment, no Mach services | Separate PID and IPC namespaces |

`site-packages` is hidden, so submissions see the standard library only. If the runtime itself is installed under the home directory, as with nvm or uv, only its own files are readable there.

## Test status

The macOS backend was tested on macOS 27.2.1, arm64, on 2026-12-25 with Homebrew Python 3.14.5, python.org 3.12.7 and uv 3.12.11, and with Node.js 22.22.3 and Homebrew 26.3.1. The fixture, near-miss and reference results of BB-013 to BB-018 match the recorded ones under isolation. Each negative probe is also run without the sandbox to show that it would otherwise succeed.

**The Linux backend has never been run.** Only its argument list is tested. The enforcement tests skip on Linux if the sandbox cannot start, so check for skips before relying on it. Other platforms are refused.

## Limits

- **Inherited descriptors stay usable.** The policy applies when a path is opened. A file, socket or terminal already open in the parent and passed on can be used whatever its path. Keep `close_fds=True`, the `Popen` default, and pass only stdin, stdout and stderr that are safe to share.
- **The environment is passed through unchanged.** The caller must build a clean one, as `battle.run` does.
- **No resource limits.** CPU, memory, disk and process count are not capped. The caller's timeout is the only bound.
- **Detached children can outlive the run on macOS.** A child that calls `setsid` escapes `killpg`. It stays confined, but keeps running, can write in `root` if that still exists, and can write to a stdout it still holds. On Linux the PID namespace is meant to end with the run.
- **Everything in `root` is readable and writable,** including the task's own runner. For BB-016 that includes `judge.py`. Isolation protects the machine, not the integrity of the verdict.
- **Some host facts remain visible:** host name, OS version, hardware details, names in `/` on macOS, and metadata of the parent directories of allowed paths. Those paths can contain the user name.
- **The kernel, system libraries and runtime are trusted.** A flaw in any of them can defeat the sandbox. There is no seccomp filter on Linux.
- **`sandbox-exec` is deprecated and its profile language is undocumented.** Apple can change it. `(deny default)` alone does not cover process information, for example, so the profile denies that separately. The probe catches some regressions, not all. Rerun the tests after an OS update.
- **It cannot be nested** inside another macOS sandbox. In that case `command` raises.
- POSIX semaphores and shared memory are denied on macOS, so `multiprocessing` locks and pools fail there.
