#!/usr/bin/env python3
r"""
Tải + mổ xẻ VIDEO MẪU (Facebook reel, TikTok, YouTube Shorts...) bằng yt-dlp + ffmpeg.
  python 03_CONG_CU\phan_tich_mau.py "https://www.facebook.com/share/r/xxxx/" ["link2" ...]
Ra trong Google Drive XuongVideo\phan_tich\video_mau\: <id>.mp4, <id>.info.json, frames\<id>_luoi.jpg (2 khung/giây), frames\<id>_cat.txt (mốc cắt cảnh)
và in: caption, hashtag, thời lượng, khổ hình, số lần cắt cảnh -> Claude đọc ảnh lưới để rút ra phong cách.
Ghi chú: trang Facebook (danh sách video) cần đăng nhập nên không tải được; link TỪNG reel/video thì được.
"""
import json, os, re, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import kho
OUT = kho("phan_tich", "video_mau"); FR = os.path.join(OUT, "frames")      # trên Google Drive
os.makedirs(FR, exist_ok=True)
for url in sys.argv[1:]:
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "-f", "best[ext=mp4]/best", "-o", os.path.join(OUT, "%(id)s.%(ext)s"),
                        "--write-info-json", "--print", "after_move:filepath", "--no-simulate", url], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        print("LỖI tải:", url, r.stderr[-400:]); continue
    mp4 = r.stdout.strip().splitlines()[-1]; vid = os.path.splitext(os.path.basename(mp4))[0]
    info = json.load(open(os.path.join(OUT, vid + ".info.json"), encoding="utf-8"))
    dur = float(info.get("duration") or 0)
    fps = 2 if dur <= 30 else 1; n = max(1, int(dur * fps)); cols = 6; rows = -(-n // cols)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-vf", f"fps={fps},scale=200:-1,tile={cols}x{rows}", "-frames:v", "1",
                    os.path.join(FR, vid + "_luoi.jpg")], check=True)
    sc = subprocess.run(["ffmpeg", "-i", mp4, "-filter:v", "select='gt(scene,0.3)',showinfo", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    cuts = [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", sc)]
    open(os.path.join(FR, vid + "_cat.txt"), "w").write(" ".join(map(str, cuts)))
    desc = info.get("description") or info.get("title") or ""
    print(f"== {vid}  ({info.get('uploader')})\n  {dur:.1f}s  {info.get('width')}x{info.get('height')}  cắt cảnh: {len(cuts)} lần {cuts}")
    print("  caption:", desc.replace("\n", " ")[:400]); print("  hashtag:", " ".join(re.findall(r"#\w+", desc)))
    print("  lưới khung hình:", os.path.join(FR, vid + "_luoi.jpg"))
    # lời thoại (faster-whisper trong tach_nen_env) -> frames\<id>_loi.txt
    wpy = os.path.join(ROOT, "03_CONG_CU", "tach_nen_env", "Scripts", "python.exe")
    if os.path.exists(wpy):
        code = ("import subprocess,sys,numpy as np\nfrom faster_whisper import WhisperModel\n"
                "raw=subprocess.run(['ffmpeg','-v','error','-i',sys.argv[1],'-f','f32le','-ac','1','-ar','16000','-'],capture_output=True).stdout\n"
                "segs,_=WhisperModel('medium',device='cpu',compute_type='int8').transcribe(np.frombuffer(raw,np.float32),language='vi')\n"
                "print('\\n'.join(f'{s.start:5.2f}-{s.end:5.2f}  {s.text.strip()}' for s in segs))")
        t = subprocess.run([wpy, "-c", code, mp4], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONIOENCODING="utf-8")).stdout.strip()
        open(os.path.join(FR, vid + "_loi.txt"), "w", encoding="utf-8").write(t)
        print("  lời thoại:\n    " + (t.replace("\n", "\n    ") if t else "(không có lời)"))
