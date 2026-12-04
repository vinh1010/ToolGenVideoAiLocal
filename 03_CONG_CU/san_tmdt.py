#!/usr/bin/env python3
r"""
DỮ LIỆU SÀN THƯƠNG MẠI ĐIỆN TỬ (Tiki, Lazada) + TIKTOK cho phân tích xu hướng (gọi từ xu_huong_chu_de.py, hoặc chạy riêng để thử):
  python san_tmdt.py "đồ bộ trung niên" "đầm suông trung niên" --out <thư mục>
Nguồn:
  - Tiki     : API công khai (sắp theo bán chạy)
  - Lazada   : trang tìm kiếm mở bằng Chrome điều khiển (cổng 9340)
  - TikTok   : trang tìm video — CẦN đăng nhập tiktok.com trong Chrome điều khiển, chưa đăng nhập thì bỏ qua
Mỗi lần phân tích chỉ mở vài trang tìm kiếm (không quét hàng loạt), nghỉ giữa các trang.
Ra: san_pham.json (top sản phẩm theo đã bán, thống kê kiểu dáng / chất liệu / dịp / giá, top video TikTok),
    san_pham.jpg (ảnh ghép sản phẩm bán chạy cho ChatGPT xem kiểu dáng), và đoạn markdown để chèn vào bao_cao.md.
"""
import argparse, io, json, os, re, statistics, sys, time, urllib.parse, urllib.request
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CDP = os.environ.get("CDP", "http://127.0.0.1:9340")   # Chrome của máy thợ (mỗi tài khoản 1 cổng)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "application/json"}

CHAT_LIEU = {"lụa": r"lụa|satin|silk", "li-nen / đũi / lanh": r"linen|đũi|lanh|tole", "cotton": r"cotton|thun", "voan / chiffon": r"voan|chiffon",
             "tằm": r"tằm", "thô": r"\bthô\b", "gấm / nhung": r"gấm|nhung", "kate": r"kate", "len / dệt kim": r"\blen\b|dệt kim"}
KIEU = {"đồ bộ / set": r"đồ bộ|\bset\b|bộ đồ|bộ mặc", "đầm / váy": r"đầm|váy", "áo kiểu": r"áo kiểu|áo sơ mi|sơ mi", "áo dài": r"áo dài",
        "quần ống rộng / suông": r"ống rộng|ống suông|quần suông|culottes", "dáng suông": r"dáng suông|suông", "chữ A": r"chữ a\b|xoè|xòe",
        "cổ tàu / cổ trụ": r"cổ tàu|cổ trụ|cổ đứng", "cổ V": r"cổ v\b|cổ tim", "tay lỡ": r"tay lỡ|tay lửng", "tay dài": r"tay dài",
        "cánh tiên / tay phồng": r"cánh tiên|tay phồng|tay bồng", "thêu / hoạ tiết": r"thêu|hoạ tiết|họa tiết|hoa nhí|in hoa", "trơn": r"\btrơn\b",
        "big size": r"big ?size|ngoại cỡ|size lớn"}
DIP = {"mặc nhà": r"mặc nhà|đồ ngủ|ở nhà", "đi chơi / du lịch": r"đi chơi|du lịch|đi biển|dạo phố", "dự tiệc / sự kiện": r"dự tiệc|tiệc|sự kiện|đám cưới",
       "công sở": r"công sở|văn phòng", "cho mẹ / U50": r"cho mẹ|trung niên|u40|u50|u60|quý bà|người lớn tuổi", "Tết": r"\btết\b"}


KHONG_HOP = re.compile(r"(?<!việt )\bnam\b|cho bố|\bông\b|bé trai|bé gái|trẻ em|em bé|\bmen\b")


def n(x):
    """1234567 -> '1.234.567' (kiểu Việt Nam)."""
    return f"{int(x):,}".replace(",", ".") if x is not None else "-"


def log(*a):
    print(*a, flush=True)


