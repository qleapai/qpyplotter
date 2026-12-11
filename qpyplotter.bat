@echo off
rem qpyplotter -- double-click to open the GUI in your browser.
cd /d "%~dp0"
python qpyplotter.py %*
pause
