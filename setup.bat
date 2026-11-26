@echo off
setlocal
cd /d "%~dp0"
title tg-saver setup

rem --- 1. Python 3.10+ ---------------------------------------------------
set "PY="
py -3 -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>nul && set "PY=py -3"
if not defined PY (python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>nul && set "PY=python")
if not defined PY (
  echo Python 3.10+ not found. Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PY (
  echo.
  echo Python was installed but this window can't see it yet.
  echo Close this window and paste the same command again.
  pause & exit /b 1
)
echo Using Python:
%PY% --version

rem --- 2. venv + packages + tests -------------------------------------------
if not exist .venv\Scripts\python.exe (%PY% -m venv .venv || goto fail)
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt pytest || goto fail
.venv\Scripts\python -m pytest -q test_links.py || goto fail

rem --- 3. keys ------------------------------------------------------------
if not exist .env copy .env.example .env >nul
.venv\Scripts\python -c "from dotenv import dotenv_values as d;v=d('.env');exit(0 if all(v.get(k) for k in ('API_ID','API_HASH','BOT_TOKEN')) else 1)" >nul 2>nul
if errorlevel 1 (
  echo.
  echo ================================================================
  echo  Notepad is opening .env. Fill in these 3 lines, then SAVE:
  echo    API_ID and API_HASH  - my.telegram.org - API development tools
  echo    BOT_TOKEN            - Telegram: @BotFather - /newbot
  echo  Do NOT paste them into the Claude chat.
  echo ================================================================
  start "" notepad .env
  pause
)

rem --- 4. login (writes SESSION_STRING + ALLOWED_USERS into .env itself) ----
.venv\Scripts\python -c "from dotenv import dotenv_values as d;exit(0 if d('.env').get('SESSION_STRING') else 1)" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Log in to YOUR Telegram account: phone number ^(+countrycode^), code, 2FA password.
  .venv\Scripts\python login.py || goto fail
)

rem --- 5. run ---------------------------------------------------------------
echo.
echo Starting the bot. Keep this window open. Ctrl+C stops it.
echo Next time just double-click run.bat
.venv\Scripts\python bot.py
pause
exit /b 0

:fail
echo.
echo Setup failed - see the error above.
pause
exit /b 1
