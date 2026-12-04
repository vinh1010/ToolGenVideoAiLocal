#!/usr/bin/env python3
r"""Khởi tạo CSDL SQLite cho bản local: du_lieu\du_lieu.db với đầy đủ bảng + thư mục kho ảnh / video + người dùng 'local'.

  python 07_WEB\khoi_tao_db.py              tạo mới nếu chưa có (đã có thì chỉ bổ sung bảng / cột còn thiếu, KHÔNG mất dữ liệu)
  python 07_WEB\khoi_tao_db.py --lam-moi    XOÁ HẲN CSDL cũ rồi tạo lại trống (hỏi xác nhận; ảnh / video trong du_lieu\kho giữ nguyên)
  python 07_WEB\khoi_tao_db.py --xuat-schema   ghi cấu trúc bảng ra csdl_mau\schema.sql

Không bắt buộc: CHAY_LOCAL.bat cũng tự tạo CSDL ở lần chạy đầu.
"""
import os, sqlite3, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "03_CONG_CU")); sys.path.insert(0, HERE)
os.environ.pop("DATABASE_URL", None)
import csdl                     # noqa: E402
from kho import goc as goc_kho  # noqa: E402


def main():
    if "--lam-moi" in sys.argv and os.path.exists(csdl.F_DB):
        if input(f"XOÁ HẲN CSDL {csdl.F_DB} (prompt, danh mục, kết quả...) rồi tạo lại trống? Gõ CO để đồng ý: ").strip().upper() != "CO":
            print("Huỷ — không thay đổi gì."); return
        for duoi in ("", "-wal", "-shm", "-journal"):
            if os.path.exists(csdl.F_DB + duoi):
                os.remove(csdl.F_DB + duoi)
    moi = not os.path.exists(csdl.F_DB)
    csdl.khoi_tao()                                   # CREATE TABLE IF NOT EXISTS + thêm cột còn thiếu
    kho = goc_kho()                                   # du_lieu\kho\anh
    for t in ("anh_tao", "video", "xu_huong", "mau_video"):
        os.makedirs(os.path.join(kho, t), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "du_lieu", "tam"), exist_ok=True)
    if not csdl.lay_nguoi_dung(ten="local"):
        import secrets
        from werkzeug.security import generate_password_hash
        csdl.them_nguoi_dung("local", "Tôi", generate_password_hash(secrets.token_hex(16)), "quan_tri")
    c = sqlite3.connect(csdl.F_DB)
    bang = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print(("Đã tạo CSDL mới: " if moi else "CSDL đã có, đã bổ sung phần còn thiếu: ") + csdl.F_DB)
    for b in bang:
        print(f"  - {b:<20} {c.execute(f'SELECT COUNT(*) FROM {b}').fetchone()[0]} dòng")
    print("Kho ảnh / video:", kho)
    if "--xuat-schema" in sys.argv:
        f = os.path.join(ROOT, "csdl_mau", "schema.sql"); os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as fp:
            fp.write("-- Cấu trúc CSDL SQLite bản local (tham khảo). Tạo thật: KHOI_TAO_DB.bat hoặc python 07_WEB\\khoi_tao_db.py\n\n")
            for (s,) in c.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type DESC, name"):
                fp.write(s + ";\n\n")
        print("Đã ghi", f)


if __name__ == "__main__":
    main()
