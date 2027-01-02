"""Local test handoff for a single Git worktree."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


def git(*args):
    return subprocess.check_output(["git", *args])


def snapshot():
    files = {}
    paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for raw in paths.split(b"\0"):
        if not raw:
            continue
        path = Path(os.fsdecode(raw))
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("Unsupported link, special file or nested repository")
        with path.open("rb") as stream:
            files[path.as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def write_json(record, data):
    temp = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=record.parent, delete=False
    )
    try:
        with temp:
            json.dump(data, temp)
        os.replace(temp.name, record)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def load_record(record):
    data = json.loads(record.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) - {"runtime", "commit"} != {"version", "files", "command", "recorded_at"}:
        raise ValueError("Invalid record format")
    if "runtime" in data and (not isinstance(data["runtime"], str) or not re.fullmatch("[a-f0-9]{64}", data["runtime"])):
        raise ValueError("Invalid runtime")
    if "commit" in data and (not isinstance(data["commit"], str) or not re.fullmatch("(?:[a-f0-9]{40}|[a-f0-9]{64})", data["commit"])):
        raise ValueError("Invalid commit")
    files, command, stamp = data["files"], data["command"], data["recorded_at"]
    if (
        type(data["version"]) is not int or data["version"] != 1
        or not isinstance(files, dict)
        or not isinstance(command, str) or not command or command != Path(command).name
        or not isinstance(stamp, str)
        or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp)
    ):
        raise ValueError("Invalid record metadata")
    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    for key, digest in files.items():
        if not key or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid file fingerprint")
    return data


def runtime_id():
    parts = [sys.implementation.name, sys.version, sys.executable, sys.base_prefix,
             sys.platform, os.name, sys.maxsize]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def clean_head():
    if git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"):
        return None
    try:
        return git("rev-parse", "--verify", "HEAD").strip().decode("ascii")
    except subprocess.CalledProcessError:
        return None


def context_reasons(data):
    reasons = []
    if "runtime" in data and data["runtime"] != runtime_id():
        reasons.append("Python runtime changed. Run the full suite.")
    if "commit" in data:
        try:
            if data["commit"] != clean_head():
                reasons.append("Strict check requires the original clean commit.")
        except (OSError, subprocess.CalledProcessError):
            reasons.append("Cannot verify the recorded commit.")
    return reasons


def report(status, changed, data, as_json):
    if as_json:
        print(json.dumps({
            "status": status,
            "changed": changed,
            "recorded_at": data.get("recorded_at"),
            "command": data.get("command"),
            **({"reasons": data["reasons"]} if data.get("reasons") else {}),
        }))
    elif status == "UNKNOWN":
        print("UNKNOWN: run tests first")
    elif data.get("reasons"):
        print("STALE", json.dumps(changed), *data["reasons"])
    elif changed:
        print("STALE " + json.dumps(changed))
    else:
        print("MATCH: last successful run")
    return {"MATCH": 0, "STALE": 1, "UNKNOWN": 2}[status]


def acquire_lock(stream):
    """Lock the same inode until close. Never unlink the lock file."""
    if os.name == "nt":
        import msvcrt
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def parse_args(args):
    parser = argparse.ArgumentParser(prog="suitedrift", allow_abbrev=False,
        description="Check which test results still match your Git worktree.")
    parser.add_argument("--version", action="version", version="%(prog)s 0.9.0b5")
    actions = parser.add_subparsers(dest="action", required=True)
    dashboard = actions.add_parser("dashboard", allow_abbrev=False, help="Compare every suite in one scan")
    dashboard.add_argument("--json", action="store_true")
    dashboard.set_defaults(suite="default")
    coverage = actions.add_parser("coverage", allow_abbrev=False, help="Trace one trusted Python unittest")
    coverage.add_argument("--test", required=True, help="Dotted unittest method name")
    coverage.add_argument("--file", required=True, help="Repository-relative Python source")
    coverage.add_argument("--record", action="store_true", help="Replace the reference after a passing run")
    coverage.add_argument("--json", action="store_true")
    coverage.set_defaults(suite="default")
    descriptions = {"run": "Record a trusted command from the repository root",
                    "check": "Compare files with the last passing run",
                    "history": "List up to 20 recent results",
                    "suggest": "Prioritize Python, JavaScript and TypeScript tests"}
    for name, description in descriptions.items():
        sub = actions.add_parser(name, allow_abbrev=False, help=description, description=description)
        sub.add_argument("--suite", default="default", help="Baseline name (default: default)")
        if name == "run":
            sub.add_argument("--strict", action="store_true", help="Require a clean Git commit before and after the run")
            sub.add_argument("--python-suite", choices=["unittest", "pytest"],
                             help="Run a module with this Python and an isolated bytecode cache")
            sub.add_argument("command", nargs=argparse.REMAINDER)
        else:
            sub.add_argument("--json", action="store_true")
    options = parser.parse_args(args)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", options.suite):
        parser.error("Invalid suite name. Use 1-48 ASCII letters, digits, _ or -.")
    if options.action == "run":
        if options.command[:1] == ["--"]:
            options.command.pop(0)
        if options.python_suite:
            options.command = [sys.executable, "-B", "-m", options.python_suite, *options.command]
        if not options.command:
            parser.error("run requires a command")
    return options


def read_history(path):
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(entries, list):
        raise ValueError("Invalid history")
    for entry in entries[:20]:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"status", "command", "recorded_at", "exit_code"}
            or entry["status"] not in ("PASS", "FAIL", "CHANGED", "SCOPE_CHANGED")
            or type(entry["exit_code"]) is not int
            or not isinstance(entry["command"], str)
            or Path(entry["command"]).name != entry["command"]
            or not isinstance(entry["recorded_at"], str)
        ):
            raise ValueError("Invalid history entry")
        datetime.strptime(entry["recorded_at"], "%Y-%m-%dT%H:%M:%SZ")
    return entries[:20]


def show_history(path, options):
    entries = read_history(path)
    if options.json:
        print(json.dumps({"suite": options.suite, "history": entries}))
    else:
        print(f"Suite {options.suite}: {len(entries)} recent runs")
        for item in entries:
            print("{recorded_at}  {status:7}  {exit_code}  {command!a}".format(**item))
    return 0


def suite_record(directory, suite):
    suffix = "" if suite == "default" else "-" + suite.encode("ascii").hex()
    legacy = directory / f"relaycheck{suffix}.json"
    # A failed run removes the baseline but leaves its history and scope binding.
    if any(legacy.with_suffix(ext).exists() for ext in (".json", ".history.json", ".scope.json")):
        return legacy
    return directory / f"suitedrift{suffix}.json"


def suite_records(directory):
    names = {"default"}
    for path in directory.iterdir():
        match = re.fullmatch(
            r"(?:suitedrift|relaycheck)-((?:[0-9a-f]{2}){1,48})(?:\.(?:history|scope))?\.json",
            path.name,
        )
        if not match:
            continue
        raw = bytes.fromhex(match[1])
        if re.fullmatch(rb"[a-zA-Z0-9_-]+", raw) and raw != b"default":
            names.add(raw.decode("ascii"))
    return [(name, suite_record(directory, name)) for name in sorted(names)]


def changed_paths(old, new):
    return sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))


def dashboard_rows(directory):
    current = None
    for suite, record in suite_records(directory):
        try:
            history = read_history(record.with_suffix(".history.json"))
        except (ValueError, OSError, RecursionError):
            history = []
        latest = history[0] if history else {}
        row = dict(suite=suite, status="UNKNOWN", changed=[], last_result=latest.get("status"),
                   command=latest.get("command"), recorded_at=latest.get("recorded_at"))
        try:
            data = load_record(record)
        except (ValueError, OSError, RecursionError):
            yield row
            continue
        if current is None:
            current = snapshot()
        changed = changed_paths(data["files"], current)
        reasons = context_reasons(data)
        if reasons:
            row["reasons"] = reasons
        row.update(status="STALE" if changed or reasons else "MATCH", changed=changed,
                   command=data["command"], recorded_at=data["recorded_at"])
        yield row


def show_dashboard(directory, as_json):
    rows = list(dashboard_rows(directory))
    if as_json:
        print(json.dumps({"suites": rows}))
        return 0
    colors = {"MATCH": 32, "STALE": 33, "UNKNOWN": 90}
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.getenv("TERM") != "dumb"
    width = max(len(row["suite"]) for row in rows)
    summary = "  |  ".join(f"{sum(r['status'] == s for r in rows)} {s}" for s in colors)
    print(f"SuiteDrift  /  {summary}\n")
    header = f"{'SUITE':<{width}}  STATUS   LAST RUN       CHANGED  RECORDED (UTC)"
    print(header)
    print("-" * (len(header) + 2))
    for row in rows:
        status = row["status"]
        label = status.ljust(7)
        if color:
            label = f"\033[{colors[status]}m{label}\033[0m"
        count = "-" if status == "UNKNOWN" else str(len(row["changed"]))
        stamp = (row["recorded_at"] or "-")[:16].replace("T", " ")
        print(f"{row['suite']:<{width}}  {label}  {row['last_result'] or '-':<13}  {count:>7}  {stamp}")
    return 0


def recommend(files, changed):
    from fnmatch import fnmatchcase
    from suitedrift_config import read_config
    from suitedrift_select import recommend as python_tests
    from suitedrift_js import recommend as js_tests

    tests, reasons = {}, set()
    try:
        patterns = read_config()
    except ValueError:
        patterns = []
        reasons.add("Invalid suitedrift.toml. Check full_suite_on.")
    py, js = [], []
    for path in changed:
        if any(fnmatchcase(path, pattern) for pattern in patterns):
            reasons.add(f"Full suite required by suitedrift.toml: {path}")
        leaf = Path(path).name
        if leaf in {"uv.lock", "poetry.lock", "Pipfile.lock", "pdm.lock", "pylock.toml",
                    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb"}:
            reasons.add(f"Dependency lockfile changed: {path}")
            continue
        if leaf in {"conftest.py", "setup.py", "settings.py", "config.py", "fixtures.py"} or "fixtures" in Path(path).parts:
            reasons.add(f"Shared setup, configuration or fixture changed: {path}")
        if path.endswith(".py"):
            py.append(path)
        elif path.endswith((".js", ".jsx", ".ts", ".tsx", ".cjs", ".mjs", ".cts", ".mts")):
            js.append(path)
        else:
            reasons.add(f"Unsupported change: {path}")
    for analyzer, targets in ((python_tests, py), (js_tests, js)):
        if targets:
            advice = analyzer(files, targets)
            tests.update(advice["tests"])
            reasons.update(advice["reasons"])
            if advice["full_suite"] and not advice["reasons"]:
                reasons.add("Incomplete dependency information")
    from collections import Counter
    fanout = Counter(item for chain in tests.values() for item in set(chain))
    for path in changed:
        if fanout[path] >= 3:
            reasons.add(f"At least three suggested tests depend on: {path}")
    return dict(tests=dict(sorted(tests.items())), full_suite=bool(reasons), reasons=sorted(reasons))


def suggest(options, current=None, changed=None, reasons=None):

    result = dict(suite=options.suite, status="UNKNOWN", tests={}, full_suite=True,
                  reasons=["No usable baseline. Run the full suite."], changed=changed or [])
    if current is not None:
        if changed:
            result.update(recommend(current.keys(), changed))
            result["status"] = "STALE"
        else:
            result.update(status="MATCH", full_suite=False, reasons=[])
    if reasons:
        result.update(status="STALE", full_suite=True, reasons=result["reasons"] + reasons)
    if options.json:
        print(json.dumps(result))
    else:
        print(f"{options.suite}  {result['status']}")
        if result["full_suite"]:
            print("Run the full suite.")
        elif changed:
            print("Suggested tests to run first (advisory only)")
        else:
            print("No file changes since the recorded run.")
        for chain in result["tests"].values():
            print("  " + " -> ".join(ascii(path) for path in chain))
        for reason in result["reasons"]:
            print("  " + ascii(reason))
    return 0


def main(args):
    options = parse_args(args)
    checking = options.action == "check"
    try:
        os.chdir(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\r\n")))
        directory = os.fsdecode(git("rev-parse", "--absolute-git-dir").rstrip(b"\r\n"))
        with (Path(directory) / "relaycheck.lock").open("a+b") as lock:
            try:
                acquire_lock(lock)
            except OSError as error:
                print(f"SuiteDrift busy or lock unavailable: {error}", file=sys.stderr)
                if options.action == "suggest":
                    return suggest(options)
                if checking:
                    return report("UNKNOWN", [], {}, options.json)
                return 2
            if options.action == "coverage":
                from suitedrift_coverage import report_coverage
                return report_coverage(options, Path(directory), snapshot, write_json)
            if options.action == "dashboard":
                return show_dashboard(Path(directory), options.json)
            record = suite_record(Path(directory), options.suite)
            history = record.with_suffix(".history.json")
            if options.action == "history":
                return show_history(history, options)
            if options.action == "run":
                return run_command(record, history, options.command, options.strict, options.python_suite)
            data = load_record(record)
            current = snapshot()
            changed = changed_paths(data["files"], current)
            reasons = context_reasons(data)
            if options.action == "suggest":
                return suggest(options, current, changed, reasons)
            data["reasons"] = reasons
            return report("STALE" if changed or reasons else "MATCH", changed, data, options.json)
    except (ValueError, OSError, subprocess.CalledProcessError, RecursionError) as error:
        if options.action == "suggest":
            print(f"Cannot verify: {error}", file=sys.stderr)
            return suggest(options)
        if not checking:
            raise
        print(f"Cannot verify: {error}", file=sys.stderr)
        return report("UNKNOWN", [], {}, options.json)


def run_command(record, history, command, strict=False, python_suite=None):
    record.unlink(missing_ok=True)
    commit = clean_head() if strict else None
    if strict and not commit:
        print("Strict mode requires a clean commit. Nothing ran.", file=sys.stderr)
        return 2
    scope = record.with_suffix(".scope.json")
    fingerprint = hashlib.sha256(json.dumps(command, ensure_ascii=True).encode("ascii")).hexdigest()
    try:
        bound = json.loads(scope.read_text(encoding="ascii"))
    except FileNotFoundError:
        write_json(scope, fingerprint)
        bound = fingerprint
    if bound != fingerprint:
        print("Command differs from this suite. Nothing ran. Use another --suite name or rerun the original command.",
              file=sys.stderr)
        outcome, code = "SCOPE_CHANGED", 2
    else:
        before = snapshot()
        if python_suite:
            with tempfile.TemporaryDirectory() as cache:
                code = subprocess.run([command[0], "-X", f"pycache_prefix={cache}", *command[1:]]).returncode
        else:
            code = subprocess.run(command).returncode
        outcome = "FAIL" if code else "PASS"
        if not code and (snapshot() != before or (strict and clean_head() != commit)):
            print("Files changed during run. No result saved.")
            outcome, code = "CHANGED", 1
    metadata = {
        "command": Path(command[0]).name,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    entry = dict(metadata, status=outcome, exit_code=code)
    try:
        write_json(history, [entry, *read_history(history)[:19]])
    except (ValueError, OSError, RecursionError) as error:
        print(f"Could not update history: {error}", file=sys.stderr)
    if outcome == "PASS":
        evidence = dict(metadata, version=1, files=before)
        if strict:
            evidence["commit"] = commit
        if python_suite:
            evidence["runtime"] = runtime_id()
        write_json(record, evidence)
    return code


def cli():
    try:
        return main(sys.argv[1:])
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"Cannot verify: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(cli())
