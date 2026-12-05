#!/usr/bin/env python3
r"""
TẠO ẢNH BẰNG CHATGPT (tài khoản ChatGPT của shop, điều khiển Chrome riêng của MO_CHROME_VEO.bat — đăng nhập chatgpt.com 1 lần).
  python gen_chatgpt_anh.py --prompt prompt.txt --anh phoi1.jpg --anh phoi2.jpg --out ket_qua.png [--thu]
Mở cuộc trò chuyện mới, đính ảnh, dán prompt, gửi, chờ ảnh tạo xong, tải ảnh về --out.
Điều khoản OpenAI không cho tự động hóa giao diện: chạy từng ảnh, không tạo hàng loạt.
"""
import argparse, base64, os, re, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CDP = os.environ.get("CDP", "http://127.0.0.1:9340")   # Chrome của máy thợ (mỗi tài khoản 1 cổng)
# ảnh ChatGPT vẽ: alt "Ảnh được tạo 1" / "Generated image 1" (không phải ảnh đính kèm "Tệp đính kèm của người dùng" / "User attachment").
# KHÔNG đòi ảnh đã hiện (naturalWidth): Chrome thu nhỏ / bị che thì ảnh chưa tải -> naturalWidth = 0 mà ảnh đã có; vẫn lấy theo src
# (tải bằng fetch, không cần hiển thị). Ảnh nhỏ đã tải (< 512px, biểu tượng / ảnh mờ đang vẽ) thì bỏ.
JS_ANH = """() => [...document.querySelectorAll('img')].filter(i => {
    const alt = i.alt || '', src = i.currentSrc || i.src || '';
    if (!src || /đính kèm|attachment|upload|avatar|ảnh đại diện|profile/i.test(alt)) return false;
    if (/được tạo|đã tạo|generated|created image/i.test(alt)) return i.naturalWidth >= 512 || !i.complete || i.naturalWidth === 0;
    // chế độ suy luận / agent ("Worked for 52s"): alt có thể khác -> ảnh lớn trong khu trả lời, không phải ảnh thu nhỏ đính kèm (size-20)
    return i.naturalWidth >= 700 && !i.closest('.size-20, [class*="size-20"]') && !!i.closest('main');
  }).map(i => { try { i.scrollIntoView({block: 'center'}); } catch (e) {} return i.currentSrc || i.src; })"""
JS_TAI = ("async (u) => { const r = await fetch(u, {credentials: 'include'}); const b = new Uint8Array(await r.arrayBuffer()); let s='';"
          " for (let i=0;i<b.length;i+=32768) s += String.fromCharCode(...b.subarray(i,i+32768)); return btoa(s); }")


