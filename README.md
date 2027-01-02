![SuiteDrift](suitedrift.svg)

[![Test](https://github.com/youssef-ali-elfar/suitedrift/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/youssef-ali-elfar/suitedrift/actions/workflows/test.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![Beta](https://img.shields.io/badge/status-beta-6741D9)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/youssef-ali-elfar/suitedrift)

# SuiteDrift • What changed since your tests passed?

You run the tests. A coding agent edits `price.py`. The Git commit is the
same, but the passing result belongs to the earlier code.

SuiteDrift is an open-source CLI and VS Code extension for spotting stale test results in Git projects. It compares local file fingerprints and suggests Python, JavaScript and TypeScript tests to rerun first.

[Try in your browser](https://youssef-ali-elfar.github.io/suitedrift/#demo) · [Install for VS Code](https://marketplace.visualstudio.com/items?itemName=youssef-ali-elfar.suitedrift) · [First run guide](https://youssef-ali-elfar.github.io/suitedrift/#start)

[Watch the 30-second demo](https://youssef-ali-elfar.github.io/suitedrift/#video) · [Install Beta 4](#try-it) · [Codex & Claude Code](#optional-mcp-integration) · [MIT license](LICENSE)

[![Watch SuiteDrift identify a stale test result](docs/preview.png)](https://youssef-ali-elfar.github.io/suitedrift/#video)

## Run the demo

With Git and Python 3.11+, run this from a folder where you want a new checkout.
No package installation is needed.

```sh
git clone --depth 1 --branch v0.9.0b4 https://github.com/youssef-ali-elfar/suitedrift.git
cd suitedrift
python demo.py
```

The demo changes a price from 10 to 12 in a temporary repository.
Look for `unit  STALE` and the suggestion to rerun `test_price.py`.
The failing integration suite shows `UNKNOWN`. Your own project stays untouched.

[Quick start](#try-it) · [Dashboard](#see-every-suite-at-once) · [Test suggestions](#which-tests-should-i-run-first) · [GitHub Actions](#github-actions) · [MCP](#optional-mcp-integration)

| Last run | Current files | What to do |
| --- | --- | --- |
| Passed | `MATCH` | The files in scope still match. Check environment changes separately. |
| Passed | `STALE` | Inspect the edits and rerun tests. |
| Failed, missing or scope changed | `UNKNOWN` | Rerun the original suite command. |

## Try it

In your project's virtual environment, install the [Beta 4 wheel](https://github.com/youssef-ali-elfar/suitedrift/releases/tag/v0.9.0b4) directly from GitHub.
You need Git and Python 3.11+. [Upgrading from RelayCheck?](UPGRADE.md)

```sh
python -m pip install https://github.com/youssef-ali-elfar/suitedrift/releases/download/v0.9.0b4/suitedrift-0.9.0b4-py3-none-any.whl
```

From a trusted Git project that uses Python unittest, run the following commands.

    suitedrift run python -m unittest -v
    suitedrift check --json

For pytest, install pytest in the active environment first. In a disposable Git
checkout, ignore `__pycache__/` and `.pytest_cache/` in `.gitignore` so generated
files don't interfere with the run. For example, if `test_calc.py` imports `calc.py`:

    suitedrift run --suite unit python -m pytest -q
    suitedrift check --suite unit
    # MATCH: last successful run

Edit and save `calc.py`, then check the same suite again:

    suitedrift check --suite unit
    # STALE ["calc.py"]

In your own project, replace the unittest command with your actual test suite.
Commands run from the Git root, even when called in a subdirectory. Only run
trusted commands. Edit a source file, then check again. Example output follows.

    {"status":"STALE","changed":["src/api.py"],"recorded_at":"2026-12-31T09:00:00Z","command":"python"}

| Exit | Result | Next step |
| --- | --- | --- |
| 0 | MATCH | The file contents still match the most recent successful run. |
| 1 | STALE | Review the changed paths and rerun the suite. |
| 2 | UNKNOWN | Check stderr and run the suite to establish a new baseline. |

Use `suitedrift check` for human-readable output.

In PowerShell, capture `$LASTEXITCODE` immediately. This example checks the
pytest suite above. Omit `--suite unit` to check the default suite.

```powershell
suitedrift check --suite unit
$code = $LASTEXITCODE
switch ($code) {
    0 { 'MATCH' }
    1 { 'STALE' }
    2 { 'UNKNOWN' }
    default { throw "Unexpected exit code $code" }
}
```

Keep stderr visible. Invalid arguments can also return 2, so check the diagnostic
before assuming the suite has no baseline.

## VS Code extension

The extension bundles the CLI. Install Git and Python 3.11+, then use **SuiteDrift: Record Test Run** in a trusted project.

In **Explorer → SuiteDrift**, expand a stale suite to see changed files
and suggested tests. Hover over a test to see its import path. The extension
refreshes after saves. Test commands require confirmation.
[Install from Marketplace](https://marketplace.visualstudio.com/items?itemName=youssef-ali-elfar.suitedrift) | [Configure the CLI](editors/vscode/README.md).

## See every suite at once

    suitedrift dashboard
    suitedrift dashboard --json

The dashboard reads file contents at most once for all suites combined.
LAST RUN describes what happened then. STATUS compares the saved baseline
with the files now. A passing suite can be STALE after an edit. A failed
run leaves UNKNOWN because it clears that suite's baseline. The default
suite appears even before its first run.

JSON includes changed paths per suite. A generated dashboard exits 0 even
if some results are stale. Use `suitedrift check --suite unit` to gate a job.
Set NO_COLOR to disable terminal colors.

## Beta 5 preview in the source checkout

The published Beta 4 wheel and VS Code 0.3.1 do not include these changes. Install the checkout in a dedicated virtual environment with `python -m pip install -e .`. Run only trusted tests.

```sh
suitedrift run --suite unit --python-suite unittest
suitedrift check --suite unit --json
suitedrift suggest --suite unit --json
suitedrift run --suite merge --strict --python-suite pytest -- -q
```

- **Python suites.** Install the runner in SuiteDrift's environment. The child uses the same executable, a fresh bytecode path and disabled bytecode writes. The saved fingerprint covers interpreter implementation, version, executable path, base prefix, platform and word size. It does not inventory installed packages. Generic commands and old records remain file-only by default.
- **Strict runs.** Pass `--strict` on every run that needs this policy. The Git tree must be clean at both boundaries with the same HEAD. Staged edits and nonignored untracked files count. A refused strict run clears the baseline. Later edits or a new commit make the strict result stale even if file contents match. This does not detect temporary edits reverted during a run.
- **Reading results.** A changed runtime or strict commit can produce `STALE` with an empty `changed` list. Look at `reasons` in check, dashboard and suggest JSON. Rerun the full suite to refresh the result.
- **Rerun advice.** Known lockfiles, common shared setup files, paths under `fixtures/` and files on at least three suggested test paths trigger a full-suite warning. This threshold is a heuristic. Import paths do not measure runtime coverage.

## Named suites and history

Give each command a separate suite so a lint run leaves your test result intact.
Place `--suite NAME` before the command you want to run.

    suitedrift run --suite unit python -m unittest -v
    suitedrift run --suite lint ruff check .
    suitedrift check --suite unit --json
    suitedrift history --suite unit --json

Suite names are case-sensitive and must match `[a-zA-Z0-9_-]{1,48}`. Omitting
`--suite` selects `default`.

### One command per suite

Starting in v0.8.1, the first completed run binds a suite to a digest of
the exact executable and arguments in order, even when the command fails.
For an existing suite without a digest, the first completed run after
upgrading sets that binding. Use the full intended command on that run.

Changing even one flag counts as a different command. For example, after
the `unit` run above, dropping `-v` stops the run before tests start in Beta 4.
SuiteDrift records `SCOPE_CHANGED`, exits 2 and clears the baseline.
`suitedrift check --suite unit` then reports `UNKNOWN`. Rerun the original
command with `-v` to restore the baseline. Give a narrower test selection
or a different command its own suite name.

### Reading run history

`history` lists up to 20 runs per suite, newest first. For example,

    {
      "suite": "unit",
      "history": [
        {"status":"FAIL","command":"python","recorded_at":"2026-12-31T09:10:00Z","exit_code":1},
        {"status":"PASS","command":"python","recorded_at":"2026-12-31T09:00:00Z","exit_code":0}
      ]
    }

`PASS` records a successful command with stable files. `FAIL` records a failed
command. `CHANGED` means files differed between the start and end of a
successful command. Both `FAIL` and `CHANGED` invalidate the suite's baseline.
In the example, `check` returns `UNKNOWN` even though history contains a pass.
Use `check` to see paths that differ from the latest valid successful run.

## Which tests should I run first?

After editing code, use `suitedrift suggest [--suite NAME] [--json]` to
trace Python, JavaScript and TypeScript imports from tests to files changed since the suite's baseline.

    suitedrift suggest
    suitedrift suggest --suite unit --json

For example, after editing `price.py`, a report might include these fields.

    {
      "status": "STALE",
      "tests": {
        "tests/test_cart.py": ["tests/test_cart.py", "cart.py", "price.py"]
      },
      "full_suite": false,
      "reasons": []
    }

Each key in `tests` names a suggested test file. Its array shows one import
path from that test to a changed file. Here the cart test imports the cart
module, which imports the pricing code. If `full_suite` is true, run the
entire suite and check `reasons` for sources of uncertainty.

Suggestions help prioritize tests. Static imports can miss runtime dependencies
and cannot establish coverage. Keep running the full suite in CI. A generated
report exits 0 regardless of `status`. The command does not run tests.

### JavaScript and TypeScript

SuiteDrift follows relative imports, re-exports and literal require calls in
.js, .jsx, .ts, .tsx, .mjs, .cjs, .mts and .cts files. It recognizes .test and .spec files
and files under __tests__. A .js import can lead to a TypeScript source.
No Node installation is needed. The scanner uses tokens and can miss runtime
dependencies. Package imports, aliases and dynamic loading can trigger a
full-suite recommendation even when some test paths are known.

### Project rules

Optionally create `suitedrift.toml` in the Git root. For example,

    full_suite_on = ["src/auth/*", "billing/tax.py"]

Patterns are case-sensitive Python fnmatch patterns on repository-relative
paths with forward slashes. A star also matches across directories. These
rules can require more testing, never suppress it. Only full_suite_on is
accepted. A malformed file triggers a full-suite recommendation on changes.
Record a new baseline after adding the configuration.

## Coverage drift for one Python test (experimental)

Available in the Beta 4 CLI. A named suite refuses a different argument list before execution, clears the result and logs SCOPE_CHANGED. Use a separate suite name for focused tests.

Coverage comparisons require a fresh reference after upgrading. Added, deleted or modified lockfiles in the Git snapshot return UNKNOWN before tracing. Supported names are `uv.lock`, `poetry.lock`, `Pipfile.lock`, `pdm.lock`, `pylock.toml`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock` and `bun.lockb`. Review dependencies before recording again. Ignored untracked files and installed environments are outside this check.
Install with `python -m pip install -e .` in a dedicated virtual environment from
the SuiteDrift checkout. Then run these commands in a **trusted** Git project.
They execute your test code with your permissions. Use a dotted unittest method
and a Python file relative to the Git root. Replace both example names.

```sh
suitedrift coverage --test test_score.Score.test_value --file score.py --record
# Edit the code or test. Run again without --record.
suitedrift coverage --test test_score.Score.test_value --file score.py --json
```

For example, a passing test used to call `points()` on line 2 of score.py.
After a mock replaces that call the test still passes, but the trace shows:

```json
{"status":"DRIFT","executed":[],"lost":[2],"changed_unhit":[],"deleted_previous":[]}
```

- **RECORDED (0)** saves or replaces the reference only after a passing test
  reached the file. The key combines test name, path and Python major/minor.
  Line hashes and line numbers stay in the worktree's Git directory. The normal
  suite baseline and history are independent. Compare runs never advance the reference.
- **DRIFT (1)** flags lost hits on aligned lines (`lost`), new or replaced
  candidate code lines without a hit (`changed_unhit`), previously reached lines
  deleted outright (`deleted_previous`, old numbering), or no remaining hits.
  Review changes before intentionally recording a new reference.
- **STABLE (0)** means no such signal was found. Executing a line does not
  prove that an assertion checks its behavior.
- **UNKNOWN (2)** means no usable comparison, for example a missing reference,
  failure, skip or worktree change during the run. Diagnostics go to stderr.

The child uses isolated Python with the Git root on its import path. Install
dependencies into that interpreter. Tracing covers the current thread during the
test, including per-test setup and teardown. It excludes discovery, class setup,
other threads and child processes. Code line candidates come from Python bytecode.
Repeated lines, moves, multiline statements and new unrelated code can make the
comparison ambiguous. This is an advisory signal. Keep full CI and coverage checks.

## GitHub Actions

The composite action compares a base commit with the checked-out `HEAD`.
It writes test suggestions to the GitHub Actions job summary only. It does
not post a PR comment or run your tests. Keep your regular test job enabled.

Replace `<reviewed SHA>` with the full commit SHA of the SuiteDrift revision
you reviewed. For private installations, the calling repository must have
access to use its actions.

```yaml
name: Test suggestions
on: [pull_request, push]
permissions:
  contents: read
jobs:
  suggest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - id: relay
        uses: youssef-ali-elfar/suitedrift@<reviewed SHA>
```

Use Python 3.11 or later. The optional `base-sha` input defaults to
`github.event.pull_request.base.sha` on pull requests and
`github.event.before` on pushes. To compare against a different commit,
set `base-sha` under `with` on the SuiteDrift step. Fetching full history
keeps the base available when it belongs to the checked-out history.

Later steps can read `steps.relay.outputs.full_suite` for the full-suite
recommendation, `steps.relay.outputs.changed_count` for the changed file
count and `steps.relay.outputs.test_count` for the suggested test file count.

## Optional MCP integration

Install the MCP extra from the SuiteDrift checkout in your virtual environment.

    python -m pip install '.[mcp]'

Configure your MCP client to launch a local **stdio** server. Use the absolute
path to `suitedrift-mcp` in the virtual environment (`Scripts\suitedrift-mcp.exe`
on Windows or `bin/suitedrift-mcp` on macOS and Linux). Pass no arguments.
Set the working directory to the repository you want to check. For clients
that support `cwd`, the server entry can look like this.

    {
      "command": "/home/me/.venv/bin/suitedrift-mcp",
      "args": [],
      "cwd": "/home/me/projects/my-app"
    }

Run your trusted test suite with `suitedrift run` in that worktree first.
Ask the agent to call `suitedrift_status` for the current check,
`suitedrift_history` for recent runs or `suitedrift_suggest` for Python and JS/TS
test recommendations. All three tools accept an optional suite
string. Pass `{"suite":"unit"}` for unit tests or `{}` for the default suite.
The reports follow the corresponding CLI JSON formats above. No tool
can run tests, refresh the baseline or select another repository.
If the client inherits its working directory, start it from the target worktree.

The server reads files locally to compare hashes. The client receives the
report, which can include suite names, changed paths, import paths, executable names,
timestamps, outcomes and exit codes.
It may forward these details to a model provider. Use a trusted client and
check its data settings before connecting a private project.

Call `suitedrift_dashboard` with no arguments for the combined report.
It includes changed paths for all suites in the selected worktree.

### Try a read-only handoff in Codex or Claude Code

After connecting the server, try this prompt in the same repository.

> Use suitedrift_dashboard to list the recorded suites. For each STALE suite, use suitedrift_suggest with its exact suite name. Show changed files, the first suggested test and any full-suite warning. If the status is UNKNOWN, say what evidence is missing. Do not run commands or edit files.

A suggestion is based on imports. It cannot tell you whether a test executed a particular line. For that question, see [the single-test coverage experiment](#coverage-drift-for-one-python-test-experimental).

## Concurrent runs

SuiteDrift allows one active run per Git worktree. While it holds the lock,
a second `suitedrift run` exits with code 2 without starting its command.
`suitedrift check` reports `UNKNOWN` (exit 2). Wait for the active run to
finish and check again. The operating system releases the lock when the
SuiteDrift process exits, even if it crashes.

## What a match covers

SuiteDrift reads tracked and nonignored untracked files before and after a run.
It stores paths, SHA-256 hashes, a UTC timestamp, the executable name and
a command digest in the worktree Git directory. SuiteDrift omits raw command
arguments and command output. Someone with the digest could guess likely
arguments and compare their digests. Keep secrets out of command arguments.
Review sensitive paths before sharing reports.

The same command can run different tests under different environments.
A match cannot prove coverage or authenticate a local record.
Ignored files, external dependencies, environment,
permissions, index-only changes and transient edits are outside this check.
Symlinks and submodules are unsupported. Keep independent CI checks enabled.

## Feedback and security

[Share first-run feedback](https://github.com/youssef-ali-elfar/suitedrift/issues/new?title=First%20run%20feedback&body=Which%20path%20did%20you%20try%20(demo%2C%20CLI%2C%20VS%20Code%20or%20MCP)%3F%0A%0AWhat%20did%20you%20expect%3F%0A%0AWhat%20happened%3F%20Did%20a%20suggestion%20help%20you%20choose%20a%20test%3F%0A%0AThis%20issue%20is%20public.%20Omit%20code%2C%20private%20paths%2C%20credentials%20and%20logs.). Tell us which test you picked and why. Issues are public, so leave out private paths and logs.

See [Contributing](CONTRIBUTING.md) for bug reports and proposed changes.
Use the [security policy](SECURITY.md) to report a vulnerability privately.

## Contributors

[Meet the contributors](CONTRIBUTORS.md) or [pick a first issue](https://github.com/youssef-ali-elfar/suitedrift/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## Contact

**Youssef Elfar** - Creator of SuiteDrift

- GitHub [@youssef-ali-elfar](https://github.com/youssef-ali-elfar)
- Email [elfaryoussef915@gmail.com](mailto:elfaryoussef915@gmail.com)
