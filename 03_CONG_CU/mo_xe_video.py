#!/usr/bin/env python3
r"""
PHÂN TÍCH VIDEO MẪU -> prompt ảnh + prompt video TÁI HIỆN SÁT video mẫu cho shop (việc 'mau_video' của 07_WEB).
  python mo_xe_video.py (--link URL | --file video.mp4) --out THU_MUC [--kinh-nghiem kn.txt]
Link: Facebook reel / video, TikTok, YouTube (Shorts), Instagram... (yt-dlp, chỉ video công khai). File: video người dùng tải lên.
Các bước:
  1. Lấy các khung hình ĐẦU video (≈ 4 giây đầu), đo độ nét (phương sai Laplace) -> chọn 3 khung NÉT nhất, không mờ / nhoè, cách nhau ≥ 0,5 giây
  2. Lưới 12 khung hình cả video (chuyển động, máy quay) + cắt cảnh + lời thoại (whisper) + caption
  3. ChatGPT xem 3 khung nét + lưới -> mô tả bố cục, tư thế, bối cảnh, máy quay, lời; viết prompt ảnh (dùng khung gốc làm ẢNH THAM CHIẾU bố cục)
     + prompt video (cùng chuyển động, cùng máy quay, lời thoại sát lời gốc), độ dài theo video gốc
Ra THU_MUC: video.*, luoi.jpg, khung_1..3.jpg (3 khung nét, theo thời gian), loi.txt, ket_qua.json
"""
import argparse, json, os, re, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
from hoi_chatgpt import hoi, doc_json                    # noqa: E402
WPY = os.path.join(DIR, "tach_nen_env", "Scripts", "python.exe")     # faster-whisper

