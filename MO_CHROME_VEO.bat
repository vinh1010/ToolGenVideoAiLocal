@echo off
REM Mo Chrome rieng cho may tho (Google Flow + ChatGPT) - lan dau dang nhap 1 lan, cac lan sau tu nho.
REM Chrome khong cho dieu khien profile mac dinh, nen dung profile rieng (KHONG chia se thu muc nay).
REM Nhieu tai khoan: moi tai khoan 1 Chrome:  MO_CHROME_VEO.bat <cong> <thu muc ho so>
REM   vd  MO_CHROME_VEO.bat 9334 .chrome_veo_tien.nv   (may tho tu mo dung Chrome cua tung tai khoan)
REM Khong co tham so = Chrome cu: cong 9340, ho so .chrome_veo
set "CONG=%~1"
if "%CONG%"=="" set "CONG=9340"
set "HS=%~2"
if "%HS%"=="" set "HS=.chrome_veo"
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=%CONG% --user-data-dir="%~dp0%HS%" --no-first-run --force-device-scale-factor=1 --window-size=1600,1000 "https://flow.google.com/" "https://chatgpt.com/"
