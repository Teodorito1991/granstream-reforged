@echo off
cd /d "%~dp0"
if exist "python\pythonw.exe" (
 start "" "python\pythonw.exe" -E -s src\app.py
 exit /b 0
)
python -c "import tkinter, PIL.ImageTk" 2>nul
if errorlevel 1 (
 echo Reforged needs Python 3.11 or later with Tk and Pillow. See README.md.
 pause
 exit /b 1
)
start "" pythonw.exe src\app.py
