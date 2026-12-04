"""Giọng nói + ghép prompt video + kiểm tra lời thoại — dùng chung cho web (app.py) và máy thợ (tho.py)."""
import os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "03_CONG_CU"))

GIONG_MAC_DINH = {"vùng": "Bắc", "chất": "ngọt ngào", "tuổi": "50", "tốc độ": "vừa"}
VUNG_EN = {"Bắc": "a standard northern (Hanoi) Vietnamese accent", "Nam": "a natural southern (Saigon) Vietnamese accent",
           "Trung": "a gentle central (Hue) Vietnamese accent"}
CHAT_EN = {"ngọt ngào": "sweet, warm and gentle", "tươi vui": "bright, cheerful and energetic",
           "sang trọng": "elegant, calm and refined", "thân mật": "friendly and intimate, like advising a close friend",
           "trầm ấm": "deep, warm and trustworthy"}
TOC_EN = {"chậm": ("speaking slowly and clearly", 3.5), "vừa": ("speaking at a natural moderate pace", 4.5),
          "nhanh": ("speaking fluently and a little fast but every word clear", 5.0)}


def mo_ta_giong(g):
    g = {**GIONG_MAC_DINH, **(g or {})}
    tuoi = re.sub(r"\D", "", str(g["tuổi"])) or "50"
    return (f"She speaks Vietnamese with {VUNG_EN.get(g['vùng'], VUNG_EN['Bắc'])}, in a {CHAT_EN.get(g['chất'], CHAT_EN['ngọt ngào'])} "
            f"voice of a woman about {tuoi} years old, {TOC_EN.get(g['tốc độ'], TOC_EN['vừa'])[0]}, with correct Vietnamese tones on "
            f"every syllable, perfectly lip-synced, no stumbling.")


def ghep_prompt(than, loi, giong):
    """Thân prompt + lời thoại + giọng -> prompt cuối gửi Flow. {GIONG}/{LOI} được thay; thiếu {GIONG} thì chèn trước 'She says exactly'."""
    gi = mo_ta_giong(giong)
    p = than.replace("{GIONG}", gi) if "{GIONG}" in than else (
        than.replace("She says exactly", gi + " She says exactly", 1) if "She says exactly" in than else than + " " + gi)
    return p.replace("{LOI}", (loi or "").strip())


def co_cho_trong(than):
    """Prompt mẫu cũ có chỗ trống {GIONG} / {LOI} cần điền."""
    return "{GIONG}" in (than or "") or "{LOI}" in (than or "")


def prompt_cuoi(than, loi="", giong=None):
    """Prompt gửi Flow: mẫu cũ có {GIONG}/{LOI} -> điền vào; prompt viết đủ (giọng + lời thoại nằm sẵn trong nội dung) -> gửi nguyên văn."""
    return ghep_prompt(than, loi, giong) if co_cho_trong(than) else (than or "").strip()


_NGOAC = re.compile(r"“([^”]{6,})”|\"([^\"]{6,})\"|«([^»]{6,})»")
_MOC_LOI = re.compile(r"lời\s*thoại|says?\s+exactly|she\s+says|nói\s*:", re.I)


def tach_loi(prompt):
    """Lấy lời thoại nằm trong prompt: câu trong ngoặc kép sau mốc 'LỜI THOẠI' / 'says exactly'; không có mốc -> câu trong ngoặc dài nhất."""
    p = prompt or ""
    # 2 nhân vật: mục LỜI THOẠI có nhiều lượt "Chồng: “...” Vợ: “...”" -> ghép mọi câu trong ngoặc của mục đó (tới mục 5 / CAMERA)
    moc_dau = [m for m in _MOC_LOI.finditer(p) if re.match(r"lời\s*thoại", m.group(0), re.I)]
    if moc_dau:
        doan = p[moc_dau[-1].end():]
        het = re.search(r"\n\s*(5\s*[.)]|CAMERA)", doan, re.I)
        doan = doan[:het.start()] if het else doan
        cau = [next(g for g in m.groups() if g).strip() for m in _NGOAC.finditer(doan)]
        cau = [c for c in cau if re.search(r"[\wÀ-ỹ]", c)]
        # vai nói bất kỳ 1-3 chữ trước dấu hai chấm: Chồng: / Con trai: / Bạn 1: / Chị Lan: ...
        nguoi = re.findall(r"(?:^|[\s.!?…“”\"])([\wÀ-ỹ]+(?:\s[\wÀ-ỹ0-9]+){0,2})\s*:\s*[“\"«]", doan)
        if len(cau) >= 2 and len(nguoi) >= 2 and len(re.findall(r"[\wÀ-ỹ]+", " ".join(cau))) >= 4:
            return " ".join(cau)
    # "Lời thoại: <ngoặc>...<ngoặc>" — mở / đóng có thể lẫn lộn " “ ” (gõ tay, dán từ nhiều nơi): lấy mốc CUỐI có ngoặc ngay sau
    for m in reversed(list(_MOC_LOI.finditer(p))):
        sau = p[m.end():].lstrip(" :\t\n")
        if sau[:1] in "\"“”«":
            k = next((i for i, ch in enumerate(sau[1:], 1) if ch in "\"“”»"), None)
            t = (sau[1:k] if k else "").strip()
            if len(re.findall(r"[\wÀ-ỹ]+", t)) >= 4:
                return t
    ds = [(m.start(), next(g for g in m.groups() if g).strip()) for m in _NGOAC.finditer(p)]
    ds = [(i, t) for i, t in ds if len(re.findall(r"[\wÀ-ỹ]+", t)) >= 4]
    if not ds:
        return ""
    moc = [m.end() for m in _MOC_LOI.finditer(p)]
    if moc:
        sau = [(i, t) for i, t in ds if i >= moc[-1] - 1] or [(i, t) for i, t in ds if i >= moc[0] - 1]
        if sau:
            return sau[0][1]
    return max(ds, key=lambda x: len(x[1]))[1]


def doan_toc_do(prompt):
    p = (prompt or "").lower()
    if re.search(r"vừa phải|tự nhiên|moderate|natural pace", p):
        return "vừa"
    if re.search(r"nói\s+(rất\s+|hơi\s+)?nhanh|nhanh,|speak\w*\s+(a little\s+)?fast", p):
        return "nhanh"
    if re.search(r"nói\s+(rất\s+)?chậm|chậm rãi|slowly", p):
        return "chậm"
    return "vừa"


def kiem_tra_loi(loi, toc_do="vừa"):
    from kiem_tra_loi import tu_ngoai
    so_chu = len(re.findall(r"[\wÀ-ỹ]+", loi))
    giay = max(4, min(15, round(so_chu / TOC_EN.get(toc_do, TOC_EN["vừa"])[1] + 0.5)))
    cb = []
    if re.search(r"\d", loi):
        cb.append("có chữ số -> viết bằng chữ (4 -> bốn)")
    for w, g in tu_ngoai(loi):
        cb.append(f"từ ngoại '{w}'" + (f" -> viết '{g}'" if g != "?" else " -> viết phiên âm"))
    if so_chu > 15 * 4.5:
        cb.append(f"{so_chu} chữ: quá dài cho 15 giây -> rút lời")
    return {"so_chu": so_chu, "giay_goi_y": giay, "canh_bao": cb}
