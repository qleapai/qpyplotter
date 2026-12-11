@echo off
rem Drag QuantumATK .txt files onto this file to convert them in place.
cd /d "%~dp0"
python qpyplotter_convert.py %*
pause
