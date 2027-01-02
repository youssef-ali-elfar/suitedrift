# SuiteDrift 0.9.0b5

Use `run --suite unit --python-suite unittest` for runtime tracking and a fresh bytecode path. Add `--strict` before the command to require a clean, unchanged Git commit. Strict mode is opt-in per run. Full-suite recommendations now identify dependency locks, shared fixtures and common test dependencies.

Experimental Python unittest coverage compares one method and source file. References without lockfile evidence need a fresh --record. A changed supported lockfile returns UNKNOWN until reviewed and re-recorded. Ignored files and installed packages are not verified.

## Install from release files

Use Git and Python 3.11 or newer. Download the wheel and SHA256SUMS from the same release. Compare the wheel digest with its entry using PowerShell or Linux.

```powershell
Get-FileHash .\suitedrift-0.9.0b5-py3-none-any.whl -Algorithm SHA256
```

```sh
sha256sum suitedrift-0.9.0b5-py3-none-any.whl
```

In a fresh virtual environment, from the download folder, run

```sh
python -m pip install --no-index ./suitedrift-0.9.0b5-py3-none-any.whl
suitedrift --help
```

Previous beta users should follow the [migration guide](https://github.com/youssef-ali-elfar/suitedrift/blob/main/UPGRADE.md). Update scripts, GitHub Actions and MCP clients to the new names. Existing RelayCheck records remain readable.
