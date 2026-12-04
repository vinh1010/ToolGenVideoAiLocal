"""
KHO ẢNH / VIDEO dùng chung — mọi file ảnh, video, khung hình, báo cáo xu hướng đều nằm trên Google Drive:
  <ổ Drive>:\\My Drive\\XuongVideo\\  anh\\<danh mục>\\ · video\\<danh mục>\\ · xu_huong\\ · phan_tich\\ · luu_tru\\ · thung_rac\\
Chọn kho (ưu tiên từ trên xuống):
  1. biến môi trường XUONG_KHO
  2. file 03_CONG_CU\\kho_duong_dan.txt (1 dòng: đường dẫn thư mục XuongVideo) — đổi tài khoản / ổ Drive thì sửa file này
  3. G:\\My Drive\\XuongVideo (nếu có ổ G:) · không có thì 07_WEB\\kho trên máy
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DRIVE = r"G:\My Drive\XuongVideo"
F_CAU_HINH = os.path.join(HERE, "kho_duong_dan.txt")


def goc():
    p = os.path.join(ROOT, "du_lieu", "kho")             # BẢN LOCAL: ảnh / video / xu hướng nằm ngay trong project
    os.makedirs(os.path.join(p, "anh"), exist_ok=True)
    return p
    p = os.environ.get("XUONG_KHO")
    if p:
        return p
    if os.path.exists(F_CAU_HINH):
        p = open(F_CAU_HINH, encoding="utf-8-sig").read().strip()
        if p:
            return p
    return DRIVE if os.path.isdir(os.path.dirname(DRIVE)) else os.path.join(ROOT, "07_WEB", "kho")


def kho(*phan, tao=True):
    p = os.path.join(goc(), *phan)
    if tao:
        os.makedirs(p, exist_ok=True)
    return p
