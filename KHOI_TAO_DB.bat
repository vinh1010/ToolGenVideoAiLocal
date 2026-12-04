@echo off
chcp 65001 >nul
REM Tao CSDL SQLite (du_lieu\du_lieu.db) + thu muc kho. Da co thi chi bo sung bang / cot con thieu, khong mat du lieu.
REM Tao lai trong (XOA HAN du lieu cu):  KHOI_TAO_DB.bat --lam-moi
python "%~dp007_WEB\khoi_tao_db.py" %*
pause
