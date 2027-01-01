# SuiteDrift 0.9.0b4

Named suites now reject a different argument list before running it. A mismatch clears the passing result and records SCOPE_CHANGED. Use a separate suite for focused tests.

Experimental Python unittest coverage compares one method and source file. Re-record older coverage references with --record. A changed supported lockfile returns UNKNOWN until reviewed and re-recorded. Ignored files and installed packages are not verified.

## Install from release files

Use Git and Python 3.11 or newer. Download the wheel and SHA256SUMS from the same release. Compare the wheel digest with its entry using PowerShell or Linux.

```powershell
Get-FileHash .\suitedrift-0.9.0b4-py3-none-any.whl -Algorithm SHA256
```

```sh
sha256sum suitedrift-0.9.0b4-py3-none-any.whl
```

In a fresh virtual environment, from the download folder, run

```sh
python -m pip install --no-index ./suitedrift-0.9.0b4-py3-none-any.whl
suitedrift --help
```

Previous beta users should follow the [migration guide](https://github.com/youssef-ali-elfar/suitedrift/blob/main/UPGRADE.md). Update scripts, GitHub Actions and MCP clients to the new names. Existing RelayCheck records remain readable.
