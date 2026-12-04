#!/usr/bin/env python3
r"""
PHÂN TÍCH XU HƯỚNG THEO CHỦ ĐỀ (tab Xu hướng của 07_WEB) — chủ đề tuỳ ý: "thời trang trung niên mùa hè", "thời trang dịp Tết"...
  python xu_huong_chu_de.py "thời trang trung niên dịp Tết" --out "G:\My Drive\XuongVideo\xu_huong\<chủ đề>\<ngày_giờ>"
Các bước:
  1. ChatGPT nghĩ 5-6 từ khoá tìm kiếm tiếng Việt + từ lọc liên quan cho chủ đề
  2. phan_tich_xu_huong.py: YouTube Shorts thắng (vượt trội so với kênh), hashtag, màu, lưới khung hình + Google Trends VN
  3. san_tmdt.py: sản phẩm bán chạy Lazada / Tiki + video TikTok nhiều lượt xem -> thống kê kiểu dáng,
     chất liệu, dịp mặc, khoảng giá + ảnh ghép sản phẩm bán chạy
  4. ChatGPT đọc báo cáo + 2 ảnh ghép -> bán chạy trên sàn, mẫu quần áo, NGƯỜI MẪU + BỐI CẢNH (prompt ảnh), KỊCH BẢN VIDEO
     (móc 3 giây đầu, động tác, lời thoại, prompt video đầy đủ 10 giây), từ khoá gợi ý — cho khách Việt Nam / châu Á
Ra (thư mục trên Drive): chu_de.txt, tu_khoa.json, bao_cao.md, khung/*.jpg, tong_hop.jpg, san_pham.json, san_pham.jpg, goi_y.json, goi_y.md
"""
import argparse, glob, json, os, re, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hoi_chatgpt import hoi, doc_json
import san_tmdt

Q_TU_KHOA = """Tôi bán quần áo online ở Việt Nam, làm video ngắn dọc (TikTok / Reels / Shorts) cho khách nữ trung niên 45-60 tuổi.
Chủ đề cần phân tích xu hướng: "{CD}".
Hãy đưa ra JSON đúng dạng:
{{"tu_khoa": ["5-6 cụm từ tiếng Việt người Việt hay gõ tìm trên YouTube/TikTok cho chủ đề này, cụ thể về loại trang phục"],
 "loc": ["8-15 từ/cụm từ ngắn tiếng Việt viết thường mà tiêu đề video LIÊN QUAN thường chứa (loại đồ, dịp, đối tượng)"],
 "google_trends": ["tối đa 5 cụm từ ngắn nhất để so mức quan tâm trên Google Trends"]}}
Chỉ trả JSON."""

Q_TU_KHOA_ANH = """Tôi bán quần áo online ở Việt Nam, làm video ngắn dọc (TikTok / Reels / Shorts) cho khách nữ trung niên 40-60 tuổi.
Ảnh đính kèm là MẪU SẢN PHẨM tôi đang muốn bán (ảnh thật của shop).{CD}
Hãy nhìn kỹ ảnh rồi trả JSON đúng dạng:
{{"san_pham": {{"ten": "tên ngắn gọn kiểu người Việt gọi (vd: set đũi cổ tàu tay lỡ quần suông)", "loai": "đồ bộ / đầm / áo kiểu / set...",
   "kieu_dang": "phom, cổ, tay, chiều dài, quần/váy", "chat_lieu_doan": "chất liệu đoán từ ảnh (nói rõ là đoán)", "mau": ["màu thấy trong ảnh"],
   "chi_tiet_noi_bat": ["cúc, thêu, hoạ tiết, xẻ tà..."], "doi_tuong": "tuổi, dáng người hợp", "dip_mac": ["mặc nhà / đi chơi / Tết / dự tiệc..."]}},
 "tu_khoa": ["5-6 cụm từ tiếng Việt người Việt hay gõ tìm trên YouTube / TikTok / Lazada khi mua ĐÚNG loại sản phẩm này"],
 "loc": ["8-15 từ/cụm từ ngắn tiếng Việt viết thường mà tiêu đề video LIÊN QUAN thường chứa"],
 "google_trends": ["tối đa 5 cụm từ ngắn nhất để so mức quan tâm trên Google Trends"]}}
Chỉ trả JSON."""

