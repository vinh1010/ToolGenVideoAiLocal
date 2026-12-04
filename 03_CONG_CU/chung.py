# Phần dùng chung cho các công cụ: đọc cấu hình thương hiệu, đọc kịch bản.
import importlib.util, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BRAND_DIR = os.path.join(ROOT, "00_THUONG_HIEU")
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = FFMPEG.replace("ffmpeg", "ffprobe")

_sp = importlib.util.spec_from_file_location("thuong_hieu", os.path.join(BRAND_DIR, "thuong_hieu.py"))
TH = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(TH)


def brand_path(p):
    return p if not p or os.path.isabs(p) else os.path.join(BRAND_DIR, p)


def parse_script(md):
    """Đọc kịch bản: dòng 'KHOA: giá trị' ở đầu file = thông số; mỗi dòng bảng
    | # | Lời đọc | Cảnh | Ảnh | Chữ trên hình | = 1 cảnh."""
    meta, rows = {}, []
    for line in open(md, encoding="utf-8"):
        s = line.strip()
        m = re.match(r"^([A-Z_]{2,}):\s*(.*)$", s)
        if m and not rows:
            meta[m.group(1)] = m.group(2).strip()
            continue
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) >= 4 and cells[0].isdigit():
            cells += [""] * (5 - len(cells))
            rows.append({"n": int(cells[0]), "vo": cells[1], "kind": (cells[2].lower() or "thuong"),
                         "src": cells[3].strip("` "), "text": cells[4].replace("**", "").strip().strip('"')})
    return meta, rows