Q = """Bạn là đạo diễn video quảng cáo + trưởng nhóm marketing nội dung của một shop thời trang (khách MUA là nữ 40-60 tuổi ở Việt Nam).
Shop muốn TÁI HIỆN SÁT video mẫu dưới đây (nguồn: <NGUON>) với sản phẩm của shop: cùng bố cục, cùng tư thế, cùng chuyển động, cùng máy quay, cùng bối cảnh, lời thoại sát lời gốc.
Ảnh đính kèm: ảnh 1-3 = 3 khung hình NÉT nhất ở đầu video (theo thứ tự thời gian, giây <KHUNG_T>); ảnh cuối = lưới 12 khung hình cả video (trái -> phải, trên -> dưới).
THÔNG TIN: dài <DUR> giây, khổ <KHO>, cắt cảnh <SO_CAT> lần<CAT>.
TIÊU ĐỀ / CAPTION GỐC: <CAP>
LỜI THOẠI GỐC (máy nghe, có thể sai chính tả; mốc giây):
<LOI>

<KINH_NGHIEM>

YÊU CẦU QUAN TRỌNG:
1. Quan sát THẬT KỸ khung hình: vị trí người trong khung (giữa / lệch trái / lệch phải), khoảng cách máy (toàn thân / trung cảnh / cận), tư thế từng tay, hướng người,
   đồ vật trên tay (điện thoại, túi...), đồ vật xung quanh (bàn, áo gấp, kệ, giá treo, hoa...), kệ / giá phía sau treo gì (nếu là CÙNG MẪU trang phục nhiều màu thì ghi rõ
   "cùng mẫu trang phục của shop (trong ảnh phôi) với các màu khác"), màu tường, sàn, ánh sáng.
2. Máy quay: ghi CHÍNH XÁC video gốc có zoom / lia / đẩy máy hay không. Nếu máy đứng yên thì prompt video phải ghi "máy quay cố định hoàn toàn, KHÔNG zoom, KHÔNG lia, KHÔNG rung".
3. prompt_anh (gửi ChatGPT tạo ẢNH KHUNG HÌNH ĐẦU, dọc 9:16, photorealistic): khi tạo, shop gửi kèm ẢNH PHÔI trang phục của shop + 1 ẢNH THAM CHIẾU BỐ CỤC (khung hình
   của video mẫu). Prompt phải viết rõ: "Trong các ảnh đính kèm có 1 ẢNH THAM CHIẾU BỐ CỤC — khung hình video mẫu: <mô tả ngắn để nhận ra ảnh đó>. Chỉ lấy từ ảnh này: bố cục,
   góc máy, khoảng cách, vị trí và tư thế nhân vật, đồ vật, bối cảnh, ánh sáng. KHÔNG lấy khuôn mặt, KHÔNG lấy trang phục của người trong ảnh tham chiếu. Các ảnh còn lại là
   ẢNH PHÔI trang phục của shop: nhân vật nữ chính mặc ĐÚNG trang phục đó (giữ nguyên 100% màu, chất liệu, phom dáng, chi tiết)". Mô tả lại đầy đủ bố cục + bối cảnh bằng chữ.
   Tư thế phải TỰ NHIÊN, đang chuyển động dở như một khoảnh khắc trong video (trọng tâm dồn một chân, vai thả lỏng, hơi nghiêng người, tay đang làm đúng động tác như khung gốc,
   ánh mắt có hồn) — TRÁNH đứng thẳng đơ, hai tay buông thẳng, tạo dáng chụp ảnh thẻ. Khuôn mặt người Việt mới hoàn toàn, độ tuổi theo video gốc. Không chữ, không logo.
4. prompt_video (gửi Google Flow tạo video TỪ ảnh khung đầu, 1 cảnh liên tục, dài <GIAY> giây): mô tả chuyển động theo từng mốc giây GIỐNG video gốc (tay, đầu, người, đồ vật),
   máy quay đúng như mục 2, "giữ nguyên bối cảnh và đồ vật như ảnh đầu vào, KHÔNG thêm kệ, giá đồ, sản phẩm, người khác", giọng nói (vùng miền, độ tuổi, cảm xúc, tốc độ
   như video gốc), mục LỜI THOẠI trong ngoặc kép “...”. Chỉ hình + giọng nói (không nhạc, không chữ, không phụ đề, không logo).
5. LỜI THOẠI giữ SÁT lời gốc: GIỮ ĐỦ SỐ CÂU và THỨ TỰ câu như lời gốc, mỗi câu giữ nguyên cấu trúc, cách xưng hô (các bác / các chị / em...) và phần lớn từ ngữ.
   Chỉ thay đúng CỤM bắt buộc phải thay, phần còn lại của câu giữ nguyên:
   - con số giá / mức khuyến mãi -> ý chung (vd "toàn tiền triệu" -> "khá cao", "sale giá siêu hời" -> "có ưu đãi rất hời")
   - con số màu / size / cân nặng không chắc đúng với sản phẩm shop -> nói chung ("có năm màu" -> "có nhiều màu", "đủ size tới bảy mươi ký" -> "đủ cỡ cho các chị")
   - từ hay bị đọc sai -> viết cách khác (linen -> li-nen, sale -> xả giá, phom -> form, size -> cỡ), số viết bằng chữ
   - câu bị cắt / nghe không rõ ở cuối -> hoàn thiện ngắn gọn theo đúng ý
   Không thêm câu mới, không bỏ câu, không bịa chất liệu cụ thể (chỉ giữ nhận xét cảm giác như "mềm mịn" nếu lời gốc có). Độ dài vừa <GIAY> giây (~4,5 chữ / giây).
Trả về đúng 1 JSON (tiếng Việt):
{"ten_mau": "tên ngắn cho mẫu này (≤ 8 chữ)",
 "tom_tat": "video mẫu nói / làm gì, 1-2 câu",
 "vi_sao_thu_hut": ["3-5 lý do cụ thể"],
 "dinh_dang": "...", "moc_3_giay": "...", "nhan_vat": "...",
 "bo_cuc": "vị trí người trong khung, khoảng cách máy, tư thế mở đầu",
 "boi_canh": "bối cảnh + đồ vật + kệ phía sau, chi tiết",
 "may_quay": "cố định / zoom / lia... chính xác theo video gốc",
 "dong_tac": "chuyển động theo thời gian",
 "cau_truc": [{"giay": "0-3", "canh": "hình ảnh / động tác", "loi": "lời"}],
 "loi_thoai_goc": "lời thoại gốc đã sửa chính tả",
 "loi_thoai_moi": "lời thoại dùng cho video của shop (sát lời gốc, đã sửa theo mục 5)",
 "khung_tham_chieu": 1,
 "prompt_anh": "...",
 "prompt_video": "...",
 "bai_dang": "nội dung đăng kèm, 2-4 câu, lời mời mua nhẹ",
 "hashtag": ["5-8 hashtag"],
 "luu_y": ["điểm cần chú ý khi làm lại"]}
("khung_tham_chieu" = số thứ tự 1-3 của khung NÉT phù hợp nhất làm ảnh tham chiếu bố cục cho khung hình đầu.)"""