def tra_loi_cuoi(pg):
    """Chữ câu trả lời cuối của ChatGPT. Giao diện cũ: [data-message-author-role=assistant]; giao diện mới (12/2026) không còn thuộc
    tính đó -> lấy phần chữ sau dòng 'ChatGPT đã nói:' cuối cùng, bỏ chữ chân trang."""
    TL = '[data-message-author-role="assistant"]'
    if pg.locator(TL).count():
        return pg.locator(TL).last.inner_text().strip()
    t = pg.inner_text("body")
    i = max(t.rfind("ChatGPT đã nói"), t.rfind("ChatGPT said"))
    if i < 0:
        return ""
    t = t[i:].split("\n", 1)[1] if "\n" in t[i:] else ""
    for moc in ("Bạn có thích tính cách này", "ChatGPT có thể mắc lỗi", "ChatGPT can make mistakes", "Phản hồi mới nhất", "Do you like this personality"):
        k = t.find(moc)
        if k >= 0:
            t = t[:k]
    return t.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True); ap.add_argument("--anh", action="append", default=[])
    ap.add_argument("--out", required=True); ap.add_argument("--thu", action="store_true")
    ap.add_argument("--cho", type=int, default=420, help="giây chờ tối đa")
    a = ap.parse_args()
    P = open(a.prompt, encoding="utf-8").read().strip()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.connect_over_cdp(CDP)
        except Exception:
            raise SystemExit("Chưa mở Chrome điều khiển: chạy MO_CHROME_VEO.bat rồi thử lại.")
        pg = b.contexts[0].new_page()
        pg.set_viewport_size({"width": 1600, "height": 1000})   # cố định khung trang: không phụ thuộc cửa sổ / màn hình
        try:
            pg.goto("https://chatgpt.com/", wait_until="domcontentloaded"); pg.wait_for_timeout(6000)
            if not pg.locator('div.ProseMirror[contenteditable="true"]').count():
                raise SystemExit("ChatGPT chưa đăng nhập trong Chrome điều khiển: đăng nhập chatgpt.com trong cửa sổ đó rồi thử lại.")
            truoc = set(pg.evaluate(JS_ANH))
            if a.anh:
                fin = pg.locator('input[type="file"][accept="image/*"][multiple]')
                if not fin.count():
                    fin = pg.locator('input[type="file"]')
                fin.first.set_input_files([os.path.abspath(x) for x in a.anh])
                pg.wait_for_timeout(4000 + 2000 * len(a.anh))
            box = pg.locator('div.ProseMirror[contenteditable="true"]').first
            box.click(); pg.keyboard.insert_text(P); pg.wait_for_timeout(800)
            if a.thu:
                print("--thu: đã điền sẵn trong Chrome, chưa gửi."); return
            gui = pg.locator('[data-testid="send-button"], button[aria-label*="Gửi"], button[aria-label*="Send"]')
            for _ in range(60):                       # chờ ảnh đính kèm tải lên xong (nút gửi bật)
                if gui.count() and gui.first.is_enabled():
                    break
                pg.wait_for_timeout(1000)
            if gui.count():
                gui.first.click()
            else:
                box.press("Enter")
            print("Đã gửi ChatGPT, đang chờ ảnh...", flush=True)
            t0 = time.time(); src = None; on_dinh = 0; chi_chu = 0; txt_cu = None; anh_cu = None; yen = 0
            TL = '[data-message-author-role="assistant"]'
            while time.time() - t0 < a.cho:
                pg.wait_for_timeout(5000)
                moi = [s for s in pg.evaluate(JS_ANH) if s not in truoc]
                # chỉ đúng nút dừng của ChatGPT (giao diện tiếng Anh có nút khác chứa chữ "Stop" luôn hiện -> tưởng đang vẽ mãi)
                dang_chay = pg.locator('[data-testid="stop-button"], button[aria-label="Dừng phát trực tuyến"], button[aria-label="Stop streaming"]').count() > 0
                yen = yen + 1 if moi and moi[-1] == anh_cu else 0; anh_cu = moi[-1] if moi else None
                if moi and (not dang_chay or yen >= 6):     # ảnh xuất hiện + hết trạng thái đang tạo, hoặc ảnh đứng yên ~30 giây
                    on_dinh += 1
                    if on_dinh >= 2:
                        src = moi[-1]; break
                    continue
                # ChatGPT trả lời bằng CHỮ (hỏi lại / từ chối / xin thêm ảnh) và không vẽ -> báo lỗi ngay, không chờ hết giờ
                txt = tra_loi_cuoi(pg)
                dang_ve = re.search(r"(đang tạo|creating image|generating|tạo hình ảnh)", txt[:200], re.I)
                if not moi and not dang_chay and len(txt) > 40 and not dang_ve and txt == txt_cu:
                    chi_chu += 1
                    if chi_chu >= 4 and time.time() - t0 > 30:     # câu trả lời chữ đứng yên ~20 giây, không có ảnh
                        pg.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(a.prompt)), "chatgpt_loi.png"))
                        raise SystemExit("ChatGPT không tạo ảnh mà trả lời bằng chữ: " + " ".join(txt.split())[:400])
                else:
                    chi_chu = 0
                txt_cu = txt
            if not src:
                pg.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(a.prompt)), "chatgpt_loi.png"))
                try:                                    # chẩn đoán: ảnh + nút đang thấy (để biết vì sao không nhận ảnh)
                    print("CHẨN ĐOÁN ảnh:", pg.evaluate("""[...document.querySelectorAll('main img')].map(i => [i.alt, i.naturalWidth, i.complete,
                        (i.currentSrc || i.src || '').slice(0, 40)]).slice(-6)"""), flush=True)
                    print("CHẨN ĐOÁN nút dừng:", pg.evaluate("""[...document.querySelectorAll('button')].map(b => b.getAttribute('aria-label') || '')
                        .filter(t => /stop|dừng/i.test(t))"""), "| testid stop:", pg.locator('[data-testid="stop-button"]').count(), flush=True)
                except Exception as e:
                    print("CHẨN ĐOÁN lỗi:", str(e)[:150], flush=True)
                raise SystemExit(f"Không nhận được ảnh sau {a.cho}s. ChatGPT trả lời: {tra_loi_cuoi(pg)[:300]}")
            os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
            open(a.out, "wb").write(base64.b64decode(pg.evaluate(JS_TAI, src)))
            print(f"XONG sau {time.time() - t0:.0f}s -> {a.out} ({os.path.getsize(a.out) // 1024} KB)")
            print("CHAT:", pg.url)
        finally:
            if not a.thu:
                try:
                    pg.close()          # không để tab ChatGPT chồng chất (cuộc trò chuyện vẫn lưu trong lịch sử ChatGPT)
                except Exception:
                    pass


if __name__ == "__main__":
    main()
