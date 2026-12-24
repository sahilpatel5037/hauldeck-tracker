@echo off
cd /d %~dp0
python -m pip install pyinstaller pypresence
python -m PyInstaller HaulDeck-Tracker.spec
echo.
echo Done: dist\HaulDeck-Tracker.exe
pause
