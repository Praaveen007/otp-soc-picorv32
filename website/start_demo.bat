@echo off
rem Full demo: bank website in one window, board console in another.
rem Usage: start_demo.bat COM24     (press BTN1 on the board first)
if "%~1"=="" (echo Usage: start_demo.bat COMxx & exit /b 1)
cd /d "%~dp0"
start "BIT Demo Bank" cmd /k py bank_server.py
timeout /t 2 >nul
start "" http://localhost:8000
cd ..
start "OTP token console" cmd /k py host\otp_console.py %1 board_build\otp.bin
