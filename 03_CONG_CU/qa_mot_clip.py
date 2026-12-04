#!/usr/bin/env python3
r"""Kiểm tra 1 clip (dùng cho web): so lời nghe được với lời thoại, bắt sai dấu, lặp câu, im lặng đầu. In 1 dòng JSON.
Chạy bằng tach_nen_env:  ..\tach_nen_env\Scripts\python qa_mot_clip.py video.mp4 "lời thoại"
"""
import difflib, json, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kiem_tra_clip import norm, bo_dau, giong_vung, loai_sai


import re
AO_GIAC = re.compile(r"subscribe|ghiền mì gõ|đăng ký kênh|không bỏ lỡ những video|cảm ơn các bạn đã (xem|theo dõi)|hẹn gặp lại các bạn|la la school", re.I)


def main():
    import numpy as np
    from faster_whisper import WhisperModel
    vid, loi = sys.argv[1], sys.argv[2]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", vid, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)
    if not len(a):
        print(json.dumps({"dat": False, "loi": ["clip không có tiếng"]}, ensure_ascii=False)); return
    m = WhisperModel("medium", device="cpu", compute_type="int8")
    A = norm(loi)

    def nghe_thu(**kw):
        sg = list(m.transcribe(a, language="vi", beam_size=5, condition_on_previous_text=False, **kw)[0])
        ng = " ".join(s.text.strip() for s in sg)
        return sg, ng, 100 * difflib.SequenceMatcher(None, giong_vung(A), giong_vung(norm(ng))).ratio()

    segs, nghe, pct = nghe_thu(vad_filter=True)
    nghe_lai = False
    # whisper tiếng Việt hay "ảo giác" câu kênh YouTube ("subscribe", "Ghiền Mì Gõ"...) khi thiếu ngữ cảnh -> nghe lại với gợi ý trung tính
    if pct < 90 or AO_GIAC.search(nghe):
        s2, n2, p2 = nghe_thu(initial_prompt="Lời thoại video bán hàng thời trang.")
        if p2 > pct:
            segs, nghe, pct, nghe_lai = s2, n2, p2, True
    B = norm(nghe)
    sai = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B).get_opcodes():
        if op == "replace" and i2 - i1 == j2 - j1:
            for x, y in zip(A[i1:i2], B[j1:j2]):
                sai.append(f"'{x}' -> '{y}': {loai_sai(x, y)}")
        elif op != "equal":
            sai.append(f"{op}: '{' '.join(A[i1:i2])}' -> '{' '.join(B[j1:j2])}'")
    loi_ds = []
    sai_dau = [x for x in sai if "SAI DẤU" in x]
    cau = [s.text.strip().lower().strip(".,!? ") for s in segs]
    lap = len(cau) != len(set(cau))
    if lap:
        loi_ds.append("model LẶP câu (lời ngắn hơn thời lượng) -> cắt bớt hoặc giảm giây")
    if sai_dau:
        loi_ds.append(f"{len(sai_dau)} chữ sai dấu -> nghe lại")
    if pct < 90:
        loi_ds.append(f"chỉ khớp {pct:.0f}% (< 90%)")
    if segs and segs[0].start > 0.8:
        loi_ds.append(f"im lặng {segs[0].start:.1f}s đầu clip")
    if AO_GIAC.search(nghe):
        loi_ds.append("whisper nghe ra câu 'kênh YouTube' (ảo giác) — mở video nghe trực tiếp")
    print(json.dumps({"dat": not loi_ds, "khop": round(pct), "nghe": nghe, "sai": sai, "loi": loi_ds, "nghe_lai": nghe_lai,
                      "doan": [[round(s.start, 2), round(s.end, 2), s.text.strip()] for s in segs]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