def so(t):
    """'6.1K' -> 6100, '1,2k' -> 1200, '156' -> 156, '2,3tr' -> 2300000."""
    if t is None:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(k|tr|triệu|m)?\b", str(t), re.I)
    if not m:
        return None
    x = float(m.group(1).replace(",", ".")) if m.group(2) else float(m.group(1).replace(".", "").replace(",", ""))
    return int(x * {"k": 1e3, "tr": 1e6, "triệu": 1e6, "m": 1e6}.get((m.group(2) or "").lower(), 1))


def gia(t):
    m = re.search(r"₫\s*([\d.]+)|([\d.]+)\s*₫", t or "")
    return int((m.group(1) or m.group(2)).replace(".", "")) if m else None


# ------------------------------------------------------------------ TIKI (API)
def tiki(kw, n=40):
    url = f"https://tiki.vn/api/v2/products?limit={n}&sort=top_seller&q=" + urllib.parse.quote(kw)
    d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())
    return [{"nguon": "Tiki", "ten": x.get("name"), "gia": x.get("price"), "da_ban": (x.get("quantity_sold") or {}).get("value") or 0,
             "danh_gia": x.get("review_count"), "anh": x.get("thumbnail_url"), "url": "https://tiki.vn/" + (x.get("url_path") or ""), "tu_khoa": kw}
            for x in d.get("data", [])]


# ------------------------------------------------------------------ trang mở bằng Chrome điều khiển
def mo_trang(b, url, cuon=2):
    pg = b.contexts[0].new_page(); pg.set_viewport_size({"width": 1600, "height": 1000})
    pg.goto(url, wait_until="domcontentloaded", timeout=45000); pg.wait_for_timeout(7000)
    for _ in range(cuon):
        pg.mouse.wheel(0, 2500); pg.wait_for_timeout(1800)
    return pg


def lazada(b, kw):
    pg = mo_trang(b, "https://www.lazada.vn/catalog/?q=" + urllib.parse.quote(kw))
    try:
        if "punish" in pg.url or "captcha" in pg.inner_text("body")[:500].lower():
            raise RuntimeError("Lazada bắt xác minh chống robot")
        ds = pg.evaluate("""() => [...document.querySelectorAll('[data-qa-locator="product-item"]')].map(t => ({
            text: t.innerText, anh: (i => i ? (i.getAttribute('data-src') || i.currentSrc || i.src || '') : '')(t.querySelector('img[type=product]') || t.querySelector('img')),
            url: (t.querySelector('a[href]') || {}).href || ''}))""")
    finally:
        pg.close()
    out = []
    for x in ds:
        dong = [l.strip() for l in x["text"].split("\n") if l.strip()]
        if not dong:
            continue
        ban = next((so(l) for l in dong if "đã bán" in l.lower()), 0)
        dg = next((so(l) for l in dong if re.fullmatch(r"\(\d+\)", l)), None)
        out.append({"nguon": "Lazada", "ten": dong[0], "gia": next((gia(l) for l in dong if "₫" in l), None), "da_ban": ban or 0,
                    "danh_gia": dg, "noi_ban": dong[-1] if not re.search(r"\d", dong[-1]) else None, "anh": x["anh"], "url": x["url"], "tu_khoa": kw})
    return out


def tiktok(b, kw):
    pg = mo_trang(b, "https://www.tiktok.com/search/video?q=" + urllib.parse.quote(kw), cuon=2)
    try:
        t = pg.inner_text("body")
        if "Đã xảy ra lỗi" in t or "Something went wrong" in t:
            raise RuntimeError("TikTok chưa cho tìm kiếm — đăng nhập tiktok.com trong cửa sổ Chrome điều khiển (MO_CHROME_VEO.bat)")
        # mỗi kết quả: [data-e2e=search_video-item] (ảnh + lượt xem), chú thích / kênh nằm ở khung cha
        ds = pg.evaluate("""() => [...document.querySelectorAll('[data-e2e="search_video-item"]')].map(it => {
            const the = it.parentElement || it, q = s => the.querySelector(s);
            return {url: (q('a[href*="/video/"]') || {}).href || '', xem: (q('[data-e2e="video-views"]') || {}).innerText || '',
                    mo_ta: (q('[data-e2e="search-card-video-caption"]') || q('[data-e2e="search-card-desc"]') || {}).innerText || '',
                    kenh: (q('[data-e2e="search-card-user-unique-id"]') || {}).innerText || '', anh: (q('img') || {}).src || ''}; })""")
    finally:
        pg.close()
    return [{"nguon": "TikTok", "mo_ta": " ".join((x["mo_ta"] or "").split())[:220], "kenh": x["kenh"], "luot_xem": so(x["xem"]) or 0,
             "url": x["url"], "anh": x["anh"], "tu_khoa": kw} for x in ds if x["url"]]


