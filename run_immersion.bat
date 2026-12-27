@echo off
set QT_MEDIA_BACKEND=ffmpeg
set PYTHONPATH=%~dp0src;%PYTHONPATH%
start "" "%~dp0.venv\Scripts\pythonw.exe" -m immersion_app.app %*