def chay(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def tai_link(link, out):
    print("Đang tải video từ link (yt-dlp)...", flush=True)
    r = chay([sys.executable, "-m", "yt_dlp", "-f", "best[ext=mp4][height<=1920]/best[ext=mp4]/best", "--no-playlist",
              "--max-filesize", "400M", "-o", os.path.join(out, "video.%(ext)s"), "--write-info-json",
              "--print", "after_move:filepath", "--no-simulate", link])
    if r.returncode or not r.stdout.strip():
        raise SystemExit("Không tải được video từ link (video riêng tư / cần đăng nhập / link không phải 1 video). "
                         "Cách khác: tải video về máy rồi bấm 'Tải video lên'. Chi tiết: " + (r.stderr.strip()[-300:] or "?"))
    f = r.stdout.strip().splitlines()[-1]
    j = os.path.join(out, "video.info.json")
    info = json.load(open(j, encoding="utf-8")) if os.path.exists(j) else {}
    print(f"Đã tải: {os.path.basename(f)} ({os.path.getsize(f) // 1024} KB) · {info.get('extractor_key', '')} · {info.get('uploader') or ''}", flush=True)
    return f, info


def thong_so(f):
    r = chay(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", f])
    j = json.loads(r.stdout or "{}"); s = (j.get("streams") or [{}])[0]
    return float((j.get("format") or {}).get("duration") or 0), s.get("width"), s.get("height")


def do_net(path):
    """Độ nét ảnh: phương sai của Laplace trên ảnh xám (mờ / nhoè -> thấp). Ảnh quá tối / quá sáng -> 0."""
    import numpy as np
    from PIL import Image
    g = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    if g.mean() < 25 or g.mean() > 235:
        return 0.0
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def chon_khung_net(f, dur, out, so=3):
    """Khung hình đầu video (≈ 4 giây đầu, 6 khung / giây) -> 3 khung nét nhất, cách nhau ≥ 0,5 giây -> khung_1..3.jpg (theo thời gian)."""
    tam = os.path.join(out, "_ung_vien"); os.makedirs(tam, exist_ok=True)
    het = min(dur, max(4.0, min(6.0, dur * 0.5)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", f"{het:.2f}", "-i", f, "-vf", "fps=6,scale=360:-2", os.path.join(tam, "%03d.jpg")], check=True)
    ds = sorted(x for x in os.listdir(tam) if x.endswith(".jpg"))
    diem = sorted(((do_net(os.path.join(tam, x)), (int(x[:3]) - 1) / 6 + 1 / 12) for x in ds), reverse=True)
    chon = []
    for d, t in diem:
        if d > 0 and all(abs(t - c) >= 0.5 for c in chon):
            chon.append(t)
        if len(chon) == so:
            break
    chon = sorted(chon) or [min(0.4, dur / 4)]
    for i, t in enumerate(chon, 1):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", f, "-frames:v", "1", "-vf", "scale='min(1080,iw)':-2",
                        "-q:v", "2", os.path.join(out, f"khung_{i}.jpg")], check=True)
    for x in ds:
        os.remove(os.path.join(tam, x))
    os.rmdir(tam)
    print(f"Chọn {len(chon)} khung nét nhất ở đầu video: giây {', '.join(f'{t:.1f}' for t in chon)} (trong {len(ds)} khung)", flush=True)
    return [round(t, 2) for t in chon]


def nghe_loi(f):
    if not os.path.exists(WPY):
        return ""
    print("Đang nghe lời thoại (whisper)...", flush=True)
    code = ("import subprocess,sys,numpy as np\nfrom faster_whisper import WhisperModel\n"
            "raw=subprocess.run(['ffmpeg','-v','error','-i',sys.argv[1],'-f','f32le','-ac','1','-ar','16000','-'],capture_output=True).stdout\n"
            "x=np.frombuffer(raw,np.float32)\n"
            "segs,_=WhisperModel('medium',device='cpu',compute_type='int8').transcribe(x,language='vi',vad_filter=True)\n"
            "print('\\n'.join(f'{s.start:5.1f}-{s.end:5.1f}  {s.text.strip()}' for s in segs))")
    return chay([WPY, "-c", code, f], env=dict(os.environ, PYTHONIOENCODING="utf-8")).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--link"); ap.add_argument("--file"); ap.add_argument("--out", required=True)
    ap.add_argument("--kinh-nghiem")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.link:
        f, info = tai_link(a.link, a.out)
        nguon = f"{info.get('extractor_key') or 'link'} — {a.link}"
    elif a.file and os.path.exists(a.file):
        f, info, nguon = a.file, {}, "video người dùng tải lên"
    else:
        raise SystemExit("Thiếu --link hoặc --file")
    dur, w, h = thong_so(f)
    if not dur:
        raise SystemExit("File không phải video đọc được")
    print(f"Video dài {dur:.1f} giây, khổ {w}x{h}", flush=True)
    khung_t = chon_khung_net(f, dur, a.out)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-vf", f"fps={12 / dur:.5f},scale=260:-1,tile=4x3", "-frames:v", "1",
                    os.path.join(a.out, "luoi.jpg")], check=True)
    sc = chay(["ffmpeg", "-i", f, "-filter:v", "select='gt(scene,0.3)',showinfo", "-f", "null", "-"]).stderr
    cuts = [round(float(x), 1) for x in re.findall(r"pts_time:([\d.]+)", sc)]
    loi = nghe_loi(f)
    open(os.path.join(a.out, "loi.txt"), "w", encoding="utf-8").write(loi)
    print("Lời thoại: " + (loi.replace("\n", " | ")[:300] if loi else "(không có lời)"), flush=True)
    cap = " ".join(x for x in (info.get("title"), info.get("description")) if x)[:1200] or "(không có)"
    kn = open(a.kinh_nghiem, encoding="utf-8").read() if a.kinh_nghiem and os.path.exists(a.kinh_nghiem) else ""
    giay = max(4, min(15, round(dur)))
    p = (Q.replace("<NGUON>", nguon).replace("<KHUNG_T>", ", ".join(f"{t:.1f}" for t in khung_t)).replace("<DUR>", f"{dur:.1f}")
         .replace("<KHO>", f"{w}x{h}").replace("<SO_CAT>", str(len(cuts))).replace("<CAT>", f" tại giây {', '.join(map(str, cuts[:15]))}" if cuts else "")
         .replace("<CAP>", cap).replace("<LOI>", loi or "(video không có lời nói)").replace("<KINH_NGHIEM>", kn).replace("<GIAY>", str(giay)))
    anh = [os.path.join(a.out, f"khung_{i}.jpg") for i in range(1, len(khung_t) + 1)] + [os.path.join(a.out, "luoi.jpg")]
    print("Đang hỏi ChatGPT phân tích video + viết prompt tái hiện...", flush=True)
    tl, url = hoi(p, anh, cho=600, log=lambda s: print(s, flush=True))
    try:
        kq = doc_json(tl)
    except Exception:
        raise SystemExit("ChatGPT trả lời không đúng JSON: " + tl[:300])
    try:
        kq["khung_tham_chieu"] = max(1, min(len(khung_t), int(kq.get("khung_tham_chieu") or 1)))
    except (TypeError, ValueError):
        kq["khung_tham_chieu"] = 1
    kq["giay_de_xuat"] = giay
    kq["dung_anh_tham_chieu"] = True             # prompt_anh viết cho kiểu: ảnh phôi + 1 ảnh tham chiếu bố cục
    kq["_nguon"] = {"link": a.link or "", "nen_tang": info.get("extractor_key") or "", "tac_gia": info.get("uploader") or "",
                    "tieu_de": (info.get("title") or "")[:200], "giay": round(dur, 1), "kho": f"{w}x{h}", "cat_canh": cuts[:30],
                    "khung_t": khung_t, "loi_nghe": loi[:3000], "chat": url}
    json.dump(kq, open(os.path.join(a.out, "ket_qua.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("XONG phân tích: " + str(kq.get("ten_mau") or "") + " — " + str(kq.get("tom_tat") or "")[:200], flush=True)


if __name__ == "__main__":
    main()
