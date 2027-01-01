"""Opt-in line evidence for one trusted unittest and one source file."""
import difflib
import dis
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest


def trace_one(target, name, output):
    """Child process. Keep test output separate from the parent's JSON."""
    sys.path.insert(0, os.getcwd())
    suite = unittest.defaultTestLoader.loadTestsFromName(name)
    if suite.countTestCases() != 1:
        raise ValueError("Select exactly one unittest method")
    hits = set()
    target = os.path.normcase(os.path.realpath(target))

    def line(frame, event, arg):
        if event == "line":
            hits.add(frame.f_lineno)
        return line

    def trace(frame, event, arg):
        if event != "call":
            return None
        path = frame.f_code.co_filename
        if not path.startswith("<") and os.path.normcase(os.path.realpath(path)) == target:
            return line
        return None

    class Result(unittest.TextTestResult):
        def startTest(self, test):
            super().startTest(test)
            sys.settrace(trace)

        def stopTest(self, test):
            sys.settrace(None)
            super().stopTest(test)

    result = unittest.TextTestRunner(resultclass=Result).run(suite)
    if (result.testsRun != 1 or not result.wasSuccessful() or result.skipped
            or result.expectedFailures):
        raise ValueError("A single passing, non-skipped test is required")
    Path(output).write_text(json.dumps(sorted(hits)), encoding="utf-8")


def executable(code):
    lines = {n for _, n in dis.findlinestarts(code) if n}
    for item in code.co_consts:
        if isinstance(item, types.CodeType):
            lines.update(executable(item))
    return lines


def compare(old, current, possible):
    """Only align equal blocks exactly. Replacements are review candidates."""
    lost, missed, removed = [], [], []
    prior, now = set(old["hits"]), set(current["hits"])
    matcher = difflib.SequenceMatcher(None, old["lines"], current["lines"], autojunk=False)
    for op, a, b, c, d in matcher.get_opcodes():
        if op == "equal":
            lost.extend(i + c - a for i in range(a + 1, b + 1)
                        if i in prior and i + c - a not in now)
        else:
            missed.extend(i for i in range(c + 1, d + 1) if i in possible and i not in now)
            if op == "delete":
                removed.extend(i for i in range(a + 1, b + 1) if i in prior)
    return dict(lost=lost, changed_unhit=missed, deleted_previous=removed)


def validate(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Invalid coverage baseline")
    lines, hits = data.get("lines"), data.get("hits")
    if (not isinstance(lines, list) or not isinstance(hits, list) or not hits
            or not all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in lines)
            or not all(type(i) is int and 1 <= i <= len(lines) for i in hits)):
        raise ValueError("Invalid coverage evidence")


def inspect_run(options, directory, snapshot, write_json):
    path = Path(options.file)
    if path.is_absolute() or ".." in path.parts or path.suffix != ".py":
        raise ValueError("Use a repository-relative Python path")
    before = snapshot()
    if path.as_posix() not in before:
        raise ValueError("Source file must be in the Git worktree snapshot")
    key = json.dumps([options.test, path.as_posix(), sys.version_info[:2]])
    record = directory / ("coverage-" + hashlib.sha256(key.encode()).hexdigest() + ".json")
    lock_names = {"uv.lock", "poetry.lock", "Pipfile.lock", "pdm.lock", "pylock.toml",
                  "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb"}
    locks = {p: digest for p, digest in before.items() if Path(p).name in lock_names}
    old = None
    if not options.record:
        if not record.exists():
            raise ValueError("No reference for this test and file. Start with --record")
        old = json.loads(record.read_text(encoding="utf-8"))
        validate(old)
        if old.get("locks") != locks:
            raise ValueError("Lockfile evidence missing or changed. Review dependencies and run --record again")
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != before[path.as_posix()]:
        raise ValueError("Source changed before tracing")
    possible = executable(compile(source, str(path), "exec"))
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "hits.json"
        script = ("import sys; sys.path.insert(0,sys.argv[1]); "
                  "from suitedrift_coverage import trace_one; trace_one(*sys.argv[2:])")
        child = subprocess.run([sys.executable, "-I", "-B", "-X", f"pycache_prefix={tmp}", "-c", script,
                                str(Path(__file__).resolve().parent), str(path),
                                options.test, str(output)], stdout=sys.stderr)
        if child.returncode or not output.is_file():
            raise ValueError("Test failed, skipped or did not produce a trace")
        hits = json.loads(output.read_text(encoding="utf-8"))
    if snapshot() != before:
        raise ValueError("Worktree changed during tracing")
    normalized = source.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    lines = [hashlib.sha256(s).hexdigest() for s in normalized.split(b"\n")]
    current = dict(version=1, lines=lines, hits=hits, locks=locks)
    if options.record:
        if not hits:
            raise ValueError("Test never reached this file. No reference saved")
        validate(current)
        write_json(record, current)
        return dict(status="RECORDED", executed=hits)
    diff = compare(old, current, possible)
    return dict(status="DRIFT" if not hits or any(diff.values()) else "STABLE", executed=hits, **diff)


def report_coverage(options, directory, snapshot, write_json):
    try:
        result = inspect_run(options, directory, snapshot, write_json)
    except (ValueError, OSError, SyntaxError, subprocess.SubprocessError, RecursionError) as error:
        print(f"Cannot verify coverage: {error}", file=sys.stderr)
        result = dict(status="UNKNOWN")
    if options.json:
        print(json.dumps(result))
    else:
        print(result["status"])
        for key, values in result.items():
            if key != "status" and values:
                print(key, ", ".join(map(str, values)))
    return {"DRIFT": 1, "UNKNOWN": 2}.get(result["status"], 0)