Q_GOI_Y = """Bạn là TRƯỞNG NHÓM MARKETING NỘI DUNG của một shop thời trang bán online ở VIỆT NAM (TikTok Shop / Shopee / Lazada / Facebook).
Khách MUA chủ yếu là phụ nữ 40-60 tuổi (tự mua, hoặc chồng / con mua tặng). Nhiệm vụ của bạn: tìm CÔNG THỨC NỘI DUNG đang khiến người xem
dừng lại xem và MUA HÀNG, rồi lên kế hoạch nhiều video ngắn KHÁC NHAU cho kênh — đúng như một người làm marketing nội dung giỏi.
Video: dọc 9:16, mặc định 10 giây, một cảnh liên tục, nhân vật tự nói tiếng Việt, KHÔNG chèn chữ, KHÔNG nhạc nền. Ảnh tạo bằng ChatGPT từ
ẢNH PHÔI trang phục thật của shop, video tạo bằng AI (Google Flow / Veo) từ ảnh đó.
Chủ đề: "{CD}".
Dữ liệu THẬT bên dưới: YouTube Shorts thắng + Google Trends VN + sản phẩm bán chạy Lazada / Tiki + video TikTok nhiều lượt xem
(chú thích video cho biết người ta đang làm nội dung kiểu gì). Ảnh đính kèm: dải khung hình video thắng; ảnh ghép sản phẩm bán chạy.

{BAO_CAO}

{KINH_NGHIEM}
{SAN_PHAM}
CÁCH LÀM (như người marketing nội dung):
1. Đọc dữ liệu -> rút ra 3-5 CÔNG THỨC NỘI DUNG THẮNG (kiểu móc câu mở đầu, định dạng, câu chuyện, cảm xúc, cách kêu gọi mua) kèm dẫn
   chứng (tiêu đề / chú thích, lượt xem). Không có dữ liệu chứng minh thì ghi rõ là thử nghiệm.
2. Lên 6-8 Ý TƯỞNG VIDEO, mỗi ý áp dụng 1 công thức, và PHẢI ĐA DẠNG (bắt buộc):
   - Định dạng khác nhau, ít nhất 4 loại trong: câu chuyện gia đình / vợ chồng, khen tặng – bất ngờ, tư vấn theo dáng người, một bộ – nhiều dịp,
     hỏi – đáp bình luận, góc nhìn người thân (POV), chị em bạn bè rủ nhau, mẹ – con gái, trước – sau, cận cảnh chất liệu.
   - Số nhân vật: ít nhất một nửa ý có 2-3 nhân vật; tối đa 2 người NÓI trong một video (người thứ ba chỉ diễn, không thoại).
   - Giới tính: ít nhất 3 ý có nhân vật NAM (chồng, con trai, con rể, bạn đời, nhân viên shop...).
   - Độ tuổi: người mẫu không cố định 50+; ít nhất 2 ý dùng người mẫu nữ TRẺ HƠN (30-42 tuổi, trẻ trung, sang) vì người xem thích hình
     ảnh mình muốn trở thành; có ý kết hợp nhiều thế hệ (mẹ 55 + con gái 30, vợ chồng 50, bạn bè 40...).
   - Bối cảnh: mỗi ý một bối cảnh khác nhau, quen thuộc với người Việt (nhà phố, phòng khách ngày Tết, sân vườn, quán cà phê, phố cổ Hội An,
     Đà Lạt, chùa, chợ hoa, biển, nhà hàng tiệc cưới, văn phòng, tiệm may, ô tô...).
   - Trang phục của shop: nhân vật NỮ chính mặc ĐÚNG ảnh phôi; nếu có 2 nhân vật nữ, có thể cùng mẫu khác màu (nếu phôi có nhiều màu) hoặc
     người thứ hai mặc đồ trung tính; nhân vật nam mặc trang phục trung tính hài hoà (sơ mi / polo / quần âu), không lấn át sản phẩm.
3. Mỗi ý là một nội dung BÁN HÀNG: móc câu giữ chân trong 3 giây đầu, 1-2 lợi ích rõ của trang phục, kết bằng lời mời mua nhẹ nhàng
   (nhắn em, bình luận chọn màu / size...) — KHÔNG nêu giá, KHÔNG bịa chất liệu / số đã bán.
4. Model video AI làm ổn định trong 10 giây: một cảnh, nhân vật đứng / ngồi gần nhau, động tác nhỏ (xoay nhẹ, bước 1-2 bước, chạm vải,
   khoác tay, trao túi quà...), tay không che trang phục, không nhảy múa, không đổi cảnh.
5. Lời thoại 30-40 chữ tổng cộng (đủ 10 giây); 1 người nói: xưng em gọi chị; 2 người: mỗi lượt ghi rõ ai nói, vd Chồng: “...” Vợ: “...”.
   Số viết bằng chữ, từ tiếng Anh viết phiên âm (li-nen, sét). Dùng KINH NGHIỆM CỦA SHOP ở trên (tránh từ hay bị đọc sai, ý mới
   không lặp các ý đã gợi ý gần đây).
6. Mỗi ý có prompt_anh tạo đúng KHUNG HÌNH MỞ ĐẦU (cùng nhân vật, trang phục, tư thế giây 0, bối cảnh) và prompt_video cùng kịch bản,
   để ảnh và video khớp nhau. prompt_anh tối đa ~700 chữ cái, prompt_video tối đa ~1300 chữ cái.

Trả JSON đúng dạng:
{{"tom_tat": "3-5 câu: người xem / người mua Việt đang phản ứng với nội dung gì, vì sao (dẫn số liệu)",
 "cong_thuc_thang": [ 3-5 mục {{"ten": "tên công thức", "mo_ta": "móc câu / định dạng / câu chuyện / kêu gọi mua",
     "dan_chung": "tiêu đề / chú thích + lượt xem trong dữ liệu (hoặc 'thử nghiệm')", "vi_sao_ban_duoc": "vì sao khiến người xem mua"}} ],
 "ban_chay": {{"nhan_xet": "3-4 câu từ số liệu sàn: kiểu bán chạy, chất liệu, dịp mặc, khoảng giá",
     "kieu_lap_lai": ["..."], "chat_lieu": ["..."], "khoang_gia": "vd 150.000-250.000đ",
     "khoang_trong": "nội dung / sản phẩm còn thiếu mà shop có thể khác biệt"}},
 "kich_ban_video": [ 6-8 ý {{"ten": "tên ngắn", "dinh_dang": "loại định dạng (mục 2)", "cong_thuc": "tên công thức áp dụng",
     "nhan_vat": "vd: vợ 50 + chồng 55 / mẹ 55 + con gái 30 / 1 nữ 35 / 3 chị em bạn 45",
     "boi_canh": "bối cảnh cụ thể + ánh sáng", "cau_chuyen": "1-2 câu tình huống",
     "moc_3_giay": "hành động + câu nói 3 giây đầu", "dong_tac": "diễn biến 0-10 giây: từng nhân vật làm gì, camera làm gì",
     "loi_thoai": "30-40 chữ (2 người: Chồng: “...” Vợ: “...”)", "loi_moi_mua": "câu kêu gọi mua cuối video",
     "vi_sao": "vì sao ý này thu hút và giúp bán hàng",
     "bai_dang": "nội dung đăng kèm video (TikTok / Facebook): 2-4 câu ngắn — câu móc, lợi ích trang phục, lời mời nhắn tin / bình luận; KHÔNG nêu giá; có thể dùng 1-2 emoji",
     "hashtag_bai": ["5-8 hashtag hợp ý này"],
     "prompt_anh": "prompt tiếng Việt cho ChatGPT tạo ẢNH KHUNG HÌNH MỞ ĐẦU từ ẢNH PHÔI của shop (ảnh 1, ảnh 2... đính kèm): nhân vật nữ chính GIỮ NGUYÊN 100% trang phục phôi (kiểu, màu, chất vải, hoạ tiết, chi tiết); từng nhân vật khác: tuổi, giới, ngoại hình Việt / Á Đông, trang phục; tư thế giây 0; bối cảnh; ánh sáng; ảnh chụp thật; dọc 9:16; không chữ, không logo",
     "prompt_video": "PROMPT ĐẦY ĐỦ tiếng Việt, đúng 5 mục:\n1. KHÓA NHÂN VẬT & TRANG PHỤC – ảnh đầu vào là chuẩn tham chiếu tuyệt đối, giữ nguyên 100% khuôn mặt, tuổi, tóc, vóc dáng, trang phục, màu, chất vải của TỪNG nhân vật, không tự sinh vân / hoạ tiết, không thêm người\n2. HÀNH ĐỘNG – LIỀN MẠCH 10 GIÂY (theo dong_tac)\n3. BỐI CẢNH – giữ nguyên bối cảnh ảnh gốc, ánh sáng trung thực\n4. LỜI THOẠI – giọng từng nhân vật (tuổi, giới, vùng miền), nói rõ, khẩu hình khớp tiếng Việt, không vấp, không lặp câu, không nói chồng lên nhau, rồi từng câu thoại ghi người nói và đặt trong ngoặc kép “...” (đúng loi_thoai)\n5. CAMERA & YÊU CẦU – một cảnh liên tục, dọc 9:16, không biến dạng mặt / tay / trang phục, không thêm người, chữ, phụ đề, logo, nhạc nền"}} ],
 "nguoi_mau_boi_canh": [ 4-5 mục ảnh quảng cáo (không cần video) ĐA DẠNG như trên — ít nhất 3 mục có 2-3 nhân vật, có nam, có người mẫu trẻ —
     {{"ten": "...", "nhan_vat": "...", "nguoi_mau": "ngoại hình từng nhân vật + trang phục", "boi_canh": "...", "vi_sao": "...",
     "bai_dang": "nội dung đăng kèm ảnh 2-4 câu, không nêu giá", "hashtag_bai": ["5-8 hashtag"],
     "prompt_anh": "prompt tiếng Việt tạo ảnh từ ẢNH PHÔI (ảnh 1...): nhân vật nữ chính giữ 100% trang phục phôi; các nhân vật khác; tư thế, tương tác; bối cảnh; ảnh chụp thật; dọc 9:16; không chữ / logo"}} ],
 "mau_quan_ao": [ 2-3 mục {{"ten": "kiểu đồ nên làm thêm", "mo_ta": "...", "chat_lieu": "...", "mau_sac": ["..."], "vi_sao": "dẫn chứng",
     "prompt_anh_y_tuong": "prompt tiếng Việt cho ChatGPT tạo ẢNH Ý TƯỞNG kiểu đồ này, người mẫu Việt, dọc 9:16, không chữ / logo"}} ],
 "mau_sac_hot": ["..."],
 "danh_gia_san_pham": {{"diem_ban_hang": ["3-5 điểm bán hàng của CHÍNH sản phẩm shop (chỉ khi có SẢN PHẨM CỦA SHOP, không thì [])"],
     "so_voi_thi_truong": "...", "khach_muc_tieu": "ai mua (tự mặc / chồng, con mua tặng...), dịp nào", "dinh_vi": "nên nói về sản phẩm thế nào"}},
 "tu_khoa_goi_y": ["8-12 cụm từ người Việt hay gõ tìm khi mua kiểu đồ này"],
 "hashtag": ["8-12 hashtag"],
 "tieu_de_goi_y": ["5 câu mở đầu / tiêu đề bắt mắt"],
 "luu_y": ["điều nên tránh với người xem / người mua Việt"]}}
Chỉ trả JSON hợp lệ."""


