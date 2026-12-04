#!/usr/bin/env python3
r"""
MÁY THỢ — nhận việc (tạo ảnh / video / phân tích xu hướng) và chạy trên MÁY CỦA BẠN (có Chrome đã đăng nhập Google + ChatGPT,
ổ Google Drive G:, ffmpeg, whisper). Ghi ảnh / video thẳng vào thư mục Google Drive -> tự đồng bộ lên Google.

NHIỀU TÀI KHOẢN: mỗi tài khoản web có cổng Chrome (trang Tài khoản -> bật máy thợ) = 1 máy thợ riêng: 1 luồng trong tiến trình này,
1 Chrome riêng (cổng 9333, 9334..., hồ sơ .chrome_veo / .chrome_veo_<tài khoản>) đăng nhập Google Flow + ChatGPT CỦA tài khoản đó.
Mỗi máy thợ làm 1 việc một lúc; các máy thợ chạy song song. Kết quả vào <loại>/<tài khoản>/... trên Drive.

Hai cách chạy:
  1. Trong chương trình trên máy (app.py, không có biến TU_CHAY_VIEC=0): tự chạy, đọc / ghi CSDL trực tiếp.
  2. Nối với web trên Render:  CHAY_THO.bat  (hoặc)  python 07_WEB\tho.py --may-chu https://<tên>.onrender.com
     Mã bí mật lấy ở Render (biến TOKEN_THO) -> đặt vào biến môi trường TOKEN_THO trên máy (không ghi vào mã nguồn).
"""
import argparse, json, os, re, shutil, subprocess, sys, threading, time, urllib.request, urllib.error

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "03_CONG_CU")
sys.path.insert(0, TOOLS); sys.path.insert(0, HERE)
from loi_giong import prompt_cuoi          # noqa: E402
from kho_luu import KhoMay                 # noqa: E402
from kho import goc as goc_kho             # noqa: E402

KQ = os.path.join(ROOT, "du_lieu", "tam")          # file làm việc tạm (prompt đã gửi, video trước khi chuyển lên Drive)
PY_QA = os.path.join(TOOLS, "tach_nen_env", "Scripts", "python.exe")
TEN_OK = re.compile(r'[\\/:*?"<>|]+')
CHUA_PL = "Chưa phân loại"


def ten_thu_muc(dm):
    return (TEN_OK.sub("_", dm).strip(" .") or CHUA_PL) if dm else CHUA_PL


def tach_dm(v):
    if isinstance(v, list):
        v = ",".join(map(str, v))
    out = []
    for x in (v or "").split(","):
        x = " ".join(x.split())
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out


# ====================================================================== MÁY THỢ (mỗi tài khoản 1 Chrome riêng)
MAY_MAC_DINH = {"uid": None, "ten_dang_nhap": "", "cong": 9340, "thu_muc": "chung"}      # BẢN LOCAL: Chrome riêng cổng 9340


def cdp(may):
    return f"http://127.0.0.1:{(may or MAY_MAC_DINH)['cong']}"


def ho_so(may):
    """Thư mục hồ sơ Chrome của máy thợ: giữ đăng nhập Google + ChatGPT của tài khoản đó (KHÔNG chia sẻ)."""
    rieng = f".chrome_veo_{may.get('thu_muc') or may['cong']}"
    if may["cong"] == 9340:
        return ".chrome_veo"                               # Chrome có từ trước khi có nhiều tài khoản
    return rieng


