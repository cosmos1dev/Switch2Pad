@echo off
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || goto :error
)
.venv\Scripts\python -c "import bleak, vgamepad, pystray, PIL" 2>nul || (
    .venv\Scripts\python -m pip install bleak vgamepad pystray pillow || goto :error
)
powershell -NoProfile -Command "$d=(Get-Location).Path; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Switch2Pad.lnk'); $s.TargetPath=$d+'\.venv\Scripts\pythonw.exe'; $s.Arguments='switch2pad.py'; $s.WorkingDirectory=$d; $s.Save()"
start "" .venv\Scripts\pythonw.exe switch2pad.py
exit /b 0
:error
echo.
echo Something went wrong. Check that Python 3 from python.org is installed.
pause
