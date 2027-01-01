# SuiteDrift pilot

You need Git and Python 3.11 or newer. Extract the ZIP, then open a terminal
in the folder containing this guide, `pilot.py` and the wheel. The commands
below create a local virtual environment. No activation or network access
is needed. Setup and installation time do not count toward the pilot.

## Windows quick start

Extract the entire ZIP into a new writable folder. Double-click `Start-SuiteDrift.bat`. It sets up a local environment and launches the exercise offline. If you prefer manual setup, use the commands below.

## Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\suitedrift-0.9.0b4-py3-none-any.whl
.\.venv\Scripts\python.exe .\pilot.py
```

## macOS or Linux

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install --no-index --no-deps ./suitedrift-0.9.0b4-py3-none-any.whl
./.venv/bin/python ./pilot.py
```

## During the pilot

Read the task on screen. At the pilot prompt, enter one command at a time
and press Enter. You can use `check`, `suggest` or `help`. Type `done` when
you are ready to answer the final questions.

## Optional feedback

Nothing is sent automatically. The `RESULT` line contains only `seconds`,
`correct`, `reuse` and `commands`. If you want to share feedback, send just
that line privately to the person who invited you, along with your answer
to this question.

**What, if anything, slowed you down?**