def log(*a):
    print(*a, flush=True)


def y_tuong_cu(out, so_lan=6):
    """Tên người mẫu / bối cảnh / kịch bản đã gợi ý ở các lần phân tích gần đây (đọc goi_y.json trên Drive) — để không lặp."""
    goc = os.path.dirname(os.path.dirname(os.path.abspath(out)))           # .../xu_huong
    ds = sorted(glob.glob(os.path.join(goc, "*", "*", "goi_y.json")), key=os.path.getmtime, reverse=True)
    ten = []
    for f in [x for x in ds if os.path.dirname(x) != os.path.abspath(out)][:so_lan]:
        try:
            g = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        ten += [m.get("ten", "") for m in g.get("nguoi_mau_boi_canh", []) + g.get("kich_ban_video", []) + g.get("kieu_video", [])]
    return [t for t in dict.fromkeys(ten) if t][:30]


def khoi_kinh_nghiem(f, out):
    """Khối kinh nghiệm của shop (từ máy chủ) + ý tưởng đã gợi ý gần đây."""
    kn = open(f, encoding="utf-8").read().strip() if f and os.path.exists(f) else "KINH NGHIỆM CỦA SHOP: (chưa có)"
    cu = y_tuong_cu(out)
    if cu:
        kn += "\n- Ý tưởng đã gợi ý gần đây (KHÔNG lặp lại y hệt): " + "; ".join(cu)
    return kn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chu_de"); ap.add_argument("--out", required=True)
    ap.add_argument("--anh", action="append", default=[], help="ảnh SẢN PHẨM của shop cần phân tích (lặp lại cho nhiều ảnh)")
    ap.add_argument("--ten-anh", action="append", default=[], help="tên ảnh trong thư viện web (theo thứ tự --anh)")
    ap.add_argument("--kinh-nghiem", default=None, help="file khối kinh nghiệm của shop (máy thợ lấy từ máy chủ)")
    ap.add_argument("--so", type=int, default=30); ap.add_argument("--top", type=int, default=10); ap.add_argument("--khung", type=int, default=6)
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "chu_de.txt"), "w", encoding="utf-8").write(a.chu_de)
    # 1. từ khoá
    log(f"1/4 ChatGPT nghĩ từ khoá cho chủ đề: {a.chu_de}")
    anh_sp = [os.path.abspath(x) for x in a.anh if os.path.exists(x)]
    if anh_sp:
        log(f"   có {len(anh_sp)} ảnh sản phẩm của shop -> ChatGPT xem ảnh, nhận diện sản phẩm")
        cd_goi_y = "" if a.chu_de.startswith("Mẫu ") else f'\nChủ đề / ghi chú của tôi: "{a.chu_de}".'
        kq, _ = hoi(Q_TU_KHOA_ANH.format(CD=cd_goi_y), anh=anh_sp, cho=300, log=log)
    else:
        kq, _ = hoi(Q_TU_KHOA.format(CD=a.chu_de), cho=240, log=log)
    tk = doc_json(kq)
    sp_shop = tk.get("san_pham") if anh_sp else None
    if sp_shop:
        log("   sản phẩm:", sp_shop.get("ten"), "·", sp_shop.get("kieu_dang", "")[:80])
    json.dump(tk, open(os.path.join(out, "tu_khoa.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("   từ khoá:", ", ".join(tk.get("tu_khoa", [])))
    loc = "|".join(re.escape(w.strip().lower()) for w in tk.get("loc", []) if w.strip()) or None
    # 2. dữ liệu thật
    log("2/4 Thu thập YouTube Shorts + Google Trends (vài phút)...")
    cmd = [sys.executable, os.path.join(HERE, "phan_tich_xu_huong.py"), "--tu-khoa", *tk["tu_khoa"], "--so", str(a.so), "--top", str(a.top),
           "--khung", str(a.khung), "--out", out]
    if loc:
        cmd += ["--loc", loc]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    for line in p.stdout.splitlines():
        log("   " + line)
    bc = os.path.join(out, "bao_cao.md")
    if not os.path.exists(bc):
        raise SystemExit("Không tạo được báo cáo xu hướng: " + p.stderr[-300:])
    # ảnh tổng hợp các dải khung hình (gửi kèm cho ChatGPT xem kiểu dáng)
    dai = sorted(glob.glob(os.path.join(out, "khung", "*.jpg")))
    th = os.path.join(out, "tong_hop.jpg")
    if dai:
        args = sum([["-i", d] for d in dai], [])
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex",
                        "".join(f"[{i}:v]scale=1280:-2[v{i}];" for i in range(len(dai))) + "".join(f"[v{i}]" for i in range(len(dai))) +
                        f"vstack=inputs={len(dai)}" if len(dai) > 1 else "[0:v]scale=1280:-2", th])
    # 3. sàn TMĐT + TikTok (lỗi ở bước này không làm hỏng cả lần phân tích)
    log("3/4 Sản phẩm bán chạy trên sàn (Lazada / Tiki) + video TikTok...")
    san_md = ""
    try:
        sp = san_tmdt.chay(tk["tu_khoa"], out, so_tu=3)
        san_md = san_tmdt.markdown(sp)
        open(bc, "a", encoding="utf-8").write("\n\n" + san_md)
    except Exception as e:
        log("   bỏ qua dữ liệu sàn:", str(e)[:200])
    # 4. gợi ý
    log("4/4 ChatGPT tổng hợp: bán chạy, người mẫu + bối cảnh, kịch bản video, prompt...")
    bao_cao = open(bc, encoding="utf-8").read()
    yt = bao_cao.replace(san_md, "") if san_md else bao_cao
    du_lieu = yt[:9000] + ("\n\n" + san_md[:7000] if san_md else "")
    anh = [f for f in (th, os.path.join(out, "san_pham.jpg")) if os.path.exists(f)]
    kn = khoi_kinh_nghiem(a.kinh_nghiem, out)
    open(os.path.join(out, "kinh_nghiem.txt"), "w", encoding="utf-8").write(kn)
    khoi_sp = ""
    if sp_shop:
        khoi_sp = ("\nSẢN PHẨM CỦA SHOP (ảnh đính kèm cuối cùng — ảnh thật, đây là mẫu cần bán): "
                   + json.dumps(sp_shop, ensure_ascii=False) +
                   "\n=> MỌI gợi ý (người mẫu + bối cảnh, kịch bản video, lời thoại, từ khoá) phải dành cho CHÍNH sản phẩm này, nêu đúng "
                   "chi tiết thấy trong ảnh (không bịa chất liệu / giá). prompt_anh dùng ảnh sản phẩm này làm ẢNH PHÔI (ảnh 1"
                   + (", ảnh 2..." if len(anh_sp) > 1 else "") + "). mau_quan_ao: gợi ý 2-3 biến thể / mẫu bổ sung hợp xu hướng.\n")
        anh = anh + anh_sp
    kq, url = hoi(Q_GOI_Y.format(CD=sp_shop.get("ten") if sp_shop else a.chu_de, BAO_CAO=du_lieu, KINH_NGHIEM=kn, SAN_PHAM=khoi_sp),
                  anh=anh, cho=900, log=log)
    gy = doc_json(kq); gy["chu_de"] = a.chu_de; gy["chat"] = url
    if sp_shop:
        gy["san_pham_shop"] = sp_shop; gy["anh"] = a.ten_anh[:len(anh_sp)]
        gy["chu_de"] = sp_shop.get("ten") or a.chu_de
    json.dump(gy, open(os.path.join(out, "goi_y.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = [f"# Gợi ý — {a.chu_de}", "", gy.get("tom_tat", ""), "", "## Mẫu quần áo nên làm"]
    for m in gy.get("mau_quan_ao", []):
        L += [f"### {m.get('ten')}", f"- Mô tả: {m.get('mo_ta')}", f"- Chất liệu: {m.get('chat_lieu')}", f"- Màu: {', '.join(m.get('mau_sac', []))}",
              f"- Vì sao: {m.get('vi_sao')}", ""]
    if sp_shop:
        d = gy.get("danh_gia_san_pham") or {}
        L = L[:4] + ["## Sản phẩm của shop", f"{sp_shop.get('ten')} — {sp_shop.get('kieu_dang', '')}",
                     *[f"- Điểm bán hàng: {x}" for x in d.get("diem_ban_hang", [])], f"- So với thị trường: {d.get('so_voi_thi_truong', '')}",
                     f"- Khách mục tiêu: {d.get('khach_muc_tieu', '')}", f"- Định vị: {d.get('dinh_vi', '')}", ""] + L[4:]
    bc_ = gy.get("ban_chay") or {}
    if bc_:
        L = L[:4] + ["## Bán chạy trên sàn", bc_.get("nhan_xet", ""), f"- Kiểu lặp lại: {', '.join(bc_.get('kieu_lap_lai', []))}",
                     f"- Chất liệu: {', '.join(bc_.get('chat_lieu', []))}", f"- Khoảng giá: {bc_.get('khoang_gia', '')}",
                     f"- Khoảng trống để khác biệt: {bc_.get('khoang_trong', '')}", ""] + L[4:]
    L += ["## Màu đang hot", ", ".join(gy.get("mau_sac_hot", [])), "", "## Người mẫu + bối cảnh"]
    for m in gy.get("nguoi_mau_boi_canh", []):
        L += [f"### {m.get('ten')} ({m.get('nhan_vat', '1 nữ')})", f"- Người mẫu: {m.get('nguoi_mau')}", f"- Bối cảnh: {m.get('boi_canh')}", f"- Vì sao: {m.get('vi_sao')}",
              f"- Prompt ảnh: {m.get('prompt_anh')}", ""]
    if gy.get("cong_thuc_thang"):
        L += ["## Công thức nội dung thắng"]
        for c in gy["cong_thuc_thang"]:
            L += [f"### {c.get('ten')}", c.get("mo_ta", ""), f"- Dẫn chứng: {c.get('dan_chung', '')}", f"- Vì sao bán được: {c.get('vi_sao_ban_duoc', '')}", ""]
    L += ["## Ý tưởng video"]
    for v in gy.get("kich_ban_video", []):
        L += [f"### {v.get('ten')} ({v.get('nhan_vat', '1 nữ')})", f"- Định dạng: {v.get('dinh_dang', '')} · công thức: {v.get('cong_thuc', '')}",
              f"- Bối cảnh: {v.get('boi_canh', '')}", f"- Câu chuyện: {v.get('cau_chuyen', '')}", f"- Móc 3 giây: {v.get('moc_3_giay')}",
              f"- Động tác: {v.get('dong_tac')}", f"- Lời thoại: {v.get('loi_thoai')}", f"- Mời mua: {v.get('loi_moi_mua', '')}",
              f"- Vì sao: {v.get('vi_sao')}", "", "Prompt ảnh (khung hình mở đầu):", "```", v.get("prompt_anh", ""), "```",
              "Prompt video:", "```", v.get("prompt_video", ""), "```", ""]
    for v in gy.get("kieu_video", []):
        L += [f"### {v.get('ten')}", v.get("mo_ta", ""), f"- Lời mẫu: {v.get('loi_mau')}", ""]
    if gy.get("tu_khoa_goi_y"):
        L += ["## Từ khoá gợi ý", ", ".join(gy["tu_khoa_goi_y"]), ""]
    L += ["## Hashtag", " ".join(gy.get("hashtag", [])), "", "## Tiêu đề gợi ý", *[f"- {t}" for t in gy.get("tieu_de_goi_y", [])],
          "", "## Lưu ý", *[f"- {t}" for t in gy.get("luu_y", [])], "", "Dữ liệu gốc: bao_cao.md"]
    open(os.path.join(out, "goi_y.md"), "w", encoding="utf-8").write("\n".join(L))
    log("XONG:", os.path.join(out, "goi_y.md"))


if __name__ == "__main__":
    main()
