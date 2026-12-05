#!/usr/bin/env python3
r"""
TẠO VIDEO TRÊN GOOGLE FLOW (gói Google AI Pro, trừ CREDIT gói — không trừ tiền thẻ) bằng cách điều khiển Chrome riêng.
Chuẩn bị: chạy C:\MaketingOutfit\MO_CHROME_VEO.bat (lần đầu đăng nhập Google 1 lần trong cửa sổ đó).
Dùng (trong thư mục video):
  python ..\..\03_CONG_CU\gen_flow.py --prompt 01_kich_ban\prompt_flow.txt --anh 03_hinh\khung\rong.png --giay 10 --out 03_hinh\clip_flow\F1.mp4
    [--model "Omni 1.2 Flash" | "Omni 1.1 Flash" | "Veo 3.1 - Lite" | "Veo 3.1 - Fast" | "Veo 3.1 - Quality"]
    [--ti-le 9:16 | 16:9] [--res 720p | 360p (chỉ Omni)] [--xuat 1080p | 720p (chất lượng tải về; 1080p = Flow tăng độ phân giải, +2 tín dụng)] [--thu]  (--thu: điền sẵn, KHÔNG bấm tạo)
  Độ dài: Omni 1.2 = 3..15 giây (thanh trượt) · Omni 1.1 = 4/6/8/10 giây · Veo 3.1 = cố định 8 giây (không chọn).
Kinh nghiệm (M005, 30/11/2026):
  - Omni 1.2 Flash trên Flow: 3-15s, 10s = 30 credit, 15s = 60 credit; ảnh đính kèm = "thành phần" (tham chiếu, không phải khung đầu).
  - Model nói NHANH (~4,8 chữ/giây) và LẶP câu cuối để lấp đầy thời lượng -> đặt giay ≈ số chữ / 4,5 (vd 50 chữ -> 11s).
  - Video Flow gói Pro có DẤU ✦ nhỏ góc phải dưới (watermark AI của Google) -> khác bản API (không có dấu).
  - Điều khoản Google không cho tự động hóa giao diện: chạy từng clip, không tạo hàng loạt.
"""
import argparse, os, re, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
CDP = os.environ.get("CDP", "http://127.0.0.1:9340")   # Chrome của máy thợ (mỗi tài khoản 1 cổng)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True); ap.add_argument("--anh", action="append", default=[])
    ap.add_argument("--giay", type=int, default=10); ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Omni 1.2 Flash"); ap.add_argument("--res", default="720p")
    ap.add_argument("--ti-le", default="9:16", choices=["9:16", "16:9"]); ap.add_argument("--xuat", default="1080p", choices=["720p", "1080p"])
    ap.add_argument("--thu", action="store_true")
    a = ap.parse_args()
    P = open(a.prompt, encoding="utf-8").read().strip()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.connect_over_cdp(CDP)
        except Exception:
            raise SystemExit("Chưa mở Chrome điều khiển: chạy MO_CHROME_VEO.bat rồi thử lại.")
        ctx = b.contexts[0]
        if not any(k["name"] in ("SID", "__Secure-1PSID") for k in ctx.cookies()):
            raise SystemExit("Chrome điều khiển chưa đăng nhập Google: đăng nhập trong cửa sổ đó rồi thử lại.")
        pg = ctx.new_page()
        pg.set_viewport_size({"width": 1600, "height": 1000})   # cố định khung trang: không phụ thuộc cửa sổ / màn hình
        try:
            pg.goto("https://flow.google.com/?hl=vi", wait_until="domcontentloaded"); pg.wait_for_timeout(5000)   # ?hl=vi: ép giao diện tiếng Việt (tài khoản Google để tiếng Anh vẫn bấm đúng nút)
            pg.get_by_text("Dự án mới").click(); pg.wait_for_timeout(6000)
            bd = pg.get_by_role("button", name="Bắt đầu", exact=True)
            if bd.count():
                bd.first.click(); pg.wait_for_timeout(1000)
            # cài đặt: Video · 9:16 · model · độ phân giải · độ dài · x1
            pg.get_by_role("button", name="Điều kiện kích hoạt cài đặt").click(); pg.wait_for_timeout(1500)
            pg.get_by_role("radio", name="Video", exact=False).filter(has_text="videocam").click(); pg.wait_for_timeout(1000)
            pg.get_by_role("radio", name=a.ti_le).click()
            pg.get_by_role("button", name="Chọn nhóm mô hình").click(); pg.wait_for_timeout(1000)
            pg.get_by_role("menuitem", name=a.model).first.click(); pg.wait_for_timeout(1000)
            if pg.get_by_role("radio", name=a.res, exact=True).count():
                pg.get_by_role("radio", name=a.res, exact=True).click()
            s = pg.get_by_label("Độ dài")
            if s.count():
                s.fill(str(min(15, max(3, a.giay)) - 3)); pg.wait_for_timeout(600)      # Omni 1.2: thanh trượt 0..12 = 3..15 giây
            elif pg.get_by_role("radio", name=f"{a.giay} giây", exact=True).count():   # Omni 1.1: 4 / 6 / 8 / 10 giây
                pg.get_by_role("radio", name=f"{a.giay} giây", exact=True).click(); pg.wait_for_timeout(500)
            elif pg.get_by_role("radio", name="giây").count():
                raise SystemExit(f"Model {a.model} không có độ dài {a.giay} giây — dừng, không bấm tạo.")
            else:
                a.giay = 8                                                       # Veo 3.1: cố định 8 giây
            pg.get_by_role("radio", name="x1", exact=True).click(); pg.wait_for_timeout(500)
            credit = pg.locator("a:has-text('tín dụng')").first.inner_text()
            pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
            cai_dat = pg.get_by_role("button", name="Điều kiện kích hoạt cài đặt").inner_text().replace("\n", " ")
            print(f"Cài đặt: {cai_dat} · {a.model} · tốn {credit} · tải về {a.xuat}", flush=True)
            # ảnh tham chiếu
            for anh in a.anh:
                pg.get_by_role("button", name="Thêm thành phần vào ô nhập câu lệnh").click(); pg.wait_for_timeout(1500)
                with pg.expect_file_chooser() as fc:
                    pg.get_by_role("button", name="Tải nội dung nghe nhìn lên").click()
                fc.value.set_files(os.path.abspath(anh))
                opt = pg.get_by_role("option").filter(has_text=os.path.basename(anh)).first
                for _ in range(60):
                    if "Đang tải lên" not in opt.inner_text():
                        break
                    pg.wait_for_timeout(1000)
                opt.click(); pg.wait_for_timeout(1500)
                pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
            tb = pg.get_by_role("textbox", name="Bạn muốn tạo những gì?")
            tb.click(); pg.keyboard.insert_text(P); pg.wait_for_timeout(800)
            gon = lambda x: " ".join(x.replace(" ", " ").split())   # ô nhập Flow bỏ dấu cách cuối dòng / gộp khoảng trắng
            if gon(tb.inner_text()) != gon(P):
                da, can = gon(tb.inner_text()), gon(P)
                i = next((k for k in range(min(len(da), len(can))) if da[k] != can[k]), min(len(da), len(can)))
                raise SystemExit(f"Prompt điền vào không khớp — dừng, không bấm tạo. Khác từ ký tự {i}: "
                                 f"ô Flow «{da[max(0, i - 30):i + 30]}» / prompt «{can[max(0, i - 30):i + 30]}»")
            if a.thu:
                print("--thu: đã điền sẵn trong Chrome, chưa bấm tạo."); return
            cu = pg.evaluate("() => [...document.querySelectorAll('video')].map(v => v.currentSrc || v.src).filter(Boolean)")
            pg.get_by_role("button", name="Bắt đầu tạo").click()
            du_an = pg.url                                   # bám ĐÚNG tab dự án vừa tạo (không lấy nhầm tab Flow cũ)
            print("Đã bấm tạo, đang chờ video... Dự án Flow:", du_an, flush=True)
        except BaseException:
            if not a.thu:          # lỗi trước khi bấm tạo -> đóng tab, không để tab Flow chồng chất
                try:
                    pg.close()
                except Exception:
                    pass
            raise
        # không gọi b.close(): với Chrome kết nối qua CDP, lệnh này đóng luôn tab Flow đang tạo video
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    subprocess.run([sys.executable, os.path.join(HERE, "_cho_flow.py"), a.out, du_an, "|".join(cu), str(a.giay), a.xuat], check=True)


if __name__ == "__main__":
    main()
