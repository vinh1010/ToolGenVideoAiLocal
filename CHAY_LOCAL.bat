@echo off
chcp 65001 >nul
title Xuong video - ban local
REM ==== BAN LOCAL: khong dang nhap, CSDL + anh / video nam trong thu muc du_lieu\ cua chinh thu muc nay ====
REM Chrome rieng cong 9340 (ho so .chrome_veo trong thu muc nay) - lan dau dang nhap Google AI Pro + ChatGPT 1 lan.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:9340/json/version -TimeoutSec 2 | Out-Null } catch { Start-Process '%~dp0MO_CHROME_VEO.bat' }"
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5010"
python "%~dp007_WEB\app.py"
pause
