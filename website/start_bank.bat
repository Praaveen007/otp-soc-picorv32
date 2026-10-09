@echo off
rem Starts the BIT Demo Bank website on http://localhost:8000 (login demo / Demo@2026)
cd /d "%~dp0"
py bank_server.py %*
pause
