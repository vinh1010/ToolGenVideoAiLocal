#!/usr/bin/env python3
r"""
KIỂM SOÁT ĐẦU RA clip AI (Veo / Wan) trước khi dựng:
  - Lời người mẫu nói (whisper) so với lời trong kịch bản -> % khớp chữ, câu thiếu / thừa
  - Thời lượng, độ phân giải, có tiếng không, khoảng lặng đầu/cuối
  - Lưới khung hình 04_nhap/kt_<tên>.jpg (Claude xem để bắt lỗi tay, mặt, đổi trang phục, chữ lạ...)
Chạy bằng tach_nen_env (có faster-whisper), trong thư mục video:
  ..\..\03_CONG_CU\tach_nen_env\Scripts\python ..\..\03_CONG_CU\kiem_tra_clip.py 01_kich_ban\kich_ban.md [--only 1,2]
"""
import argparse, difflib, json, os, re, subprocess, sys, unicodedata
import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chung import parse_script, FFMPEG, FFPROBE


def norm(s):
    s = unicodedata.normalize("NFC", s.lower())
    s = re.sub(r"(\w)-(\w)", r"\1\2", s)          # phiên âm có gạch nối (li-nen) = 'linen' khi nghe
    # chính tả i / y cuối âm tiết sau phụ âm (kỳ = kì, lý = lí, mỹ = mĩ) — không đụng vần 'uy' (thuỳ, quý)
    s = re.sub(r"(?<=[bcdđghklmnpqrstvx])[yýỳỷỹỵ](?![\w])", lambda m: "iíìỉĩị"["yýỳỷỹỵ".index(m.group(0))], s)
    so = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười"]
    s = re.sub(r"\b(10|[0-9])\b", lambda m: so[int(m.group(1))], s)   # whisper hay ghi số bằng chữ số: 'vòng 2' = 'vòng hai'
    s = re.sub(r"\b(ly|li|lin) ?nen\b", "linen", s)     # whisper hay ghi 'li-nen' thành 'ly nen'
    s = re.sub(r"\bset\b", "sét", s)                     # whisper ghi chữ tiếng Anh
    return re.findall(r"\w+", s)


