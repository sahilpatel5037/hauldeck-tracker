@echo off
rem Build HaulDeck-Tracker.exe + HaulDeck-Tracker-Setup.exe on Windows.
rem Needs: Python 3.12 (python.org) and Inno Setup 6 (jrsoftware.org).
cd /d %~dp0
python -m pip install pyinstaller pypresence || goto :fail
python -m PyInstaller HaulDeck-Tracker.spec || goto :fail
where iscc >nul 2>nul
if %errorlevel%==0 (iscc installer\HaulDeck-Tracker-Setup.iss) else ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer\HaulDeck-Tracker-Setup.iss)
if %errorlevel% neq 0 goto :fail
certutil -hashfile dist\HaulDeck-Tracker.exe SHA256
certutil -hashfile dist-installer\HaulDeck-Tracker-Setup.exe SHA256
echo Done: dist\HaulDeck-Tracker.exe and dist-installer\HaulDeck-Tracker-Setup.exe
pause
exit /b 0
:fail
echo Build failed - see messages above.
pause
exit /b 1
