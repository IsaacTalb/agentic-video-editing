@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto bootstrap
".venv\Scripts\python.exe" -m scripts.studio_launcher update %*
set "CODE=%errorlevel%"
goto done
:bootstrap
echo Run setup.cmd first. Install Python 3.11 from python.org if needed. 1>&2
set "CODE=1"
goto done
set "CODE=%errorlevel%"
:done
popd
exit /b %CODE%
