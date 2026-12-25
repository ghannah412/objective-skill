#!/usr/bin/env python3
"""Keeps approved /objective runs going unattended, within a time and spending limit.

A Windows scheduled task calls `tick` every 15 minutes. Each tick starts one worker session at a time for runs that
the user enabled, waits for it, and shows a desktop alert when a run finishes or needs them.

  runner.py enable <punchlist.md> --project <root> --hours N --usd N    the user's yes to an unattended run
  runner.py pause <slug>                       stop the worker and hold the run
  runner.py continue <slug> [--hours N] [--usd N]    carry on, with any extra time or money added
  runner.py status
  runner.py tick
  runner.py install-task | remove-task | test-alert
"""
import argparse
import contextlib
import ctypes
import hashlib
import json
import msvcrt
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

from contract_sha import contract_sha

RUNS = Path.home() / ".claude" / "objective-runs"
CLAUDE = [str(Path.home() / ".local" / "bin" / "claude.exe")]
TASK = "Objective runner"
SESSION_HOURS = 6
MIN_SESSION_USD = 1.0
MAX_IDLE = 3
POLL_SECONDS = 5
WORKER_ENV = "OBJECTIVE_WORKER"
USAGE_LIMIT = re.compile(r"(hit|reached) (your|the) .{0,40}limit|usage limit", re.I)

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def now():
    return datetime.now().replace(microsecond=0)


def run_file(slug):
    return RUNS / f"{slug}.json"


def load(slug):
    for attempt in range(20):
        try:
            return json.loads(run_file(slug).read_text(encoding="utf-8"))
        except PermissionError:  # Windows refuses a read during another process's os.replace
            if attempt == 19:
                raise
            time.sleep(0.05)


def save(run):
    RUNS.mkdir(parents=True, exist_ok=True)
    temp = RUNS / f"{run['slug']}.{os.getpid()}.tmp"
    temp.write_text(json.dumps(run, indent=1), encoding="utf-8")
    for attempt in range(20):
        try:
            os.replace(temp, run_file(run["slug"]))
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def update(slug, **changes):
    run = {**load(slug), **changes}
    save(run)
    return run


def field(text, name):
    found = re.search(rf"^{name}:[ \t]*(.*)$", text, re.M)
    return found[1].strip() if found else ""


def progress_file(run):
    return Path(run["punchlist"]).parent / "progress.md"


def progress_state(run):
    path = progress_file(run)
    return field(path.read_text(encoding="utf-8"), "State") if path.exists() else ""


def progress_digest(run):
    path = progress_file(run)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def contract_problem(punchlist, expected=None):
    if not punchlist.exists():
        return f"punch list is missing: {punchlist}"
    text = punchlist.read_text(encoding="utf-8")
    stamped, actual = field(text, "Contract-SHA256"), contract_sha(punchlist)
    if not actual or stamped != actual or (expected and actual != expected):
        return "the contract is not the one that was approved"
    if field(text, "Status") in ("", "awaiting-approval"):
        return "the contract is not approved"
    return None


def reason_to_stop(run):
    problem = contract_problem(Path(run["punchlist"]), run["sha"])
    if problem:
        return problem
    if not Path(run["project"]).is_dir():
        return f"project folder is missing: {run['project']}"
    state = progress_state(run)
    if state.startswith("finished"):
        return state
    if state != "working":
        return state or "progress.md is missing or has no State line"
    if now() >= datetime.fromisoformat(run["deadline"]):
        return f"time limit reached ({run['deadline']})"
    if run["max_usd"] - run["spent_usd"] < MIN_SESSION_USD:
        return f"spending limit reached (${run['spent_usd']:.2f} of ${run['max_usd']:.2f})"
    if run["idle"] >= MAX_IDLE:
        return f"no progress in {run['idle']} sessions in a row: {run['last_result']}"
    return None


def log(line):
    RUNS.mkdir(parents=True, exist_ok=True)
    with (RUNS / "runner.log").open("a", encoding="utf-8") as f:
        f.write(f"{now()} {line}\n")


TOAST = r"""
[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime]
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast scenario="reminder"><visual><binding template="ToastGeneric"><text/><text/></binding></visual><actions><action content="OK" arguments="ok" activationType="system"/></actions></toast>')
$texts = $xml.GetElementsByTagName('text')
$texts.Item(0).InnerText = $env:ALERT_TITLE
$texts.Item(1).InnerText = $env:ALERT_BODY
$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show((New-Object Windows.UI.Notifications.ToastNotification $xml))
"""


def alert(title, body):
    log(f"ALERT {title}: {body}")
    try:
        shown = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", TOAST],
            env={**os.environ, "ALERT_TITLE": title, "ALERT_BODY": body[:300]},
            capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        if shown.returncode or shown.stderr.strip():
            log(f"alert was not shown: {shown.stderr.strip()[:300]}")
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"alert was not shown: {e}")


