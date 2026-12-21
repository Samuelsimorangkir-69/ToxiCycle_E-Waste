@echo off
cd /d "%~dp0"
echo === ToxiCycle-IoT Web & Telemetry Server (LAN Mode) ===
if not exist ".next" (
  echo Membangun aplikasi Next.js terlebih dahulu...
  call npm run build
)
echo Menyalakan server di http://0.0.0.0:3000 ...
call npm run start:lan
pause
