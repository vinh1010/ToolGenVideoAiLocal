r"""
Chờ video Flow tạo xong rồi tải về — gọi từ gen_flow.py:
  python _cho_flow.py <file ra .mp4> <url dự án Flow vừa tạo> <src video đã có trước khi bấm tạo, ngăn bởi |> [số giây yêu cầu] [1080p|720p]
Chỉ đọc ĐÚNG tab dự án vừa tạo, chỉ nhận video MỚI.
Flow (12/2026) không còn thẻ <video> trong lưới: video xong hiện dạng ảnh "Hình thu nhỏ của video đã tạo"
-> bấm mở trình chỉnh sửa -> nút "Tải nội dung nghe nhìn xuống" -> "720p Kích thước gốc".
Kiểm tra độ dài video khớp số giây yêu cầu (lệch > 1,5 giây = không nhận, tránh lấy nhầm video khác).
Xong / lỗi / hết giờ đều đóng tab.
"""
import sys, time, os, base64, re, subprocess
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

LOI = re.compile(r"(không thể|thất bại|failed|vi phạm|policy|đã xảy ra lỗi)[^\n]{0,120}", re.I)
JS_SRC = "() => [...document.querySelectorAll('video')].map(v => v.currentSrc || v.src || (v.querySelector('source')||{}).src).filter(Boolean)"
JS_BLOB = ("async (u) => { const r = await fetch(u); const b = new Uint8Array(await r.arrayBuffer()); let s='';"
           " for (let i=0;i<b.length;i+=32768) s += String.fromCharCode(...b.subarray(i,i+32768)); return btoa(s); }")
ANH_VIDEO = 'img[alt="Hình thu nhỏ của video đã tạo"]'
NUT_TAI = 'button[aria-label="Tải nội dung nghe nhìn xuống"]'


def ma_du_an(url):
    m = re.search(r"/project/([0-9a-f-]{36})", url or "")
    return m.group(1) if m else None


def do_dai(f):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                           capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except Exception:
        return None


def tai_qua_nut(pg, out, xuat="720p"):
    """Đang ở lưới dự án: bấm ảnh video mới nhất -> trình chỉnh sửa -> Tải xuống (720p gốc / 1080p tăng độ phân giải)."""
    pg.locator(ANH_VIDEO).first.click()
    pg.wait_for_timeout(5000)
    nut = pg.locator(NUT_TAI).first
    nut.wait_for(timeout=30000)
    if nut.get_attribute("aria-expanded") != "true":
        nut.click(); pg.wait_for_timeout(1500)
    muc = pg.locator("[role=menuitem]").filter(has_text=xuat)
    if not muc.count():
        print(f"Không có mục tải {xuat} -> tải 720p gốc", flush=True); muc = pg.locator("[role=menuitem]").filter(has_text="720p")
    # 1080p: Flow tăng độ phân giải trước khi tải (vài phút) -> chờ lâu hơn
    with pg.expect_download(timeout=180000 if xuat == "720p" else 900000) as d:
        muc.first.click()
    dl = d.value
    try:
        dl.save_as(out)
    except Exception as e:
        # tiến trình khác vừa nối CDP (vd máy thợ kiểm tra đăng nhập) đổi thư mục tải của Chrome sang thư mục tạm đã xoá
        # -> tải thẳng từ địa chỉ của bản tải (link Google hoặc blob trong trang)
        u = dl.url
        print("lưu bản tải lỗi (" + str(e).splitlines()[0][:80] + ") -> tải thẳng từ địa chỉ", flush=True)
        data = base64.b64decode(pg.evaluate(JS_BLOB, u)) if u.startswith("blob:") else pg.context.request.get(u, timeout=600000).body()
        if len(data) < 50000:
            raise RuntimeError(f"tải thẳng chỉ được {len(data)} byte — không phải video")
        open(out, "wb").write(data)


