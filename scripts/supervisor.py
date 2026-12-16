#!/usr/bin/env python3
"""Run one dev child and guarantee the whole subtree dies with the runner.

Usage: supervisor.py <parent-pid> -- <command> [args...]

Why this exists: on Windows, `npm run` spawns its script shell detached
from the console (CREATE_NO_WINDOW), so a terminal Ctrl+C may kill the
npm/dev-runner layer without any signal ever reaching scripts/dev.mjs.
Uvicorn/Vite then survive as orphans holding ports 8000/5173. This
supervisor closes that hole: it polls the parent pid (Windows) and uses
PR_SET_PDEATHSIG (Linux), and kills the child's whole tree as soon as
the parent is gone — no matter how the parent died. It also forwards
termination signals it receives to the child tree, and kills the child
tree if the supervisor itself exits for any reason.

Set LIFEOS_SUPERVISOR_DEBUG_LOG to a file path to log lifecycle events
there (the child's stdout pipe is useless for this once the parent is
gone — it is already broken by then).
"""

import ctypes
import os
import signal
import subprocess
import sys
import time
import traceback

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")

_win_handle = None
_win_handle_tried = False


def debug(msg: str) -> None:
    log_path = os.environ.get("LIFEOS_SUPERVISOR_DEBUG_LOG")
    if not log_path:
        return
    try:
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} pid={os.getpid()} {msg}\n")
    except OSError:
        pass


def parent_alive(pid: int) -> bool:
    global _win_handle, _win_handle_tried
    try:
        if IS_WINDOWS:
            if not _win_handle_tried:
                _win_handle_tried = True
                kernel32 = ctypes.windll.kernel32
                # PROCESS_QUERY_LIMITED_INFORMATION
                _win_handle = kernel32.OpenProcess(0x1000, False, pid) or None
                debug(f"OpenProcess({pid}) -> {_win_handle}")
            if _win_handle is None:
                return True  # cannot verify; assume alive
            kernel32 = ctypes.windll.kernel32
            code = ctypes.c_ulong(0)
            if not kernel32.GetExitCodeProcess(_win_handle, ctypes.byref(code)):
                debug("GetExitCodeProcess failed")
                return True
            return code.value == 259  # STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        debug("parent_alive exception:\n" + traceback.format_exc())
        return False  # fail safe: treat unverifiable parent as gone


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        debug(f"kill_tree({proc.pid}): already exited {proc.returncode}")
        return
    debug(f"kill_tree({proc.pid}) start")
    if IS_WINDOWS:
        try:
            res = subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, text=True, timeout=30,
            )
            debug(f"kill_tree({proc.pid}): taskkill rc={res.returncode} "
                  f"out={res.stdout.strip()!r} err={res.stderr.strip()!r}")
        except Exception:
            debug(f"kill_tree({proc.pid}) exception:\n" + traceback.format_exc())
        return
    # Child was started in its own session; signal the whole group.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def main() -> int:
    if len(sys.argv) < 4 or sys.argv[2] != "--":
        print("usage: supervisor.py <parent-pid> -- <command> [args...]",
              file=sys.stderr)
        return 2
    parent_pid = int(sys.argv[1])
    cmd = sys.argv[3:]
    debug(f"start parent={parent_pid} cmd={cmd!r}")

    if IS_LINUX:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        # PR_SET_PDEATHSIG: kernel sends SIGTERM when the parent dies.
        libc.prctl(1, int(signal.SIGTERM))
        if os.getppid() != parent_pid:
            return 143  # parent already gone before we even started

    proc = subprocess.Popen(
        cmd,
        stdin=None,  # inherit (Vite reads keys from the terminal)
        start_new_session=IS_LINUX,
    )
    debug(f"child pid={proc.pid}")

    def on_signal(signum, _frame):
        debug(f"signal {signum} received")
        kill_tree(proc)
        sys.exit(128 + signum)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    try:
        while True:
            code = proc.poll()
            if code is not None:
                debug(f"child exited {code}")
                return code if code >= 0 else 128 - code
            if not parent_alive(parent_pid):
                debug("parent gone, killing child tree")
                # Kill first, then print: with the parent gone our stdout
                # pipe is broken and printing would raise BrokenPipeError
                # before the child tree is stopped.
                kill_tree(proc)
                try:
                    print("supervisor: parent runner gone, stopping child",
                          file=sys.stderr, flush=True)
                except OSError:
                    pass
                return 143
            time.sleep(0.25)
    except SystemExit:
        raise
    except BaseException:
        debug("loop exception:\n" + traceback.format_exc())
        kill_tree(proc)
        return 1
    finally:
        # Whatever path brought us here, a still-running child must not
        # outlive its supervisor.
        if proc.poll() is None:
            debug("finally: child still running, killing tree")
            kill_tree(proc)


if __name__ == "__main__":
    sys.exit(main())
