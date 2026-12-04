#!/usr/bin/env python3
r"""
HỎI CHATGPT lấy câu trả lời dạng chữ / JSON (điều khiển Chrome riêng của MO_CHROME_VEO.bat, đã đăng nhập chatgpt.com).
  python hoi_chatgpt.py --prompt cau_hoi.txt [--anh hinh.jpg ...] --out tra_loi.txt
Prompt được tự thêm yêu cầu: đặt câu trả lời giữa 2 mốc BAT_DAU_KQ ... KET_THUC_KQ để đọc ra chính xác.
Dùng để: nghĩ từ khóa xu hướng, tổng hợp gợi ý mẫu quần áo / kiểu video từ báo cáo xu hướng (07_WEB tab Xu hướng).
"""
import argparse, os, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CDP = os.environ.get("CDP", "http://127.0.0.1:9340")   # Chrome của máy thợ (mỗi tài khoản 1 cổng)
MO, DONG = "BAT_DAU_KQ", "KET_THUC_KQ"
DANG_CHAY = '[data-testid="stop-button"], button[aria-label*="Dừng"], button[aria-label*="Stop"]'


def hoi(prompt, anh=(), cho=600, log=print):
    from playwright.sync_api import sync_playwright
    P = (prompt.strip() + f"\n\nQUAN TRỌNG: viết toàn bộ câu trả lời giữa dòng {MO} và dòng {DONG} "
         f"(mỗi mốc 1 dòng riêng, ngoài khối code).")
    with sync_playwright() as p:
        try:
            b = p.chromium.connect_over_cdp(CDP)
        except Exception:
            raise SystemExit("Chưa mở Chrome điều khiển: chạy MO_CHROME_VEO.bat rồi thử lại.")
        pg = b.contexts[0].new_page()
        pg.set_viewport_size({"width": 1600, "height": 1000})   # cố định khung trang: không phụ thuộc cửa sổ / màn hình
        try:
            pg.goto("https://chatgpt.com/", wait_until="domcontentloaded"); pg.wait_for_timeout(6000)
            box = pg.locator('div.ProseMirror[contenteditable="true"]').first
            if not box.count():
                raise SystemExit("ChatGPT chưa đăng nhập trong Chrome điều khiển.")
            if anh:
                fin = pg.locator('input[type="file"][accept="image/*"][multiple]')
                (fin if fin.count() else pg.locator('input[type="file"]')).first.set_input_files([os.path.abspath(x) for x in anh])
                pg.wait_for_timeout(4000 + 2000 * len(anh))
            box.click(); pg.keyboard.insert_text(P); pg.wait_for_timeout(800)
            gui = pg.locator('[data-testid="send-button"], button[aria-label*="Gửi"], button[aria-label*="Send"]')
            for _ in range(60):
                if gui.count() and gui.first.is_enabled():
                    break
                pg.wait_for_timeout(1000)
            gui.first.click() if gui.count() else box.press("Enter")
            log("Đã hỏi ChatGPT, đang chờ trả lời...")
            t0 = time.time(); on = 0; cu = ""
            while time.time() - t0 < cho:
                pg.wait_for_timeout(3000)
                txt = pg.inner_text("body")
                # chỉ xét phần SAU nhãn trả lời cuối cùng ("ChatGPT đã nói:" / "ChatGPT said:") -> không lẫn với câu hỏi
                vt = max(txt.rfind("ChatGPT đã nói:"), txt.rfind("ChatGPT said:"))
                tl = txt[vt:] if vt >= 0 else ""
                if MO in tl and DONG in tl and not pg.locator(DANG_CHAY).count():
                    on = on + 1 if tl == cu else 0; cu = tl          # nội dung đứng yên 2 lần đọc liên tiếp
                    if on >= 1:
                        kq = tl[tl.rindex(MO) + len(MO): tl.rindex(DONG)].strip()
                        log(f"ChatGPT trả lời xong sau {time.time() - t0:.0f}s")
                        return kq, pg.url
            raise SystemExit(f"ChatGPT không trả lời xong sau {cho}s")
        finally:
            try:
                pg.close()            # không để tab ChatGPT chồng chất (cuộc trò chuyện vẫn lưu trong lịch sử ChatGPT)
            except Exception:
                pass


def doc_json(s):
    import json
    i, j = s.find("{"), s.rfind("}")
    return json.loads(s[i: j + 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True); ap.add_argument("--anh", action="append", default=[])
    ap.add_argument("--out", required=True); ap.add_argument("--cho", type=int, default=600)
    a = ap.parse_args()
    kq, url = hoi(open(a.prompt, encoding="utf-8").read(), a.anh, a.cho)
    open(a.out, "w", encoding="utf-8").write(kq)
    print("XONG ->", a.out, "| chat:", url)


if __name__ == "__main__":
    main()
