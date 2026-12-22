@echo off
cd /d "%~dp0"
echo === ToxiCycle-IoT Web ^& Telemetry Server (LAN Mode) ===
if exist ".next\dev" (
  echo Membersihkan cache dev lama...
  rmdir /s /q ".next"
)
if not exist ".next\BUILD_ID" (
  echo Membangun aplikasi Next.js...
  call npm run build
)
echo Menyalakan server di http://0.0.0.0:3000 ...
call npm run start:lan
pause