# ------------------------------------------------------------------ tổng hợp
def dem(ds, bang):
    """Đếm thuộc tính trong tên sản phẩm, có trọng số theo lượt bán (bán nhiều = ảnh hưởng nhiều)."""
    kq = {}
    for k, rx in bang.items():
        sp = [x for x in ds if re.search(rx, (x.get("ten") or "").lower())]
        if sp:
            kq[k] = {"so_sp": len(sp), "da_ban": sum(x.get("da_ban") or 0 for x in sp)}
    return dict(sorted(kq.items(), key=lambda kv: (-kv[1]["da_ban"], -kv[1]["so_sp"])))


def anh_ghep(ds, f, n=12):
    """Ghép ảnh top sản phẩm bán chạy (4 cột) + nhãn 'đã bán' -> f."""
    from PIL import Image, ImageDraw, ImageFont
    o, W = [], 260
    for x in ds[:n * 2]:
        if len(o) >= n or not x.get("anh") or x["anh"].startswith("data:"):
            continue
        try:
            u = x["anh"] if x["anh"].startswith("http") else "https:" + x["anh"]
            im = Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA["User-Agent"]}), timeout=15).read())).convert("RGB")
            if min(c[0] for c in im.getextrema()) > 225 or min(im.size) < 80:    # ảnh giữ chỗ (trắng / quá nhỏ) -> bỏ
                continue
            o.append((im.resize((W, W)), x))
        except Exception:
            pass
    if not o:
        return False
    cot = 4; hang = (len(o) + cot - 1) // cot
    tam = Image.new("RGB", (cot * W, hang * (W + 30)), "white"); v = ImageDraw.Draw(tam)
    try:
        ft = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        ft = ImageFont.load_default()
    for i, (im, x) in enumerate(o):
        X, Y = (i % cot) * W, (i // cot) * (W + 30)
        tam.paste(im, (X, Y))
        v.text((X + 6, Y + W + 5), f"{x['nguon']} · đã bán {x.get('da_ban') or 0:,}".replace(",", "."), fill="black", font=ft)
    tam.save(f, quality=85)
    return True


def thu_thap(tu_khoa, out, so_tu=3, co_chrome=True):
    tu_khoa = [k for k in tu_khoa if k.strip()][:so_tu]
    sp, tt, trang_thai = [], [], {}
    for ten, ham, can_chrome in (("Tiki", tiki, False), ("Lazada", lazada, True)):   # Shopee: bỏ (chặn trình duyệt tự động)
        trang_thai[ten] = "chưa chạy"
        if can_chrome and not co_chrome:
            trang_thai[ten] = "bỏ qua: không có Chrome điều khiển"; continue
        n0 = len(sp)
        for kw in tu_khoa:
            try:
                kq = ham(B, kw) if can_chrome else ham(kw)
                sp += kq; log(f"   {ten} «{kw}»: {len(kq)} sản phẩm")
            except Exception as e:
                trang_thai[ten] = "lỗi: " + str(e).splitlines()[0][:160]; log(f"   {ten}: {trang_thai[ten]}")
                break
            time.sleep(3)
        else:
            trang_thai[ten] = f"ok: {len(sp) - n0} sản phẩm"
    if co_chrome:
        try:
            for kw in tu_khoa[:2]:
                kq = tiktok(B, kw); tt += kq; log(f"   TikTok «{kw}»: {len(kq)} video"); time.sleep(3)
            trang_thai["TikTok"] = f"ok: {len(tt)} video"
        except Exception as e:
            trang_thai["TikTok"] = "lỗi: " + str(e).splitlines()[0][:160]; log(f"   TikTok: {trang_thai['TikTok']}")
    # bỏ đồ nam / trẻ em, bỏ trùng (cùng url), xếp theo đã bán
    sp = [x for x in sp if not KHONG_HOP.search((x.get("ten") or "").lower())]
    seen, ds = set(), []
    for x in sorted(sp, key=lambda x: -(x.get("da_ban") or 0)):
        k = x.get("url") or x.get("ten")
        if k and k not in seen:
            seen.add(k); ds.append(x)
    gia_ds = sorted(x["gia"] for x in ds if x.get("gia"))
    q = (lambda p: gia_ds[min(len(gia_ds) - 1, int(p * len(gia_ds)))]) if gia_ds else None
    tk = {"kieu_dang": dem(ds, KIEU), "chat_lieu": dem(ds, CHAT_LIEU), "dip_mac": dem(ds, DIP),
          "gia": {"thap": q(0.25), "giua": statistics.median(gia_ds), "cao": q(0.75), "so_sp": len(gia_ds)} if gia_ds else None}
    tt = sorted({x["url"]: x for x in tt}.values(), key=lambda x: -(x.get("luot_xem") or 0))
    kq = {"tu_khoa": tu_khoa, "nguon": trang_thai, "top": ds[:40], "thong_ke": tk, "tiktok": tt[:20]}
    json.dump(kq, open(os.path.join(out, "san_pham.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    kq["anh_ghep"] = anh_ghep(ds, os.path.join(out, "san_pham.jpg"))
    return kq


def markdown(kq):
    L = ["## Sàn thương mại điện tử + TikTok (dữ liệu thật)", "Nguồn: " + "; ".join(f"{k} — {v}" for k, v in kq["nguon"].items()), ""]
    if kq["top"]:
        L += ["### Sản phẩm bán chạy (xếp theo đã bán)", "| # | Sàn | Tên | Giá | Đã bán |", "|---|---|---|---|---|"]
        for i, x in enumerate(kq["top"][:25], 1):
            L.append(f"| {i} | {x['nguon']} | {(x.get('ten') or '')[:90]} | {n(x.get('gia'))} | {n(x.get('da_ban') or 0)} |")
        t = kq["thong_ke"]
        for ten, k in (("Kiểu dáng lặp lại", "kieu_dang"), ("Chất liệu", "chat_lieu"), ("Dịp mặc", "dip_mac")):
            if t.get(k):
                L += ["", f"### {ten} (số sản phẩm · tổng đã bán)"] + [f"- {a}: {b['so_sp']} sp · {n(b['da_ban'])} đã bán" for a, b in t[k].items()]
        if t.get("gia"):
            g = t["gia"]
            L += ["", f"### Khoảng giá phổ biến: {n(g['thap'])}₫ – {n(g['cao'])}₫ (giữa {n(g['giua'])}₫, {g['so_sp']} sản phẩm)"]
    if kq["tiktok"]:
        L += ["", "### Video TikTok nhiều lượt xem (tìm theo từ khoá)",
              *[f"- {n(x['luot_xem'])} lượt xem · @{x.get('kenh') or '?'} — {x['mo_ta'] or '(không có chú thích)'}" for x in kq["tiktok"][:12]]]
    return "\n".join(L) + "\n"


B = None


def chay(tu_khoa, out, so_tu=3):
    """Gọi từ xu_huong_chu_de.py. Không có Chrome điều khiển -> chỉ Tiki."""
    global B
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            B = p.chromium.connect_over_cdp(CDP)
        except Exception:
            B = None
        kq = thu_thap(tu_khoa, out, so_tu, co_chrome=B is not None)
    return kq


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("tu_khoa", nargs="+"); ap.add_argument("--out", default=".")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    k = chay(a.tu_khoa, a.out)
    print(markdown(k))