def bo_dau(ws):
    return ["".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn").replace("đ", "d") for w in ws]


# giọng Nam nhập âm cuối: -anh ~ -ăn, -ach ~ -ăt, -nh/-ng ~ -n, -c/-ch ~ -t
CUOI_NAM = [(a + "nh", b + "n") for a, b in zip("aáàảãạ", "ăắằẳẵặ")] + [(a + "ch", b + "t") for a, b in zip("aáàảãạ", "ăắằẳẵặ")] +            [("nh", "n"), ("ng", "n"), ("ch", "t"), ("c", "t")]
VUNG = [("gi", "d"), ("r", "d"), ("tr", "ch"), ("s", "x"), ("v", "d")]   # khác biệt phụ âm đầu theo giọng vùng miền


def giong_vung(ws):
    """Quy phụ âm đầu về một dạng: 'giỏ'='dỏ', 'trung'='chung', 'sang'='xang' -> chỉ còn lỗi thật (dấu, chữ)."""
    out = []
    for w in ws:
        for a, b in VUNG:
            if w.startswith(a) and not (a == "gi" and len(w) > 2 and w[2] in "êếềểễệ" and False):
                w = b + w[len(a):]; break
        for a, b in CUOI_NAM:                       # âm cuối giọng Nam: mặc=mặt, suông=xuôn, nhăn=nhanh
            if w.endswith(a) and len(w) > len(a):
                w = w[: -len(a)] + b; break
        out.append(w)
    return out


def loai_sai(a, b):
    if giong_vung([a]) == giong_vung([b]):
        return "giọng vùng miền (chấp nhận)"
    if bo_dau([a]) == bo_dau([b]) or bo_dau(giong_vung([a])) == bo_dau(giong_vung([b])):
        return "SAI DẤU"
    return "SAI CHỮ"


def probe(p):
    j = json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                                   "-of", "json", p], capture_output=True, text=True).stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    return float(j["format"]["duration"]), v.get("width"), v.get("height"), any(s["codec_type"] == "audio" for s in j["streams"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script"); ap.add_argument("--only", default=""); ap.add_argument("--model", default="medium")
    a = ap.parse_args()
    _, rows = parse_script(a.script)
    keep = {int(x) for x in a.only.split(",") if x}
    from faster_whisper import WhisperModel
    wm = WhisperModel(a.model, device="cpu", compute_type="int8")
    os.makedirs("04_nhap", exist_ok=True)
    tong = []
    for r in rows:
        if keep and r["n"] not in keep:
            continue
        clip = os.path.join("03_hinh", r["src"].split()[0])
        if not os.path.exists(clip):
            print(f"cảnh {r['n']}: CHƯA CÓ {clip}"); tong.append(False); continue
        d, w, h, has_a = probe(clip)
        name = os.path.splitext(os.path.basename(clip))[0]
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", clip, "-vf", "fps=2,scale=200:-1,tile=8x2", "-frames:v", "1",
                        os.path.join("04_nhap", f"kt_{name}.jpg")], check=True)
        print(f"\n== cảnh {r['n']}  {clip}  {d:.2f}s  {w}x{h}  {'có tiếng' if has_a else 'KHÔNG tiếng'}")
        ok = True
        if has_a and r["vo"]:
            raw = subprocess.run([FFMPEG, "-v", "error", "-i", clip, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                                 capture_output=True, check=True).stdout
            x = np.frombuffer(raw, np.float32)
            segs, _ = wm.transcribe(x, language="vi", word_timestamps=True, vad_filter=False)
            words = [wd for s in segs for wd in (s.words or [])]
            heard = " ".join(wd.word.strip() for wd in words)
            sm = difflib.SequenceMatcher(None, norm(r["vo"]), norm(heard))
            pct = 100 * sm.ratio()
            pct0 = 100 * difflib.SequenceMatcher(None, bo_dau(norm(r["vo"])), bo_dau(norm(heard))).ratio()
            print(f"  kịch bản: {r['vo']}\n  nghe được: {heard}\n  khớp chữ: {pct:.0f}%   (bỏ dấu: {pct0:.0f}% -> phần chênh = sai DẤU / phát âm)")
            pv = 100 * difflib.SequenceMatcher(None, giong_vung(norm(r["vo"])), giong_vung(norm(heard))).ratio()
            print(f"  khớp khi bỏ qua giọng vùng miền: {pv:.0f}%  (ngưỡng đạt 90%)")
            A, B = norm(r["vo"]), norm(heard)
            sai_dau = 0
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op == "equal":
                    continue
                if op == "replace" and i2 - i1 == j2 - j1:
                    for ta, tb in zip(A[i1:i2], B[j1:j2]):
                        ls = loai_sai(ta, tb); sai_dau += ls == "SAI DẤU"
                        print(f"    '{ta}' -> '{tb}': {ls}")
                else:
                    print(f"    {op}: '{' '.join(A[i1:i2])}' -> '{' '.join(B[j1:j2])}': SAI CHỮ / thiếu-thừa từ")
            if words:
                print(f"  lời từ {words[0].start:.2f}s đến {words[-1].end:.2f}s (clip {d:.2f}s)")
                if words[-1].end > d - 0.15:
                    print("  CẢNH BÁO: lời sát/cụt cuối clip"); ok = False
            ok = ok and pv >= 90 and sai_dau == 0
            if sai_dau:
                print(f"  KHÔNG ĐẠT: {sai_dau} chữ sai dấu (đổi nghĩa) -> nghe lại; nếu đúng là sai thì tạo lại clip hoặc đổi từ dễ đọc hơn")
            if words and words[0].start > 0.8 and r["n"] == min(q["n"] for q in rows):
                print(f"  CẢNH BÁO: video im lặng {words[0].start:.1f}s đầu -> cắt bớt đầu clip (người xem lướt qua)")
            # nhạc / tiếng nền: năng lượng ở các đoạn KHÔNG có lời
            mask = np.ones(len(x), bool)
            for wd in words:
                mask[int(wd.start * 16000): int(wd.end * 16000)] = False
            bg = float(np.sqrt(np.mean(x[mask] ** 2))) if mask.any() else 0
            fg = float(np.sqrt(np.mean(x[~mask] ** 2))) if (~mask).any() else 1e-6
            print(f"  nền ngoài lời: {20 * np.log10(bg / fg + 1e-9):.0f} dB so với giọng" + ("  <- có thể có nhạc/tiếng nền" if bg / fg > 0.12 else ""))
        print(f"  lưới khung hình: 04_nhap/kt_{name}.jpg  -> {'ĐẠT (tiếng)' if ok else 'CẦN XEM LẠI'}")
        tong.append(ok)
    print(f"\nTổng: {sum(tong)}/{len(tong)} clip đạt phần tiếng. Phần hình: Claude xem lưới khung hình từng clip.")


if __name__ == "__main__":
    main()
