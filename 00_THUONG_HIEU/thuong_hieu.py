# Cấu hình THƯƠNG HIỆU dùng chung cho mọi video (sửa 1 lần, mọi video đổi theo).
# Màu viết dạng (R, G, B). Đường dẫn tính từ thư mục 00_THUONG_HIEU.

TEN_SHOP = "OUTFIT STUDIO"          # tên hiện trên video (góc trên + màn hình kết)
SLOGAN = "Mặc đẹp mỗi ngày"
HOTLINE = ""                         # vd "0909 123 456" — để trống thì không hiện
LOI_KEU_GOI = "BẤM GIỎ HÀNG NGAY"    # mặc định cho cảnh cta nếu cột Chữ để trống

MAU_NHAN = (176, 104, 70)              # màu nhấn: hộp chữ hook, giá mới, từ đang đọc trong phụ đề
MAU_TOI = (22, 22, 26)               # chữ tối / nền tối
MAU_SANG = (255, 255, 255)
NEN_1, NEN_2 = (244, 238, 228), (214, 198, 176)   # nền gradient dự phòng khi chưa có ảnh nền AI

LOGO = "logo/logo.png"               # PNG nền trong suốt (không có thì hiện TEN_SHOP)
FONT_DAM = "font/BeVietnamPro-ExtraBold.ttf"
FONT_VUA = "font/BeVietnamPro-SemiBold.ttf"

# Thành phẩm 100% chuyển động thật: chỉ ghép từ clip video (AI hoặc quay thật). Không ảnh tĩnh, không zoom giả.
CHI_VIDEO = True

# Video chỉ có hình, KHÔNG chèn chữ (phụ đề, chữ hook, thẻ giá, nút, logo chữ). Giá + lời kêu gọi: người mẫu nói / để trong caption.
CHU_TREN_HINH = False

# Khách hàng + mùa mặc định cho kịch bản
KHACH_HANG = "phụ nữ trung niên 45-60 tuổi"
MUA = "mùa hè"

# Thời lượng short (giây). Kịch bản 10-15s: tổng lời đọc ≤ 35 chữ (~3.5 chữ/giây), 3-5 cảnh.
THOI_LUONG = "10-15"

# Giọng đọc edge-tts (miễn phí): vi-VN-HoaiMyNeural (nữ) | vi-VN-NamMinhNeural (nam)
# Giọng nữ trung niên ngọt ngào: HoaiMy hạ cao độ + chậm lại (chọn qua 01_THU_VIEN/giong_nghe_thu/)
GIONG = "vi-VN-HoaiMyNeural"
TOC_DO = "-10%"
GIONG_CAO_DO = "-12Hz"

# KHÔNG nhạc nền, KHÔNG hiệu ứng: video chỉ có giọng đọc
AM_THANH_PHU = False

# Nhạc nền: tên file trong 01_THU_VIEN/am_thanh/nhac_nen/ ; để trống = tự tổng hợp nhạc beat nhẹ
NHAC = ""
AM_LUONG_NHAC = 0.45                 # 0..1

# Phong cách nền AI (ghép trước mọi prompt nền trong prompt_nen.py)
STYLE_NEN = ("professional fashion e-commerce photography backdrop, vertical 9:16 composition, "
             "soft natural window light, warm beige and linen tones, minimal Japandi interior mood, shallow depth of field, clean premium aesthetic, "
             "empty space in the center for a product, no people, no clothes, no text, no letters, no logo, no watermark")

# ---------------- NGÂN SÁCH tạo video AI (Gemini Omni Flash, trả phí theo giây) ----------------
