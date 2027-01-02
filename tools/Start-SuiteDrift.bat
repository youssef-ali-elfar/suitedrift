@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PYTHONPATH="
set "PYTHONHOME="
set "PIP_CONFIG_FILE=nul"
set "PYLAUNCHER_ALLOW_INSTALL="
set "NoDefaultCurrentDirectoryInExePath=1"
set "VENV_PY=.venv\Scripts\python.exe"
set "WHEEL=suitedrift-0.9.0b5-py3-none-any.whl"
if not exist "%WHEEL%" goto missing
if not exist "pilot.py" goto missing
git --version >nul 2>&1 || goto git_missing
if exist "%VENV_PY%" goto verify
echo Preparing the local offline environment...
python -I -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 goto launcher
python -I -m venv .venv || goto failed
goto verify
:launcher
py -3 -I -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1 || goto python_missing
py -3 -I -m venv .venv || goto failed
:verify
"%VENV_PY%" -I -c "import sys;sys.exit(sys.version_info < (3,11) or sys.prefix == sys.base_prefix)" >nul 2>&1 || goto failed
"%VENV_PY%" -I -c "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]);sys.exit(z.testzip() is not None or 'suitedrift.py' not in z.namelist())" "%WHEEL%" >nul 2>&1 || goto missing
if not exist ".venv\Scripts\suitedrift.exe" goto install
"%VENV_PY%" -I -c "import hashlib,json,sys,pathlib,importlib.metadata as m;d=m.distribution('suitedrift');h=json.loads(d.read_text('direct_url.json'))['archive_info']['hashes']['sha256'];sys.exit(h != hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())" "%WHEEL%" >nul 2>&1
if not errorlevel 1 goto pilot
:install
echo Installing SuiteDrift offline...
"%VENV_PY%" -I -m pip --isolated install --disable-pip-version-check --no-index --no-deps --force-reinstall "%WHEEL%" || goto failed
:pilot
"%VENV_PY%" -I "pilot.py" || goto failed
set "RC=0"
goto finish
:missing
echo Missing or damaged pilot.py or %WHEEL%. Extract the entire ZIP again.
goto error
:git_missing
echo Install Git for Windows and reopen this launcher.
goto error
:python_missing
echo Install Python 3.11 or newer with venv and pip, then reopen this launcher.
goto error
:failed
echo Could not complete the pilot. Extract a fresh copy in a writable folder.
:error
set "RC=1"
:finish
popd
if not defined SUITEDRIFT_NO_PAUSE pause
exit /b %RC%