out = sys.argv[1]
du_an = ma_du_an(sys.argv[2] if len(sys.argv) > 2 else "")
cu = set(x for x in (sys.argv[3] if len(sys.argv) > 3 else "").split("|") if x)
giay = float(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] else None
xuat = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] else os.environ.get("FLOW_XUAT", "1080p")
t0 = time.time(); bao = set()
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(os.environ.get("CDP", "http://127.0.0.1:9340"))
    tabs = [x for x in b.contexts[0].pages if du_an and ma_du_an(x.url) == du_an]
    if not tabs and du_an and os.environ.get("FLOW_MO_LAI"):      # giam_sat.py lấy lại video: mở lại đúng dự án
        pg = b.contexts[0].new_page(); pg.set_viewport_size({"width": 1600, "height": 1000})
        pg.goto(f"https://flow.google.com/project/{du_an}?hl=vi", wait_until="domcontentloaded"); pg.wait_for_timeout(8000)
        tabs = [pg]
    if not tabs:
        raise SystemExit(f"Không thấy tab dự án Flow {du_an} — không tải (tránh lấy nhầm video của tab khác).")
    pg = tabs[-1]
    pg.set_viewport_size({"width": 1600, "height": 1000})   # cố định khung trang: không phụ thuộc cửa sổ / màn hình
    so_anh_cu = pg.locator(ANH_VIDEO).count()          # dự án mới -> thường 0
    if os.environ.get("FLOW_SO_ANH_CU"):                # chỉ dùng khi chạy thử trên dự án đã có video
        so_anh_cu = int(os.environ["FLOW_SO_ANH_CU"])
    xong = False; ly_do = ""; t_moi = None; bao_moi = False; lan_tai = 0
    while time.time() - t0 < 900:
        if ma_du_an(pg.url) != du_an:
            raise SystemExit("Tab Flow đã chuyển sang trang khác — dừng để không tải nhầm video.")
        moi = [s for s in pg.evaluate(JS_SRC) if s not in cu]
        try:
            if pg.locator(ANH_VIDEO).count() > so_anh_cu:   # ảnh thu nhỏ của video đã tạo -> nút Tải xuống (chọn được 1080p)
                if lan_tai >= 3:                          # đã bấm Tải xuống 3 lần đều lỗi -> dừng, không tải dồn dập
                    ly_do = "Bấm Tải xuống 3 lần đều không lưu được video — video vẫn nằm trong dự án Flow (link trong nhật ký), tải tay hoặc tạo lại"
                    break
                lan_tai += 1
                print(f"Flow đã tạo xong video -> mở và bấm Tải xuống {xuat} (lần {lan_tai})", flush=True)
                pg.wait_for_timeout(3000)
                tai_qua_nut(pg, out, xuat)
                xong = True
            elif moi:                                     # thẻ <video> (giao diện cũ / xem trước vừa tạo xong)
                t_moi = t_moi or time.time()
                if xuat != "720p" and time.time() - t_moi < 120:
                    if not bao_moi:                       # chờ ảnh thu nhỏ để tải đúng chất lượng đã chọn
                        bao_moi = True; print(f"Flow đã có video — chờ nút Tải xuống để lấy bản {xuat}", flush=True)
                else:
                    src = moi[0]
                    print("video mới:", src[:80] + ("" if xuat == "720p" else f" — không thấy nút Tải xuống sau 2 phút -> lấy bản gốc 720p (không phải {xuat})"), flush=True)
                    if src.startswith("blob:"):
                        open(out, "wb").write(base64.b64decode(pg.evaluate(JS_BLOB, src)))
                    else:
                        open(out, "wb").write(b.contexts[0].request.get(src).body())
                    xong = True
        except Exception as e:
            print("chưa tải được, thử lại:", str(e).splitlines()[0][:150], flush=True)
            try:
                pg.keyboard.press("Escape")
                if "/edit/" in pg.url:
                    pg.go_back(); pg.wait_for_timeout(4000)
            except Exception:
                pass
        if xong:
            dd = do_dai(out)
            if giay and dd and abs(dd - giay) > 1.5:
                ly_do = f"Video tải về dài {dd:.1f} giây, khác {giay:.0f} giây đã yêu cầu — không nhận (có thể lấy nhầm video khác)"
                os.replace(out, out + ".nghi_ngo.mp4"); xong = False
                break
            print(f"XONG sau {time.time() - t0:.0f}s -> {out} ({os.path.getsize(out) // 1024} KB" + (f", {dd:.1f} giây)" if dd else ")"))
            break
        m = LOI.search(pg.inner_text("body"))
        if m and m.group(0) not in bao:
            bao.add(m.group(0)); print("CÓ THÔNG BÁO:", m.group(0), flush=True)
        time.sleep(10)
    else:
        print("HẾT GIỜ chờ 15 phút")
    pg.screenshot(path=os.path.join(os.path.dirname(out), "flow_ket_qua.png"))
    pg.close()              # dự án vẫn lưu trong Flow, xem lại được trên flow.google.com
    if not xong:
        raise SystemExit(ly_do or "Không lấy được video từ Flow (xem ảnh flow_ket_qua.png trong thư mục làm việc)")
