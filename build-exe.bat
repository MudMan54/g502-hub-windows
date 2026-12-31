@echo off
rem Build G502Hub.exe on this PC, the same way the GitHub build does.
rem
rem   build-exe.bat           dist\G502Hub.exe (one file), dist\G502Hub-folder (starts faster), and
rem                           G502Hub-windows-x64.zip with the folder build, the readme and licence
rem   build-exe.bat test      run the tests first
rem   build-exe.bat clean     start over with a fresh build environment
rem
rem It builds in its own Python environment, .build-env in this folder: the packages it needs
rem don't mix with yours, and PyInstaller won't build with two Qt libraries (PyQt5 and PySide6)
rem installed side by side. The first run downloads them, which takes a few minutes.

setlocal EnableExtensions
title G502 Hub - building G502Hub.exe
cd /d "%~dp0"
if not exist "requirements-windows.txt" goto :wrongfolder
set "MODE=%~1"

if /i not "%MODE%"=="clean" goto :findpython
echo Starting over: removing the build environment and the last build files...
if exist ".build-env" rmdir /s /q ".build-env"
if exist "build" rmdir /s /q "build"

:findpython
rem Python 3.13 like the GitHub build if it's there, else any 64-bit Python 3.11 or newer
set "PY="
py -3.13 -c "import sys; sys.exit(0 if sys.maxsize > 2**32 else 1)" >nul 2>&1 && set "PY=py -3.13"
if not defined PY py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) and sys.maxsize > 2**32 else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) and sys.maxsize > 2**32 else 1)" >nul 2>&1 && set "PY=python"
if not defined PY goto :nopython
echo Python for the build (%PY%):
%PY% --version

set "VENV=.build-env"
set "VPY=%VENV%\Scripts\python.exe"
if exist "%VPY%" goto :haveenv
echo Making the build environment (once)...
%PY% -m venv "%VENV%" || goto :failed
:haveenv

echo Installing what the build needs...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check --quiet || goto :failed
"%VPY%" -m pip install --disable-pip-version-check -r requirements-windows.txt pyinstaller || goto :failed

if /i not "%MODE%"=="test" goto :checkrunning
echo.
echo Running the tests...
"%VPY%" -m pip install --disable-pip-version-check --quiet pytest || goto :failed
set "QT_QPA_PLATFORM=offscreen"
"%VPY%" -m pytest -q || goto :failed
set "QT_QPA_PLATFORM="

:checkrunning
tasklist /fi "imagename eq G502Hub.exe" 2>nul | find /i "G502Hub.exe" >nul
if errorlevel 1 goto :build
echo.
echo G502Hub.exe is running, so it can't be replaced. Quit it (right-click its icon by the
echo clock, Quit), then press a key to go on.
pause >nul
goto :checkrunning

:build
echo.
echo Building G502Hub.exe (one file, and a folder that starts faster)...
"%VPY%" -m PyInstaller packaging\windows\G502Hub.spec --noconfirm --clean || goto :failed
if not exist "dist\G502Hub.exe" goto :failed
if not exist "dist\G502Hub-folder\G502Hub.exe" goto :failed

echo Making G502Hub-windows-x64.zip (the folder build, with the readme and licence)...
if exist "release" rmdir /s /q "release"
mkdir "release\G502 Hub" || goto :failed
xcopy /e /i /q /y "dist\G502Hub-folder" "release\G502 Hub" >nul || goto :failed
for %%f in (README.md README.pdf CHANGELOG.md LICENSE NOTICE.md WINDOWS-PORT.md) do copy /y "%%f" "release\G502 Hub\" >nul
powershell -NoProfile -Command "Compress-Archive -Path 'release\G502 Hub' -DestinationPath 'G502Hub-windows-x64.zip' -Force" || goto :failed

echo.
echo Done:
echo   %CD%\dist\G502Hub.exe                    one file
echo   %CD%\dist\G502Hub-folder\G502Hub.exe     the folder build (starts faster)
echo   %CD%\G502Hub-windows-x64.zip
echo.
pause
exit /b 0

:wrongfolder
echo Run build-exe.bat from the G502 Hub folder (the one with requirements-windows.txt).
pause
exit /b 1

:nopython
echo A 64-bit Python 3.11 or newer wasn't found. Install it from https://www.python.org/downloads/
echo (tick "Add python.exe to PATH" or keep the "py" launcher), then run build-exe.bat again.
pause
exit /b 1

:failed
echo.
echo The build stopped: see the messages above.
pause
exit /b 1