def stop_run(slug, reason):
    update(slug, enabled=False, stopped=reason)
    done = reason.startswith("finished")
    alert(f"Objective {slug} {'finished' if done else 'needs you'}", reason)


def process_created(pid):
    """Creation time of a running process, or None. With the pid it identifies one process, since Windows reuses pids."""
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        times = [wintypes.FILETIME() for _ in range(4)]
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        if code.value != 259 or not kernel32.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        return (times[0].dwHighDateTime << 32) + times[0].dwLowDateTime
    finally:
        kernel32.CloseHandle(handle)


def worker_alive(run):
    worker = run.get("worker")
    return bool(worker) and process_created(worker["pid"]) == worker["created"]


def kill_worker(run):
    if worker_alive(run):
        subprocess.run(["taskkill", "/PID", str(run["worker"]["pid"]), "/T", "/F"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def read_result(path):
    result = None
    for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
        with contextlib.suppress(json.JSONDecodeError):
            event = json.loads(line)
            if isinstance(event, dict) and event.get("type") == "result":
                result = event
    return result


def worker_command(run, until, usd):
    prompt = (f"/objective --resume {run['slug']} --auto\n\nPunch list: {run['punchlist']}\n"
              f"This session is stopped at {until} or after ${usd:.2f}, whichever comes first.")
    return CLAUDE + ["-p", prompt, "--model", "opus", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto",
                     "--permission-prompts", "none", "--strict-mcp-config", "--max-budget-usd", f"{usd:.2f}"]


def work(run):
    slug = run["slug"]
    until = min(now() + timedelta(hours=SESSION_HOURS), datetime.fromisoformat(run["deadline"]))
    left = run["max_usd"] - run["spent_usd"]
    usd = min(left, max(run["max_usd"] / 4, MIN_SESSION_USD))
    before = progress_digest(run)
    # A worker that is killed never reports its cost, so its whole allowance is charged first and corrected afterwards.
    spent_before = run["spent_usd"]
    update(slug, spent_usd=spent_before + usd, last_run=str(now()), sessions=run["sessions"] + 1)
    out = RUNS / "logs" / f"{slug}-{now():%Y%m%d-%H%M%S}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env[WORKER_ENV] = slug
    log(f"{slug}: session {run['sessions'] + 1} starts, until {until}, up to ${usd:.2f}")
    with out.open("wb") as f:
        p = subprocess.Popen(worker_command(run, until, usd), cwd=run["project"], env=env, stdin=subprocess.DEVNULL,
                             stdout=f, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        run = update(slug, worker={"pid": p.pid, "created": process_created(p.pid), "until": str(until)})
        killed = None
        while p.poll() is None:
            if now() >= until:
                killed = "stopped at the session's time limit"
            elif not load(slug)["enabled"]:
                killed = "paused"
            if killed:
                kill_worker(run)
                p.wait(60)
                break
            time.sleep(POLL_SECONDS)
    result = read_result(out)
    cost = result["total_cost_usd"] if result and "total_cost_usd" in result else usd
    said = killed or (str(result.get("result") or result.get("subtype")) if result
                      else out.read_text(encoding="utf-8", errors="replace")[-300:] or "no output")
    run = load(slug)
    moved = progress_digest(run) != before
    limited = bool(result and result.get("is_error") and USAGE_LIMIT.search(said))
    idle = 0 if moved else run["idle"] + (0 if limited or killed == "paused" else 1)
    log(f"{slug}: session ended, ${cost:.2f}{'' if result else ' (assumed)'}, "
        f"{'progress' if moved else 'usage limit' if limited else 'no progress'}: {said[:200]!r}")
    return update(slug, worker=None, spent_usd=spent_before + cost, idle=idle, last_result=said[:300])


@contextlib.contextmanager
def only_one():
    """Yields False when another tick is running. Windows drops the lock if that process dies."""
    RUNS.mkdir(parents=True, exist_ok=True)
    with (RUNS / "runner.lock").open("a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def all_runs():
    return [load(p.stem) for p in RUNS.glob("*.json")]


def tick():
    with only_one() as mine:
        if not mine:
            return
        runs = all_runs()
        for run in runs:
            if worker_alive(run):  # left behind by a runner that died
                if run["enabled"] and now() < datetime.fromisoformat(run["worker"]["until"]):
                    return
                kill_worker(run)
        kernel32.SetThreadExecutionState(0x80000001)  # no sleep while this process works
        for slug in [r["slug"] for r in sorted(runs, key=lambda r: r["last_run"])]:
            run = load(slug)
            if not run["enabled"]:
                continue
            try:
                reason = reason_to_stop(run)
                if not reason:
                    run = work(run)
                    reason = run["enabled"] and reason_to_stop(run)
            except Exception as e:
                reason = f"the runner failed: {type(e).__name__}: {e}"
            if reason:
                stop_run(slug, reason)


def enable(a):
    punchlist, project = Path(a.punchlist).resolve(), Path(a.project).resolve()
    slug = punchlist.parent.name
    problem = contract_problem(punchlist)
    if problem:
        sys.exit(f"Not enabled: {problem}")
    if a.hours <= 0 or a.usd < MIN_SESSION_USD:
        sys.exit(f"Not enabled: --hours must be above 0 and --usd at least {MIN_SESSION_USD:g}")
    if not project.is_dir():
        sys.exit(f"Not enabled: no such folder {project}")
    if run_file(slug).exists() and (load(slug)["enabled"] or worker_alive(load(slug))):
        sys.exit(f"Not enabled: a run named {slug} is already going ({load(slug)['punchlist']})")
    run = dict(slug=slug, punchlist=str(punchlist), project=str(project), sha=contract_sha(punchlist), enabled=True,
               stopped="", deadline=str(now() + timedelta(hours=a.hours)), max_usd=a.usd, spent_usd=0.0, idle=0,
               sessions=0, worker=None, last_run="", last_result="")
    if progress_state(run) != "working":
        sys.exit("Not enabled: progress.md beside the punch list must say 'State: working'")
    save(run)
    print(f"{slug} enabled until {run['deadline']}, up to ${a.usd:.2f}")


def pause(slug):
    run = update(slug, enabled=False, stopped="paused by the user")
    kill_worker(run)
    for _ in range(60):
        if not worker_alive(load(slug)):
            print(f"{slug} paused, no worker running")
            return
        time.sleep(0.5)
    sys.exit(f"{slug} is held, but its worker is still running")


def carry_on(a):
    run = load(a.slug)
    if worker_alive(run):
        sys.exit("Not continued: its worker is still running")
    if a.hours:
        run["deadline"] = str(max(now(), datetime.fromisoformat(run["deadline"])) + timedelta(hours=a.hours))
    run.update(enabled=True, stopped="", idle=0, max_usd=run["max_usd"] + a.usd)
    problem = reason_to_stop(run)
    if problem:
        sys.exit(f"Not continued: {problem}")
    save(run)
    print(f"{a.slug} continues until {run['deadline']}, ${run['spent_usd']:.2f} of ${run['max_usd']:.2f} used")


def status():
    for run in all_runs():
        doing = "working now" if worker_alive(run) else "waiting for the next tick" if run["enabled"] else run["stopped"]
        print(f"{run['slug']}: {doing} | {run['sessions']} sessions | ${run['spent_usd']:.2f} of ${run['max_usd']:.2f}"
              f" | until {run['deadline']} | {run['punchlist']}")


def powershell(script):
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                           "$ErrorActionPreference='Stop'\n" + script], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr.strip())


def install_task():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        sys.exit(f"No pythonw.exe beside {sys.executable}")
    powershell(f"""
$action = New-ScheduledTaskAction -Execute '{pythonw}' -Argument '"{Path(__file__).resolve()}" tick'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName '{TASK}' -Action $action -Trigger $trigger -Settings $settings -Force `
  -Description 'Resumes approved, unfinished /objective runs within their limits' | Out-Null""")
    print(f"Task '{TASK}' runs every 15 minutes while the user is signed in to Windows")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="do", required=True)
    e = sub.add_parser("enable")
    e.add_argument("punchlist")
    e.add_argument("--project", required=True)
    e.add_argument("--hours", type=float, required=True)
    e.add_argument("--usd", type=float, required=True)
    sub.add_parser("pause").add_argument("slug")
    c = sub.add_parser("continue")
    c.add_argument("slug")
    c.add_argument("--hours", type=float, default=0)
    c.add_argument("--usd", type=float, default=0)
    for name in ("status", "tick", "install-task", "remove-task", "test-alert"):
        sub.add_parser(name)
    a = parser.parse_args()
    if os.environ.get(WORKER_ENV) and a.do != "status":
        sys.exit("A worker session may not change its own run. Set State to needs-user instead.")
    if getattr(a, "slug", None) and not run_file(a.slug).exists():
        sys.exit(f"No unattended run named {a.slug}")
    if a.do == "enable":
        enable(a)
    elif a.do == "pause":
        pause(a.slug)
    elif a.do == "continue":
        carry_on(a)
    elif a.do == "status":
        status()
    elif a.do == "tick":
        tick()
    elif a.do == "install-task":
        install_task()
    elif a.do == "remove-task":
        powershell(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false")
        print(f"Task '{TASK}' removed")
    else:
        alert("Objective runner", "This is a test alert.")


if __name__ == "__main__":
    main()
