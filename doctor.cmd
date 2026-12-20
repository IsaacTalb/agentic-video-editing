@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto bootstrap
".venv\Scripts\python.exe" -m scripts.studio_launcher doctor %*
set "CODE=%errorlevel%"
goto done
:bootstrap
where py >nul 2>nul && py -3.11 -c "import sys" >nul 2>nul
if errorlevel 1 goto fallback
py -3.11 -m scripts.studio_launcher doctor %*
set "CODE=%errorlevel%"
goto done
:fallback
python -m scripts.studio_launcher doctor %*
set "CODE=%errorlevel%"
:done
popd
exit /b %CODE%