def mo_chrome(may):
    subprocess.Popen(["cmd", "/c", os.path.join(ROOT, "MO_CHROME_VEO.bat"), str(may["cong"]), ho_so(may)], cwd=ROOT,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


# ====================================================================== 2 CÁCH NỐI VỚI DỮ LIỆU
class NoiBo:
    """Chạy trong app.py trên máy: gọi thẳng csdl."""
    def __init__(self, lam_giau):
        import csdl
        self.csdl, self.lam_giau = csdl, lam_giau

    def nhan(self):
        v = self.csdl.nhan_viec_cho()
        if not v and not self.csdl.viec_dang_lam(None) and self.csdl.day_hang(None):     # rảnh -> việc kế tiếp trong hàng chờ
            v = self.csdl.nhan_viec_cho()
        return self.lam_giau(v) if v else None

    def _goi(self, duong, du_lieu=None, lan=1):
        if duong.startswith("/api/tho/viec/"):
            return {"viec": self.csdl.lay_viec(duong.rsplit("/", 1)[1])}
        return {}

    def sua(self, vid, **kw):
        self.csdl.sua_viec(vid, **kw)

    def anh_moi(self, vid, ten, thu_muc, danh_muc, gan_vao_mau, nguoi, goc="anh"):
        self.csdl.ghi_anh_tao(ten, thu_muc, danh_muc, gan_vao_mau, nguoi, goc)

    def xu_huong_moi(self, chu_de, rel, vid, nguoi):
        self.csdl.them_xu_huong(chu_de, rel, viec_id=vid, nguoi=nguoi)

    def nhip(self, info):
        pass

    def kinh_nghiem(self):
        return self.csdl.khoi_kinh_nghiem()

    def da_huy(self, vid):
        v = self.csdl.lay_viec(vid) or {}
        return v.get("trang_thai") == "lỗi" and str(v.get("loi_chay", "")).startswith("đã huỷ")


class MayChu:
    """Máy thợ chạy riêng, nối với web trên Render qua HTTPS + mã bí mật."""
    def __init__(self, url, token, may=None):
        self.url, self.token, self.may = url.rstrip("/"), token, may       # may: máy thợ của 1 tài khoản (None: điều phối / giám sát)

    def cho_may(self, may):
        return MayChu(self.url, self.token, may)

    def _goi(self, duong, du_lieu=None, lan=3):
        h = {"Content-Type": "application/json", "X-Tho-Token": self.token, "X-Xuong": "1"}
        if self.may and self.may.get("uid") is not None:
            h["X-Tho-May"] = str(self.may["uid"])
        req = urllib.request.Request(self.url + duong, data=json.dumps(du_lieu or {}, ensure_ascii=False).encode(), method="POST", headers=h)
        for i in range(lan):
            try:
                with urllib.request.urlopen(req, timeout=90) as r:       # Render Free ngủ -> lần đầu có thể mất ~1 phút để thức
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise SystemExit("Máy chủ từ chối TOKEN_THO — mã sai. Xoá file 07_WEB/.env.tho rồi chạy lại CHAY_THO.bat và dán đúng TOKEN_THO trên Render.")
                if i == lan - 1:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if i == lan - 1:
                    raise
            time.sleep(5 * (i + 1))

    def nhan(self):
        return self._goi("/api/tho/nhan").get("viec")

    def sua(self, vid, **kw):
        self._goi(f"/api/tho/sua/{vid}", kw)

    def anh_moi(self, vid, ten, thu_muc, danh_muc, gan_vao_mau, nguoi, goc="anh"):
        self._goi("/api/tho/anh_moi", {"viec": vid, "ten": ten, "thu_muc": thu_muc, "danh_muc": danh_muc, "gan_vao_mau": gan_vao_mau,
                                       "nguoi": nguoi, "goc": goc})

    def xu_huong_moi(self, chu_de, rel, vid, nguoi):
        self._goi("/api/tho/xu_huong", {"chu_de": chu_de, "rel": rel, "viec": vid, "nguoi": nguoi})

    def nhip(self, info):
        self._goi("/api/tho/nhip", info)

    def kinh_nghiem(self):
        return self._goi("/api/tho/kinh_nghiem").get("khoi", "")

    def da_huy(self, vid):
        try:
            v = self._goi(f"/api/tho/viec/{vid}", lan=1).get("viec") or {}
        except Exception:
            return False                                   # mất mạng chốc lát: coi như chưa huỷ, lần sau hỏi lại
        return v.get("trang_thai") == "lỗi" and str(v.get("loi_chay", "")).startswith("đã huỷ")


# ====================================================================== LÀM 1 VIỆC
class DaHuy(Exception):
    """Người dùng bấm Huỷ trên web trong lúc máy thợ đang làm việc."""


def dung_cay(pid):
    """Dừng tiến trình + mọi tiến trình con (vd gen_flow -> _cho_flow)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            os.kill(pid, 9)
    except Exception:
        pass


def tab_chrome(may=None):
    """{id: url} các tab đang mở trong Chrome điều khiển của máy thợ."""
    try:
        ds = json.loads(urllib.request.urlopen(cdp(may) + "/json", timeout=5).read())
        return {t["id"]: t.get("url", "") for t in ds if t.get("type") == "page"}
    except Exception:
        return {}


def dong_tab_moi(truoc, may=None):
    """Đóng các tab ChatGPT / Flow mở ra SAU mốc 'truoc' (tab của việc vừa bị huỷ) — tab có từ trước giữ nguyên."""
    n = 0
    for i, url in tab_chrome(may).items():
        if i not in truoc and ("chatgpt.com" in url or "flow.google.com" in url or "labs.google" in url):
            try:
                urllib.request.urlopen(f"{cdp(may)}/json/close/{i}", timeout=5).read(); n += 1
            except Exception:
                pass
    return n


def chay(be, vid, cmd, may=None):
    """Chạy 1 công cụ (nối vào Chrome của máy thợ qua biến CDP), chuyển từng dòng in ra vào nhật ký việc.
    Cứ ~8 giây hỏi máy chủ: việc bị huỷ -> dừng ngay (raise DaHuy)."""
    if be.da_huy(vid):
        raise DaHuy()
    be.sua(vid, them_log="$ " + " ".join(os.path.basename(c) if os.path.sep in c else c for c in cmd[:3]) + " ...")
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8", CDP=cdp(may)))
    huy, xong = threading.Event(), threading.Event()

    def canh():
        while not xong.wait(8):
            if be.da_huy(vid):
                huy.set(); dung_cay(p.pid); return
    threading.Thread(target=canh, daemon=True).start()
    try:
        for line in p.stdout:
            line = line.rstrip()
            if line and "Warning" not in line and not line.startswith("  File ") and not huy.is_set():
                be.sua(vid, them_log=line[:300])
        p.wait()
    finally:
        xong.set()
    if huy.is_set():
        raise DaHuy()
    return p.returncode


def ten_video(vid, ten_prompt):
    luc = (f"{time.strftime('%Y')}-{vid[:2]}-{vid[2:4]} {vid[5:7]}h{vid[7:9]}" if re.match(r"\d{4}_\d{6}", vid)
           else time.strftime("%Y-%m-%d %Hh%M"))
    return TEN_OK.sub("_", f"{luc} - {ten_prompt or 'video'}").strip(" .")[:110]


def kiem_tra_video(be, vid, duong_dan, loi):
    if not (loi and os.path.exists(PY_QA)):
        return None
    be.sua(vid, trang_thai="đang kiểm tra lời")
    r = subprocess.run([PY_QA, os.path.join(TOOLS, "qa_mot_clip.py"), duong_dan, loi], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"dat": False, "loi": ["không kiểm tra được: " + (r.stderr or r.stdout)[-200:]]}


def chrome_dang_mo(may=None):
    try:
        urllib.request.urlopen(cdp(may) + "/json/version", timeout=3).read()
        return True
    except Exception:
        return False


def bao_dam_chrome(be, vid, may=None):
    """Chrome điều khiển của máy thợ (hồ sơ riêng, cổng riêng) bị đóng -> tự mở lại bằng MO_CHROME_VEO.bat, chờ tối đa 40 giây.
    Đăng nhập Google / ChatGPT nằm trong hồ sơ riêng đó nên vẫn còn sau khi mở lại."""
    may = may or MAY_MAC_DINH
    if chrome_dang_mo(may):
        return
    be.sua(vid, them_log=f"Chrome điều khiển (cổng {may['cong']}) đang đóng -> tự mở lại")
    mo_chrome(may)
    for _ in range(20):
        time.sleep(2)
        if chrome_dang_mo(may):
            time.sleep(4)                       # chờ trang tải xong
            return
    raise RuntimeError("Không mở được Chrome điều khiển — chạy MO_CHROME_VEO.bat bằng tay rồi tạo lại việc")


def luu_video(be, kho, v, out):
    """Video Flow đã tải về (out) -> video/<danh mục>/<ngày giờ - tên prompt>.mp4 trên Drive + kiểm tra lời (whisper)."""
    vid, pv = v["id"], v.get("prompt_video") or {}
    dm_v = (tach_dm(v.get("danh_muc")) or tach_dm(pv.get("danh_muc")) or [None])[0]
    goc = f"video/{v.get('tk') or 'chung'}/{ten_thu_muc(dm_v)}"          # video/<tài khoản>/<danh mục>/
    ten = ten_video(vid, pv.get("ten")); rel = f"{goc}/{ten}.mp4"; i = 1
    while kho.ton_tai(rel):
        rel = f"{goc}/{ten} ({i}).mp4"; i += 1
    os.makedirs(os.path.dirname(kho.duong_dan(rel)), exist_ok=True)
    shutil.move(out, kho.duong_dan(rel))
    be.sua(vid, video_ra=rel.split("/", 1)[1], them_log=f"đã lưu video lên Google Drive: {rel}")
    be.sua(vid, qa=kiem_tra_video(be, vid, kho.duong_dan(rel), v.get("loi", "")))
    return rel


def mo_xe_video(be, kho, v, tam, may=None):
    """Video mẫu (link / file tải lên) -> 03_CONG_CU/mo_xe_video.py -> phân tích + mẫu prompt; 3 ảnh trích vào thư viện (danh mục 'Video mẫu')."""
    vid, nguoi = v["id"], v.get("nguoi_tao")
    be.sua(vid, trang_thai="đang phân tích video mẫu")
    out = os.path.join(tam, "mau"); os.makedirs(out, exist_ok=True)
    cmd = [sys.executable, os.path.join(TOOLS, "mo_xe_video.py"), "--out", out]
    if v.get("tep"):
        f = kho.duong_dan(v.get("vi_tri_mau") or f"mau_video/{v['tep']}")
        het = time.time() + 300                  # video tải lên từ web -> Google Drive đồng bộ về máy thợ
        if not os.path.exists(f):
            be.sua(vid, trang_thai="chờ Google Drive đồng bộ video", them_log="chờ video đồng bộ về máy thợ: " + v["tep"])
        while not os.path.exists(f) and time.time() < het:
            time.sleep(10)
            if be.da_huy(vid):
                raise DaHuy()
        if not os.path.exists(f):
            raise RuntimeError("Sau 5 phút máy thợ vẫn chưa thấy video tải lên trên Google Drive: " + v["tep"])
        be.sua(vid, trang_thai="đang phân tích video mẫu")
        cmd += ["--file", f]
    else:
        cmd += ["--link", v["link"]]
    try:
        kn = be.kinh_nghiem()
        if kn:
            f_kn = os.path.join(tam, "kinh_nghiem.txt"); open(f_kn, "w", encoding="utf-8").write(kn); cmd += ["--kinh-nghiem", f_kn]
    except Exception:
        pass
    if chay(be, vid, cmd, may) or not os.path.exists(os.path.join(out, "ket_qua.json")):
        raise RuntimeError("Phân tích video mẫu chưa xong (xem nhật ký)")
    kq = json.load(open(os.path.join(out, "ket_qua.json"), encoding="utf-8"))
    dm, khung = ["Video mẫu"], []
    tm, goc = ten_thu_muc(dm[0]), f"anh_tao/{v.get('tk') or 'chung'}"
    for i in (1, 2, 3):
        src = os.path.join(out, f"khung_{i}.jpg")
        if os.path.exists(src):
            ten = f"MAU_{vid}_{i}.jpg"; dst = kho.duong_dan(f"{goc}/{tm}/{ten}")
            os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy(src, dst)
            be.anh_moi(vid, ten, tm, dm, None, nguoi, goc); khung.append(ten)
    be.sua(vid, mau=kq, khung=khung, them_log=f"Mẫu: {kq.get('ten_mau', '')} · {len(khung)} khung nét đầu video vào danh mục 'Video mẫu'"
                                               + (f" (khung tham chiếu bố cục: {khung[kq['khung_tham_chieu'] - 1]})" if kq.get("khung_tham_chieu") and len(khung) >= kq["khung_tham_chieu"] else ""))


def lam_viec(be, kho, v, may=None):
    """v đã được máy chủ 'làm giàu': prompt_anh_nd, prompt_video{noi_dung,giong,model,ten,danh_muc}, vi_tri_anh{tên: anh/..}, tk.
    may: máy thợ (cổng Chrome) của tài khoản tạo việc."""
    vid, nguoi = v["id"], v.get("nguoi_tao")
    tk = v.get("tk") or "chung"
    be.sua(vid, trang_thai="đang chạy", bat_dau=time.strftime("%H:%M:%S"))
    t0 = time.time(); tam = os.path.join(KQ, vid); os.makedirs(tam, exist_ok=True)
    tab_truoc = tab_chrome(may)                 # mốc: tab mở ra sau mốc này là của việc này (đóng khi bị huỷ)
    try:
        bao_dam_chrome(be, vid, may)             # mọi việc đều cần Chrome điều khiển (ChatGPT / Flow) của máy thợ này
        vi_tri = dict(v.get("vi_tri_anh") or {})
        anh_vao = list(v.get("anh") or [])
        # ảnh tải lên từ máy khác (web Render -> Drive API) cần vài giây - vài phút để Google Drive đồng bộ về máy thợ
        thieu = [a for a in anh_vao if not os.path.exists(kho.duong_dan(vi_tri.get(a, f"anh/{a}")))]
        if thieu:
            be.sua(vid, trang_thai="chờ Google Drive đồng bộ ảnh", them_log="chờ ảnh đồng bộ về máy thợ: " + ", ".join(thieu))
            het = time.time() + 180
            while thieu and time.time() < het:
                time.sleep(10)
                if be.da_huy(vid):
                    raise DaHuy()
                thieu = [a for a in thieu if not os.path.exists(kho.duong_dan(vi_tri.get(a, f"anh/{a}")))]
        if thieu:
            raise RuntimeError("Sau 3 phút máy thợ vẫn chưa thấy ảnh trên Google Drive (ứng dụng Google Drive trên máy thợ đang tắt "
                               "hoặc chưa đồng bộ xong): " + ", ".join(thieu) + " — tạo lại việc sau ít phút")
        if v["loai"] == "xu_huong":
            be.sua(vid, trang_thai="đang phân tích xu hướng")
            rel = f"{tk}/{TEN_OK.sub('_', v['chu_de']).strip(' .')}/{time.strftime('%Y-%m-%d_%H%M')}"     # xu_huong/<tài khoản>/<chủ đề>/<lần>
            out = kho.duong_dan(f"xu_huong/{rel}")
            cmd = [sys.executable, os.path.join(TOOLS, "xu_huong_chu_de.py"), v["chu_de"], "--out", out]
            for a in anh_vao:                            # phân tích theo ẢNH SẢN PHẨM của shop
                cmd += ["--anh", kho.duong_dan(vi_tri.get(a, f"anh/{a}")), "--ten-anh", a]
            try:                                         # kinh nghiệm của shop (video tốt, từ hay đọc sai, chủ đề đã làm)
                kn = be.kinh_nghiem()
                if kn:
                    f_kn = os.path.join(tam, "kinh_nghiem.txt"); open(f_kn, "w", encoding="utf-8").write(kn); cmd += ["--kinh-nghiem", f_kn]
            except Exception as e:
                be.sua(vid, them_log="không lấy được kinh nghiệm shop: " + str(e)[:120])
            if chay(be, vid, cmd, may) \
                    or not os.path.exists(os.path.join(out, "goi_y.json")):
                raise RuntimeError("Phân tích chưa xong (xem nhật ký)")
            be.xu_huong_moi(v["chu_de"], rel, vid, nguoi)
            be.sua(vid, xu_huong=rel, trang_thai="xong", giay_chay=round(time.time() - t0))
            return
        if v["loai"] == "mau_video":
            mo_xe_video(be, kho, v, tam, may)
            be.sua(vid, trang_thai="xong", giay_chay=round(time.time() - t0))
            return
        dm = tach_dm(v.get("danh_muc"))
        if v["loai"] in ("anh", "anh_video"):
            nd = v.get("prompt_anh_text") or v.get("prompt_anh_nd")
            if not nd:
                raise RuntimeError("Không thấy prompt ảnh")
            be.sua(vid, trang_thai="ChatGPT đang tạo ảnh")
            pf = os.path.join(tam, "prompt_anh.txt"); open(pf, "w", encoding="utf-8").write(nd)
            ten = f"AI_{time.strftime('%m%d_%H%M%S')}_{vid[-4:]}.png"
            tm, goc = ten_thu_muc(dm[0] if dm else None), f"anh_tao/{tk}"   # ảnh AI = kết quả -> anh_tao/<tài khoản>/
            out = kho.duong_dan(f"{goc}/{tm}/{ten}"); os.makedirs(os.path.dirname(out), exist_ok=True)
            cmd = [sys.executable, os.path.join(TOOLS, "gen_chatgpt_anh.py"), "--prompt", pf, "--out", out]
            for a in anh_vao:
                cmd += ["--anh", kho.duong_dan(vi_tri.get(a, f"anh/{a}"))]
            if chay(be, vid, cmd, may) or not os.path.exists(out):
                raise RuntimeError("ChatGPT không tạo được ảnh (xem nhật ký)")
            be.anh_moi(vid, ten, tm, dm, v.get("gan_vao_mau"), nguoi, goc)
            be.sua(vid, anh_ra=ten, them_log=f"đã lưu ảnh lên Google Drive: {goc}/{tm}/{ten}")
            anh_vao, vi_tri[ten] = [ten], f"{goc}/{tm}/{ten}"
        if v["loai"] in ("video", "anh_video"):
            pv = v.get("prompt_video") or {}
            than = v.get("prompt_video_text") or pv.get("noi_dung")
            if not than:
                raise RuntimeError("Không thấy prompt video")
            prompt = prompt_cuoi(than, v.get("loi", ""), v.get("giong") or pv.get("giong"))   # prompt viết đủ -> gửi nguyên văn
            be.sua(vid, trang_thai="Flow đang tạo video")
            pf = os.path.join(tam, "prompt_video.txt"); open(pf, "w", encoding="utf-8").write(prompt)
            out = os.path.join(tam, "video.mp4")
            cmd = [sys.executable, os.path.join(TOOLS, "gen_flow.py"), "--prompt", pf, "--giay", str(v["giay"]),
                   "--model", v.get("model") or pv.get("model") or "Omni 1.2 Flash", "--out", out,
                   "--ti-le", v.get("ti_le") or "9:16", "--res", v.get("res") or "720p", "--xuat", v.get("xuat") or "1080p"]
            for a in anh_vao:
                cmd += ["--anh", kho.duong_dan(vi_tri.get(a, f"anh/{a}"))]
            if chay(be, vid, cmd, may) or not os.path.exists(out):
                raise RuntimeError("Flow không tạo được video (xem nhật ký)")
            luu_video(be, kho, v, out)
        be.sua(vid, trang_thai="xong", giay_chay=round(time.time() - t0))
    except DaHuy:
        n = dong_tab_moi(tab_truoc, may)
        be.sua(vid, them_log=f"máy thợ đã dừng việc bị huỷ" + (f", đóng {n} tab Chrome của việc này" if n else ""),
               giay_chay=round(time.time() - t0))
        print(time.strftime("%H:%M:%S"), "đã dừng việc bị huỷ", vid, flush=True)
    except Exception as e:
        be.sua(vid, trang_thai="lỗi", loi_chay=str(e), giay_chay=round(time.time() - t0))


# ====================================================================== TRẠNG THÁI MÁY THỢ
_KHOA_PW = threading.Lock()                          # các luồng máy thợ kiểm tra Chrome lần lượt (Playwright không chia sẻ giữa luồng)


def kiem_tra_chrome(may=None):
    if not chrome_dang_mo(may):
        return {"chrome": False, "google": False, "chatgpt": False}
    try:
        from playwright.sync_api import sync_playwright
        with _KHOA_PW, sync_playwright() as p:
            ck = p.chromium.connect_over_cdp(cdp(may)).contexts[0].cookies()
            return {"chrome": True, "google": any(k["name"] in ("SID", "__Secure-1PSID") for k in ck),
                    "chatgpt": any("chatgpt.com" in k["domain"] and "session-token" in k["name"] for k in ck)}
    except Exception:
        return {"chrome": False, "google": False, "chatgpt": False}


# ====================================================================== HẠN MỨC: tín dụng Flow, lượt ChatGPT, dung lượng Drive
HAN = {}                                             # cổng -> {"tin_flow", "tin_luc", "gpt_het", "gpt_tb", "gpt_luc"}
LOAI_FLOW = ("video", "anh_video")
LOAI_GPT = ("anh", "anh_video", "xu_huong", "mau_video")
HET_LUOT_GPT = re.compile(r"limit|giới hạn|hết lượt|reset|đặt lại sau|try again (later|in)|thử lại sau|quá nhiều yêu cầu|too many", re.I)


def doc_tin_flow(may=None):
    """Mở tab mới trong Chrome của máy thợ -> flow.google.com -> menu tài khoản -> 'N tín dụng Google Flow'. Đóng tab. Lỗi -> None."""
    if not chrome_dang_mo(may):
        return None
    try:
        from playwright.sync_api import sync_playwright
        with _KHOA_PW, sync_playwright() as p:
            pg = p.chromium.connect_over_cdp(cdp(may)).contexts[0].new_page()
            try:
                pg.goto("https://flow.google.com/", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(6000)
                nut = pg.locator("button:has(img[src*='googleusercontent']), a:has(img[src*='googleusercontent'])")
                if nut.count():
                    nut.last.click()
                else:                                   # ảnh đại diện góc phải trên
                    pg.mouse.click((pg.viewport_size or {"width": 1584})["width"] - 57, 40)
                pg.wait_for_timeout(2500)
                body = pg.inner_text("body")
                m = re.search(r"(\d[\d.,]*)\s*(tín dụng Google Flow|Google Flow credits?)", body, re.I) or re.search(r"(\d[\d.,]*)\s*(tín dụng|credits?)", body, re.I)
                return int(re.sub(r"\D", "", m.group(1))) if m else None
            finally:
                pg.close()
    except Exception as e:
        print(time.strftime("%H:%M:%S"), "không đọc được tín dụng Flow:", str(e)[:120], flush=True)
        return None


def cap_nhat_han(be, kho, may, v=None):
    """Sau 1 việc (hoặc lúc khởi động): đọc lại tín dụng Flow nếu việc có dùng Flow; trạng thái lượt ChatGPT theo kết quả việc."""
    h = HAN.setdefault((may or MAY_MAC_DINH)["cong"], {})
    if v is None or v.get("loai") in LOAI_FLOW:
        t = doc_tin_flow(may)
        if t is not None:
            h.update(tin_flow=t, tin_luc=time.strftime("%d/%m %H:%M"))
    if v and v.get("loai") in LOAI_GPT:
        try:
            kq = be._goi(f"/api/tho/viec/{v['id']}").get("viec") or {}
        except Exception:
            kq = {}
        loi = str(kq.get("loi_chay") or "")
        if kq.get("trang_thai") == "lỗi" and HET_LUOT_GPT.search(loi) and not loi.startswith("đã huỷ"):
            h.update(gpt_het=True, gpt_tb=loi[:200], gpt_luc=time.strftime("%d/%m %H:%M"))
        elif kq.get("trang_thai") == "xong" or (kq.get("trang_thai") == "lỗi" and v.get("loai") == "anh_video" and kq.get("anh_ra")):
            h.update(gpt_het=False, gpt_tb="", gpt_luc=time.strftime("%d/%m %H:%M"))


def dung_luong(kho):
    """Dung lượng Google Drive (ổ Drive for desktop báo đúng hạn mức tài khoản): (trống GB, tổng GB) hoặc None."""
    try:
        d = shutil.disk_usage(kho.duong_dan(""))
        return {"drive_trong": round(d.free / 2**30, 1), "drive_tong": round(d.total / 2**30, 1)}
    except Exception:
        return {}


def vong_lap(be, kho, nghi=8, dung=None, may=None):
    """1 máy thợ: hỏi việc mới liên tục; mỗi ~60 giây báo trạng thái Chrome / Drive về máy chủ."""
    nhip_cuoi = 0; info = {}; han_luc = 0
    ten = f"[{(may or {}).get('ten_dang_nhap') or 'máy thợ'}:{(may or MAY_MAC_DINH)['cong']}]"
    while not (dung and dung.is_set()):
        try:
            if time.time() - han_luc > 3 * 3600:          # lúc khởi động + mỗi 3 giờ khi rảnh: đọc tín dụng Flow
                han_luc = time.time(); cap_nhat_han(be, kho, may)
            if time.time() - nhip_cuoi > 60:
                info = {**kiem_tra_chrome(may), "kho_ok": kho.co_san(), "may": os.environ.get("COMPUTERNAME", ""), "cong": (may or MAY_MAC_DINH)["cong"],
                        **dung_luong(kho), **HAN.get((may or MAY_MAC_DINH)["cong"], {})}
                be.nhip(info); nhip_cuoi = time.time()
            v = be.nhan()
            if v:
                print(time.strftime("%H:%M:%S"), ten, "nhận việc", v["id"], v["loai"], flush=True)
                # trong lúc làm việc dài (Flow chờ tới 15 phút) vẫn báo "còn sống" mỗi 60 giây -> web không báo máy thợ tắt
                xong = threading.Event()
                def nhip_nen(info=info):
                    while not xong.wait(60):
                        try:
                            be.nhip({**info, "dang_lam": v["id"]})
                        except Exception:
                            pass
                threading.Thread(target=nhip_nen, daemon=True).start()
                ma = (may or MAY_MAC_DINH)["cong"]; DANG_LAM.add(ma)
                try:
                    lam_viec(be, kho, v, may)
                finally:
                    xong.set(); DANG_LAM.discard(ma)
                print(time.strftime("%H:%M:%S"), ten, "xong việc", v["id"], flush=True)
                try:
                    cap_nhat_han(be, kho, may, v)            # sau mỗi việc: tín dụng Flow / lượt ChatGPT của máy này
                    if v.get("loai") in LOAI_FLOW:
                        han_luc = time.time()
                except Exception:
                    pass
                nhip_cuoi = 0
                continue
        except SystemExit:
            raise
        except Exception as e:
            print(time.strftime("%H:%M:%S"), ten, "lỗi kết nối:", str(e)[:200], "- thử lại sau", flush=True)
            time.sleep(20)
        time.sleep(nghi)


F_CAU_HINH = os.path.join(HERE, ".env.tho")      # MAY_CHU + TOKEN_THO trên máy này (đã chặn trong .gitignore)


def doc_cau_hinh():
    ch = {}
    if os.path.exists(F_CAU_HINH):
        for line in open(F_CAU_HINH, encoding="utf-8-sig"):
            if "=" in line:
                k, v = line.strip().split("=", 1); ch[k.strip()] = v.strip().strip('"').strip("'")
    return ch


def hoi_cau_hinh():
    """Lần đầu chạy: hỏi link web + mã máy thợ rồi lưu vào 07_WEB/.env.tho (không phải gõ setx)."""
    import getpass
    print("=== CÀI ĐẶT MÁY THỢ (chỉ hỏi 1 lần) ===")
    url = ""
    while not re.match(r"https?://\S+", url):
        url = input("Dán link web trên Render (vd https://xuong-video-xxxx.onrender.com): ").strip().rstrip("/")
    tk = ""
    while len(tk) < 8:
        tk = getpass.getpass("Dán TOKEN_THO (Render -> Environment; khi dán sẽ KHÔNG hiện chữ, dán xong nhấn Enter): ").strip()
    open(F_CAU_HINH, "w", encoding="utf-8").write(f"MAY_CHU={url}\nTOKEN_THO={tk}\n")
    print(f"Đã lưu vào {F_CAU_HINH}. Muốn đổi: xoá file này rồi chạy lại.\n")
    return url, tk


_KHOA_1_MAY_THO = None


def chi_1_may_tho():
    """Mỗi máy tính chỉ 1 máy thợ (lỡ bấm CHAY_THO.bat 2 lần -> 2 việc chạy song song, nhiều tab Chrome).
    Giữ 1 cổng nội bộ suốt lúc chạy; cổng đã bị giữ = đã có máy thợ khác đang chạy."""
    global _KHOA_1_MAY_THO
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 47129))
    except OSError:
        print("Máy thợ ĐÃ ĐANG CHẠY ở một cửa sổ khác trên máy này — không mở thêm (cửa sổ đó đã chạy đủ máy thợ của mọi tài khoản).")
        try:
            input("Nhấn Enter để đóng cửa sổ này...")
        except EOFError:
            pass
        raise SystemExit(0)
    _KHOA_1_MAY_THO = s


def main():
    chi_1_may_tho()
    ch = doc_cau_hinh()
    ap = argparse.ArgumentParser(description="Máy thợ: chạy việc tạo ảnh / video cho web trên Render")
    ap.add_argument("--may-chu", default=os.environ.get("MAY_CHU") or ch.get("MAY_CHU", ""), help="vd https://xuong-video.onrender.com")
    a = ap.parse_args()
    token = os.environ.get("TOKEN_THO") or ch.get("TOKEN_THO", "")
    if not a.may_chu or not token:
        a.may_chu, token = hoi_cau_hinh()
    a.may_chu = a.may_chu.rstrip("/")
    kho = KhoMay(goc_kho())
    if not kho.co_san():
        raise SystemExit(f"Không thấy kho {kho.goc} — mở Google Drive cho máy tính trước.")
    be = MayChu(a.may_chu, token)
    print(f"Máy thợ nối với {a.may_chu} · kho {kho.goc} · Ctrl+C để dừng", flush=True)
    dieu_phoi(be, kho)


def chay_1_may(be, kho, may, dung):
    """Luồng của 1 máy thợ: mở Chrome riêng nếu đang đóng, báo khởi động (việc dở dang của máy này -> lỗi), rồi nhận việc."""
    b = be.cho_may(may)
    if not chrome_dang_mo(may):
        print(time.strftime("%H:%M:%S"), f"[{may['ten_dang_nhap']}:{may['cong']}] mở Chrome riêng (hồ sơ {ho_so(may)})", flush=True)
        mo_chrome(may)
    while not dung.is_set():
        try:
            b._goi("/api/tho/khoi_dong"); break
        except SystemExit:
            raise
        except Exception as e:
            print(time.strftime("%H:%M:%S"), "chưa nối được máy chủ:", str(e)[:150], flush=True); time.sleep(20)
    vong_lap(b, kho, dung=dung, may=may)


# ====================================================================== DỌN CUỐI NGÀY -> Ổ D
GOC_KET_QUA = ("anh_tao", "video", "xu_huong", "mau_video")      # ảnh phôi anh/ giữ nguyên
DANG_LAM = set()                                                 # uid máy thợ đang làm việc (dọn chờ tất cả rảnh)


def thu_muc_luu_tru():
    return os.environ.get("LUU_TRU") or doc_cau_hinh().get("LUU_TRU") or r"D:\XuongVideo_LuuTru"


def don_cuoi_ngay(kho, muc=None, tk=None):
    """Chuyển kết quả trên Drive (muc ⊆ anh_tao/, video/, xu_huong/, mau_video/; tk = chỉ các thư mục tài khoản này, None = tất cả
    kể cả dữ liệu cũ) sang <ổ D>/<YYYY-MM-DD>/<thư mục cũ>/...
    Trùng tên (dọn 2 lần trong ngày) -> thêm (1), (2). Kiểm tra chỗ trống trước khi chuyển. Trả dict báo cáo cho máy chủ."""
    goc_d = thu_muc_luu_tru()
    o = os.path.splitdrive(goc_d)[0] + os.sep
    if not os.path.exists(o):
        return {"ok": False, "loi": f"Không thấy ổ {o} trên máy thợ — cắm / mở ổ rồi bấm dọn lại (hoặc đặt LUU_TRU trong 07_WEB/.env.tho)"}
    ngay = time.strftime("%Y-%m-%d"); dich_goc = os.path.join(goc_d, ngay)
    muc = [g for g in (muc or GOC_KET_QUA) if g in GOC_KET_QUA]
    nguon = [f"{g}/{t}" for g in muc for t in tk] if tk else muc
    tep = []
    for g in nguon:
        src = kho.duong_dan(g)
        if os.path.isdir(src):
            for thu, _, fs in os.walk(src):
                tep += [os.path.join(thu, x) for x in fs if not x.startswith((".", "~$")) and x != "desktop.ini"]
    if not tep:
        return {"ok": True, "thu_muc": dich_goc, "so_file": 0, "mb": 0, "chi_tiet": "Không có file nào trong các mục đã chọn để dọn"}
    tong = sum(os.path.getsize(p) for p in tep if os.path.exists(p))
    trong = shutil.disk_usage(o).free
    if tong > trong * 0.95:
        return {"ok": False, "loi": f"Ổ {o} không đủ chỗ: cần {tong / 2**30:.1f} GB, còn trống {trong / 2**30:.1f} GB — dọn bớt ổ {o} rồi bấm lại"}
    da, video, loi = 0, [], []
    for p in tep:
        rel = os.path.relpath(p, kho.duong_dan("")).replace("\\", "/")        # vd video/Admin/Tết/a.mp4
        dich = os.path.join(dich_goc, *rel.split("/")); goc, duoi = os.path.splitext(dich); i = 1
        while os.path.exists(dich):
            dich = f"{goc} ({i}){duoi}"; i += 1
        try:
            os.makedirs(os.path.dirname(dich), exist_ok=True)
            shutil.move(p, dich); da += 1                                       # khác ổ = chép rồi xoá khỏi Drive
            if rel.startswith("video/"):
                video.append(rel[len("video/"):])
        except Exception as e:
            loi.append(f"{rel}: {str(e)[:80]}")
    for g in muc:                                                               # bỏ thư mục con rỗng, giữ thư mục gốc
        src = kho.duong_dan(g)
        for thu, _, _ in sorted(os.walk(src), key=lambda x: -len(x[0])) if os.path.isdir(src) else []:
            if thu != src:
                try:
                    os.rmdir(thu)
                except OSError:
                    pass
    return {"ok": not loi or da > 0, "thu_muc": dich_goc, "so_file": da, "mb": round(tong / 2**20), "video": video,
            "loi": ("; ".join(loi[:5]) + (f" (+{len(loi) - 5} lỗi nữa)" if len(loi) > 5 else "")) if loi else None,
            "chi_tiet": f"{da}/{len(tep)} file" + (f", {len(loi)} file lỗi (đang mở / bị khoá)" if loi else "")}


def kiem_tra_don(be, kho):
    try:
        d = be._goi("/api/tho/don", lan=1).get("don")
    except SystemExit:
        raise
    except Exception:
        return
    if not d:
        return
    het = time.time() + 900
    while DANG_LAM and time.time() < het:              # máy chủ đã ngừng giao việc; chờ việc dở (nếu có) xong
        time.sleep(5)
    print(time.strftime("%H:%M:%S"), f"DỌN CUỐI NGÀY (bởi {d.get('nguoi', '?')}; {d.get('mo_ta', 'tất cả')}): chuyển sang {thu_muc_luu_tru()}", flush=True)
    try:
        kq = don_cuoi_ngay(kho, d.get("muc"), d.get("tk")) if not DANG_LAM else {"ok": False, "loi": "Còn việc đang chạy sau 15 phút — dọn lại sau"}
    except Exception as e:
        kq = {"ok": False, "loi": str(e)[:300]}
    print(time.strftime("%H:%M:%S"), "dọn xong:" if kq.get("ok") else "dọn LỖI:", kq.get("chi_tiet") or "", kq.get("loi") or "", "->", kq.get("thu_muc", ""), flush=True)
    be._goi("/api/tho/don_xong", kq)


def chuyen_rac_sang_d(be, kho):
    """Xoá vĩnh viễn trên web = chuyển file thung_rac/<tên> sang <ổ D>/<YYYY-MM-DD>/da_xoa/<tên> (trùng tên thêm (1))."""
    try:
        j = be._goi("/api/tho/chuyen_d", lan=1)
    except SystemExit:
        raise
    except Exception:
        return
    ds, txt = j.get("ten") or [], j.get("txt") or []
    if not ds and not txt:
        return
    goc_d = thu_muc_luu_tru(); o = os.path.splitdrive(goc_d)[0] + os.sep
    dich_goc = os.path.join(goc_d, time.strftime("%Y-%m-%d"), "da_xoa")
    xong, loi = [], {}
    for ten in ds:
        src = kho.duong_dan(f"thung_rac/{os.path.basename(ten)}")
        try:
            if not os.path.exists(o):
                raise RuntimeError(f"không thấy ổ {o} trên máy thợ")
            if not os.path.exists(src):
                xong.append(ten); continue                  # đã không còn trên Drive
            if os.path.getsize(src) > shutil.disk_usage(o).free * 0.95:
                raise RuntimeError(f"ổ {o} không đủ chỗ")
            os.makedirs(dich_goc, exist_ok=True)
            dich = os.path.join(dich_goc, os.path.basename(ten)); g, d = os.path.splitext(dich); i = 1
            while os.path.exists(dich):
                dich = f"{g} ({i}){d}"; i += 1
            shutil.move(src, dich); xong.append(ten)
        except Exception as e:
            loi[ten] = str(e)[:150]
    for t in txt:                                       # prompt / kết quả xoá vĩnh viễn -> file .txt
        try:
            if not os.path.exists(o):
                raise RuntimeError(f"không thấy ổ {o} trên máy thợ")
            thu = os.path.join(dich_goc, re.sub(r"[^\w-]", "_", t.get("thu_muc") or "khac")); os.makedirs(thu, exist_ok=True)
            dich = os.path.join(thu, os.path.basename(t["ten"])); g, d = os.path.splitext(dich); i = 1
            while os.path.exists(dich):
                dich = f"{g} ({i}){d}"; i += 1
            with open(dich, "w", encoding="utf-8-sig") as fp:          # utf-8 có BOM: Notepad mở đúng tiếng Việt
                fp.write(t.get("noi_dung") or "")
            xong.append(t["ten"])
        except Exception as e:
            loi[t["ten"]] = str(e)[:150]
    print(time.strftime("%H:%M:%S"), f"xoá vĩnh viễn -> ổ D: {len(xong)} file vào {dich_goc}" + (f", lỗi {len(loi)}: {list(loi.values())[:2]}" if loi else ""), flush=True)
    be._goi("/api/tho/chuyen_d_xong", {"xong": xong, "loi": loi, "thu_muc": dich_goc})


def dieu_phoi(be, kho):
    """Mỗi tài khoản có cổng Chrome = 1 luồng máy thợ. Mỗi 60 giây đọc lại danh sách: thêm máy mới, dừng máy đã tắt (sau việc đang làm).
    Mỗi 15 giây hỏi lệnh Dọn cuối ngày."""
    luong = {}                                          # uid -> (thread, sự kiện dừng, cổng)
    while True:
        try:
            ds = be._goi("/api/tho/khoi_dong").get("may") or []
        except SystemExit:
            raise
        except Exception as e:
            print(time.strftime("%H:%M:%S"), "chưa lấy được danh sách máy thợ:", str(e)[:150], flush=True); time.sleep(30); continue
        moi = {m["uid"]: m for m in ds}
        for uid, (t, d, cong) in list(luong.items()):
            if uid not in moi or moi[uid]["cong"] != cong or not t.is_alive():
                d.set()
                if not t.is_alive():
                    luong.pop(uid)
        for uid, m in moi.items():
            if uid not in luong:
                d = threading.Event()
                t = threading.Thread(target=chay_1_may, args=(be, kho, m, d), daemon=True, name=f"may_{m['ten_dang_nhap']}")
                t.start(); luong[uid] = (t, d, m["cong"])
                print(time.strftime("%H:%M:%S"), f"máy thợ của {m['ho_ten'] or m['ten_dang_nhap']}: Chrome cổng {m['cong']}, "
                      f"hồ sơ {ho_so(m)}, kết quả vào <loại>/{m['thu_muc']}/", flush=True)
        if not moi:
            print(time.strftime("%H:%M:%S"), "chưa tài khoản nào bật máy thợ (trang Tài khoản trên web)", flush=True)
        for _ in range(4):
            kiem_tra_don(be, kho)
            chuyen_rac_sang_d(be, kho)
            time.sleep(15)


if __name__ == "__main__":
    main()
