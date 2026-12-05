#!/usr/bin/env python3
r"""
XƯỞNG VIDEO — web: giao diện, đăng nhập, tài khoản, ảnh, prompt, danh mục, hàng đợi việc, xu hướng.

Hai cách chạy (cùng 1 mã nguồn):
  TRÊN MÁY  (CHAY_WEB.bat -> http://127.0.0.1:5005): CSDL SQLite 07_WEB/du_lieu.db, kho = thư mục Google Drive G:\My Drive\XuongVideo,
            máy thợ chạy ngay trong chương trình.
  TRÊN RENDER (miễn phí): CSDL Neon (DATABASE_URL), kho = Google Drive API (GOOGLE_*), việc do MÁY THỢ trên máy bạn nhận và chạy
            (07_WEB/tho.py, xác thực bằng TOKEN_THO). Xem README.md mục "Đưa lên Render".
"""
import hmac, json, os, re, secrets, sys, threading, time
from datetime import timedelta
from functools import wraps
from flask import Flask, jsonify, request, send_from_directory, send_file, abort, session, redirect
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash, check_password_hash

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "03_CONG_CU")
sys.path.insert(0, TOOLS); sys.path.insert(0, HERE)
import csdl                                     # noqa: E402
import kho_luu                                  # noqa: E402
from kho import goc as goc_kho                  # noqa: E402
from loi_giong import ghep_prompt, kiem_tra_loi, tach_loi, doan_toc_do  # noqa: E402

# BẢN LOCAL: không đăng nhập, CSDL SQLite + dữ liệu trong thư mục du_lieu/ của project, máy thợ chạy ngay trong chương trình,
# xoá = xoá hẳn khỏi ổ (không thùng rác, không chuyển đi đâu).
CHAY_LOCAL = True
os.environ.pop("DATABASE_URL", None); os.environ.pop("GOOGLE_REFRESH_TOKEN", None)
TREN_MAY_CHU = False
TU_CHAY_VIEC = True
TOKEN_THO = os.environ.get("TOKEN_THO", "")
csdl.khoi_tao()
KHO = kho_luu.tao_kho(goc_kho())               # KhoMay (G:\My Drive\XuongVideo) hoặc KhoDrive (Google Drive API)
csdl.KHO = KHO
RAC = os.path.join(ROOT, "du_lieu", "tam_rac")     # (bản local không dùng thùng rác)
os.makedirs(RAC, exist_ok=True)
CHUA_PL, TEN_OK = csdl.CHUA_PL, re.compile(r'[\\/:*?"<>|]+')

app = Flask(__name__, static_folder=None)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)       # Render đứng sau proxy HTTPS
if os.environ.get("SECRET_KEY"):
    app.secret_key = os.environ["SECRET_KEY"]
else:
    F_KHOA = os.path.join(HERE, ".khoa_phien")
    if not os.path.exists(F_KHOA):
        open(F_KHOA, "w").write(secrets.token_hex(32))
    app.secret_key = open(F_KHOA).read().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=TREN_MAY_CHU,
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=12), MAX_CONTENT_LENGTH=100 * 1024 * 1024)
SAI_DN = {}                                     # đếm đăng nhập sai: (tên, ip) -> [số lần, khoá đến]
NHIP_THO = {}                                   # trạng thái máy thợ báo về (Chrome, Google, ChatGPT, kho)


# =================================================================== VIỆC: làm giàu thông tin để máy thợ chạy được
def lam_giau(v):
    """Thêm nội dung prompt + vị trí ảnh trong kho vào việc (máy thợ không đọc CSDL trực tiếp khi chạy với Render)."""
    if not v:
        return v
    if v.get("mau_anh") and not v.get("prompt_anh_text"):
        v["prompt_anh_nd"] = (csdl.lay_prompt(v["mau_anh"]) or {}).get("noi_dung")
    if v.get("mau_video"):
        m = csdl.lay_prompt(v["mau_video"]) or {}
        v["prompt_video"] = {k: m.get(k) for k in ("noi_dung", "giong", "model", "ten", "danh_muc")}
    v["vi_tri_anh"] = {a: csdl.rel_anh(a) for a in v.get("anh") or []}
    u = csdl.lay_nguoi_dung(v["nguoi_tao"]) if v.get("nguoi_tao") else None
    v["tk"] = csdl.thu_muc_tk(u["ten_dang_nhap"] if u else None)    # kết quả vào <loại>/<tk>/... (cuối ngày dọn theo tài khoản)
    if v.get("loai") == "mau_video" and v.get("tep"):
        v["vi_tri_mau"] = f"mau_video/{v['tep']}"
    if v.get("ten_y") and not v.get("mau_video"):             # việc từ ý tưởng Xu hướng: tên file video = tên ý tưởng
        v["prompt_video"] = {**(v.get("prompt_video") or {}), "ten": v["ten_y"]}
    elif v.get("ke_hoach") and not v.get("mau_video"):        # việc cũ từ thẻ kế hoạch
        try:
            v["prompt_video"] = {**(v.get("prompt_video") or {}), "ten": csdl.ten_ke_hoach(v["ke_hoach"])}
        except Exception:
            pass
    return v


# =================================================================== DỌN CUỐI NGÀY: kết quả trên Drive -> ổ D của PC (máy thợ chuyển)
def don_tt():
    """{trang_thai: yeu_cau|dang|xong|loi, luc, nguoi, ...} của lần dọn gần nhất."""
    try:
        return json.loads(csdl.cau_hinh("don_cuoi_ngay") or "{}")
    except Exception:
        return {}


def dang_don():
    d = don_tt()
    if d.get("trang_thai") in ("yeu_cau", "dang") and time.time() - d.get("ts", 0) > 3600:     # máy thợ mất giữa chừng > 1 giờ
        d.update(trang_thai="loi", loi="Máy thợ không báo kết quả dọn sau 1 giờ — kiểm tra ổ D rồi bấm dọn lại")
        csdl.cau_hinh("don_cuoi_ngay", json.dumps(d, ensure_ascii=False))
    return d.get("trang_thai") in ("yeu_cau", "dang")


def danh_dau_viec_do_dang(ly_do, uid=None):
    """uid = máy thợ (id chủ máy): cả việc của các tài khoản dùng chung máy đó."""
    bd = csdl.ban_do_may(ca_khi_tat=True)
    for v in csdl.ds_viec(1000):
        if v["trang_thai"] not in ("chờ", "xong", "lỗi", "xếp hàng") and (uid is None or bd.get(v.get("nguoi_tao")) == uid):
            csdl.sua_viec(v["id"], trang_thai="lỗi", loi_chay=ly_do)


# =================================================================== ĐĂNG NHẬP + PHÂN QUYỀN
def nguoi_hien_tai():
    uid = session.get("uid")
    if not uid:
        return None
    u = csdl.lay_nguoi_dung(uid)
    if not u or not u["kich_hoat"] or session.get("pb") != u["mat_khau_hash"][-12:]:   # đổi mật khẩu / bị khoá -> phiên cũ hết hiệu lực
        session.clear(); return None
    return u


def nguoi_local():
    u = csdl.lay_nguoi_dung(ten="local")
    if not u:
        csdl.them_nguoi_dung("local", "Tôi", generate_password_hash(secrets.token_hex(16)), "quan_tri")
        u = csdl.lay_nguoi_dung(ten="local")
    return u


MO_KHONG_CAN_DN = {"/dang_nhap", "/api/dang_nhap", "/api/khoi_tao", "/api/phien", "/suc_khoe"}


@app.get("/font/<ten>")
def font(ten):
    return send_from_directory(os.path.join(HERE, "font"), os.path.basename(ten), max_age=86400)


@app.get("/suc_khoe")
def suc_khoe():
    return jsonify(ok=True)


@app.before_request
def kiem_tra_dang_nhap():
    if request.path.startswith("/api/tho/"):                    # máy thợ: xác thực bằng mã bí mật, không dùng phiên đăng nhập
        tk = request.headers.get("X-Tho-Token", "")
        if not TOKEN_THO or not hmac.compare_digest(tk, TOKEN_THO):
            return jsonify(loi="Sai mã máy thợ"), 403
        return None
    if request.path in MO_KHONG_CAN_DN or request.path.startswith("/font/"):
        return None
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Xuong") != "1":     # chống gửi lệnh giả mạo từ trang khác
        return jsonify(loi="Thiếu tiêu đề bảo mật"), 403
    request.u = nguoi_local()                                   # bản local: không đăng nhập
    return None


def chi_quan_tri(f):
    @wraps(f)
    def g(*a, **k):
        if request.u["vai_tro"] != "quan_tri":
            return jsonify(loi="Chỉ quản trị viên được làm việc này"), 403
        return f(*a, **k)
    return g


def kiem_mat_khau(mk):
    if len(mk or "") < 8:
        return "Mật khẩu tối thiểu 8 ký tự"
    if not (re.search(r"[A-Za-zÀ-ỹ]", mk) and re.search(r"\d", mk)):
        return "Mật khẩu cần có cả chữ và số"
    return None


def kiem_ten(ten):
    return None if re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", ten or "") else "Tên đăng nhập 3-32 ký tự: chữ không dấu, số, dấu . _ -"


def vao_phien(u):
    session.clear(); session.permanent = True
    session["uid"] = u["id"]; session["pb"] = u["mat_khau_hash"][-12:]
    csdl.sua_nguoi_dung(u["id"], dang_nhap_cuoi=csdl.bay_gio())


@app.get("/dang_nhap")
def trang_dang_nhap():
    return redirect("/")


@app.get("/api/phien")
def api_phien():
    u = nguoi_local()
    return jsonify(can_khoi_tao=False, local=True,
                   nguoi=({k: u.get(k) for k in ("id", "ten_dang_nhap", "ho_ten", "vai_tro", "chung_du_lieu")} if u else None))


@app.post("/api/khoi_tao")
def api_khoi_tao():
    """Chỉ dùng được khi CSDL chưa có tài khoản nào: tạo quản trị viên đầu tiên."""
    if csdl.so_nguoi_dung() > 0:
        return jsonify(loi="Đã có tài khoản — hãy đăng nhập"), 403
    j = request.json or {}
    loi = kiem_ten(j.get("ten_dang_nhap")) or kiem_mat_khau(j.get("mat_khau"))
    if loi:
        return jsonify(loi=loi), 400
    uid = csdl.them_nguoi_dung(j["ten_dang_nhap"], (j.get("ho_ten") or j["ten_dang_nhap"]).strip(), generate_password_hash(j["mat_khau"]), "quan_tri")
    vao_phien(csdl.lay_nguoi_dung(uid))
    return jsonify(ok=True)


@app.post("/api/dang_nhap")
def api_dang_nhap():
    j = request.json or {}
    ten, mk, ip = (j.get("ten_dang_nhap") or "").strip(), j.get("mat_khau") or "", request.remote_addr
    k = (ten.lower(), ip); dem = SAI_DN.get(k, [0, 0])
    if dem[1] > time.time():
        return jsonify(loi=f"Sai quá nhiều lần — thử lại sau {int(dem[1] - time.time()) // 60 + 1} phút"), 429
    u = csdl.lay_nguoi_dung(ten=ten)
    ok = bool(u and check_password_hash(u["mat_khau_hash"], mk))
    csdl.ghi_dang_nhap(ten, u["id"] if u else None, ok and u["kich_hoat"], ip)
    if not ok:
        dem[0] += 1
        if dem[0] >= 5:
            dem = [0, time.time() + 300]
        SAI_DN[k] = dem
        return jsonify(loi="Sai tên đăng nhập hoặc mật khẩu"), 401
    if not u["kich_hoat"]:
        return jsonify(loi="Tài khoản đang bị khoá — liên hệ quản trị viên"), 403
    SAI_DN.pop(k, None); vao_phien(u)
    return jsonify(ok=True)


@app.post("/api/dang_xuat")
def api_dang_xuat():
    session.clear()
    return jsonify(ok=True)


def thay_duoc(ds, khoa="nguoi_tao", chi=None):
    """Lọc danh sách theo quyền xem dữ liệu của người đang đăng nhập (chi(x)=False: mục luôn chung, không lọc)."""
    ids = csdl.chu_thay_duoc(request.u)
    if ids is None:
        return ds
    return [x for x in ds if (chi and not chi(x)) or x.get(khoa) in ids]


@app.post("/api/toi/chung_du_lieu")
def api_toi_chung_du_lieu():
    """Tự bật / tắt dùng chung dữ liệu: bật = thấy dữ liệu của các tài khoản cũng bật và họ thấy của mình."""
    bat = bool((request.get_json(silent=True) or {}).get("bat"))
    csdl.sua_nguoi_dung(request.u["id"], chung_du_lieu=1 if bat else 0)
    return jsonify(ok=True, chung_du_lieu=bat)


@app.post("/api/toi/dung_chung")
def api_toi_dung_chung():
    """Chủ máy thợ tự bật / tắt cho tài khoản khác dùng chung máy của mình. Tắt: người dùng chung tạm không tạo việc,
    việc của họ trong hàng chờ giữ nguyên (chưa chạy) tới khi bật lại; việc đang chạy dở vẫn chạy xong."""
    u = request.u
    if not u.get("cong_chrome"):
        return jsonify(loi="Tài khoản của bạn không có máy thợ riêng"), 400
    bat = bool((request.get_json(silent=True) or {}).get("bat"))
    csdl.sua_nguoi_dung(u["id"], cho_dung_chung=1 if bat else 0)
    return jsonify(ok=True, cho_dung_chung=bat)


@app.post("/api/doi_mat_khau")
def api_doi_mk():
    j = request.json or {}
    u = request.u
    if not check_password_hash(u["mat_khau_hash"], j.get("mat_khau_cu") or ""):
        return jsonify(loi="Mật khẩu hiện tại không đúng"), 400
    loi = kiem_mat_khau(j.get("mat_khau_moi"))
    if loi:
        return jsonify(loi=loi), 400
    csdl.sua_nguoi_dung(u["id"], mat_khau_hash=generate_password_hash(j["mat_khau_moi"]))
    vao_phien(csdl.lay_nguoi_dung(u["id"]))
    return jsonify(ok=True)


@app.get("/api/tai_khoan")
@chi_quan_tri
def api_tk_ds():
    return jsonify(nguoi_dung=[dict(u, video_hom_nay=csdl.so_video_hom_nay(u["id"])) for u in csdl.ds_nguoi_dung()],
                   nhat_ky=csdl.nhat_ky_dang_nhap(60))


@app.post("/api/tai_khoan")
@chi_quan_tri
def api_tk_them():
    j = request.json or {}
    loi = kiem_ten(j.get("ten_dang_nhap")) or kiem_mat_khau(j.get("mat_khau"))
    if loi:
        return jsonify(loi=loi), 400
    if csdl.lay_nguoi_dung(ten=j["ten_dang_nhap"]):
        return jsonify(loi="Tên đăng nhập đã có"), 400
    vt = j.get("vai_tro") if j.get("vai_tro") in ("quan_tri", "nhan_vien") else "nhan_vien"
    uid = csdl.them_nguoi_dung(j["ten_dang_nhap"], (j.get("ho_ten") or j["ten_dang_nhap"]).strip(), generate_password_hash(j["mat_khau"]), vt)
    return jsonify(id=uid)


@app.put("/api/tai_khoan/<int:uid>")
@chi_quan_tri
def api_tk_sua(uid):
    j = request.json or {}
    u = csdl.lay_nguoi_dung(uid)
    if not u:
        abort(404)
    kw = {}
    if "ho_ten" in j:
        kw["ho_ten"] = (j["ho_ten"] or u["ten_dang_nhap"]).strip()
    if j.get("vai_tro") in ("quan_tri", "nhan_vien"):
        kw["vai_tro"] = j["vai_tro"]
    if "kich_hoat" in j:
        kw["kich_hoat"] = 1 if j["kich_hoat"] else 0
    if "may" in j and j["may"] in ("", None, "rieng"):    # "" = không máy, "rieng" = máy riêng, <id> = dùng chung máy của tài khoản đó
        j["may_tho"] = j["may"] == "rieng"
    elif "may" in j:
        try:
            chu = csdl.lay_nguoi_dung(int(j["may"]))
        except (TypeError, ValueError):
            chu = None
        if not chu or chu["id"] == uid or not chu.get("cong_chrome") or not chu["kich_hoat"]:
            return jsonify(loi="Chọn máy thợ đang bật của tài khoản khác"), 400
        j["may_tho"] = False; kw["dung_may"] = chu["id"]
    if "may_tho" in j:                              # máy thợ riêng: Chrome cổng riêng + hồ sơ riêng (Google Flow + ChatGPT của người này)
        if j["may_tho"]:
            kw["cong_chrome"] = u.get("cong_chrome") or csdl.cong_trong(); kw["dung_may"] = None
        else:
            con_viec = any(v.get("nguoi_tao") == uid and v["trang_thai"] not in ("xong", "lỗi") for v in csdl.ds_viec(500))
            if con_viec or (u.get("cong_chrome") and (csdl.viec_dang_lam(uid) or csdl.so_viec_cho(uid))):   # máy riêng: cả việc người dùng chung
                return jsonify(loi="Máy thợ của tài khoản này đang có việc / hàng chờ — chờ xong hoặc huỷ trước khi đổi"), 400
            kw["cong_chrome"] = None
            kw.setdefault("dung_may", None)
    if "chung_du_lieu" in j:
        kw["chung_du_lieu"] = 1 if j["chung_du_lieu"] else 0
    if "cho_dung_chung" in j:                       # chủ máy tạm tắt / bật lại cho tài khoản khác dùng chung máy thợ
        kw["cho_dung_chung"] = 1 if j["cho_dung_chung"] else 0
    if "gioi_han_video" in j:                       # số video tối đa / ngày; trống = không giới hạn
        g = j["gioi_han_video"]
        if g in ("", None):
            kw["gioi_han_video"] = None
        else:
            try:
                g = int(g)
            except (TypeError, ValueError):
                return jsonify(loi="Giới hạn video / ngày phải là số"), 400
            if not 0 <= g <= 500:
                return jsonify(loi="Giới hạn video / ngày từ 0 đến 500 (để trống = không giới hạn)"), 400
            kw["gioi_han_video"] = g
    if j.get("mat_khau_moi"):
        loi = kiem_mat_khau(j["mat_khau_moi"])
        if loi:
            return jsonify(loi=loi), 400
        kw["mat_khau_hash"] = generate_password_hash(j["mat_khau_moi"])
    mat_qt = (kw.get("vai_tro", u["vai_tro"]) != "quan_tri" or not kw.get("kich_hoat", u["kich_hoat"]))
    if u["vai_tro"] == "quan_tri" and mat_qt and csdl.so_quan_tri_hoat_dong(tru=uid) == 0:
        return jsonify(loi="Phải còn ít nhất 1 quản trị viên đang hoạt động"), 400
    csdl.sua_nguoi_dung(uid, **kw)
    return jsonify(ok=True)


@app.delete("/api/tai_khoan/<int:uid>")
@chi_quan_tri
def api_tk_xoa(uid):
    if uid == request.u["id"]:
        return jsonify(loi="Không tự xoá tài khoản đang dùng"), 400
    u = csdl.lay_nguoi_dung(uid)
    if u and u["vai_tro"] == "quan_tri" and csdl.so_quan_tri_hoat_dong(tru=uid) == 0:
        return jsonify(loi="Phải còn ít nhất 1 quản trị viên đang hoạt động"), 400
    csdl.xoa_nguoi_dung(uid)
    return jsonify(ok=True)


# =================================================================== TRANG + TỆP TỪ KHO (Drive)
@app.get("/")
def trang_chu():
    return send_from_directory(HERE, "index.html")


def gui_tu_kho(rel):
    try:
        p = KHO.phuc_vu(rel)
    except Exception:
        p = None
    if not p:
        abort(404)
    return send_file(p, conditional=True, max_age=3600)


@app.get("/f/anh/<path:ten>")
def tep_anh(ten):
    return gui_tu_kho(csdl.rel_anh(os.path.basename(ten)))


@app.get("/f/vd/<path:rel>")
@app.get("/f/kq/<path:rel>")
def tep_video(rel):
    return gui_tu_kho("video/" + rel)


@app.get("/f/xh/<path:rel>")
def tep_xh(rel):
    return gui_tu_kho("xu_huong/" + rel)


# =================================================================== ẢNH + DANH MỤC
@app.get("/api/anh")
def api_anh():
    ok = csdl.dong_bo_anh()
    r = jsonify(thay_duoc(csdl.ds_anh(), chi=lambda a: a["ai"] or str(a.get("goc", "")).startswith("anh_tao")))   # ảnh phôi luôn chung
    r.headers["X-Kho-Anh"] = "ok" if ok else "khong_truy_cap"
    return r


@app.post("/api/anh")
def api_anh_tai():
    if not KHO.co_san():
        return jsonify(loi="Không truy cập được thư mục du_lieu/kho — kiểm tra ổ đĩa"), 503
    dm = csdl.tach_dm(request.form.get("danh_muc"))
    tm = csdl.ten_thu_muc(dm[0] if dm else None)
    co = set(KHO.quet_anh() or {})
    da = []
    with csdl.Phien() as c:
        co |= {r[0] for r in c.execute("SELECT ten_file FROM anh")}
        for f in request.files.getlist("tep"):
            ten = TEN_OK.sub("_", os.path.basename(f.filename or "anh.jpg")).strip()
            if not ten.lower().endswith(csdl.DUOI_ANH):
                continue
            goc, duoi = os.path.splitext(ten); i = 1
            while ten in co:                     # tên ảnh duy nhất trong toàn kho
                ten = f"{goc}_{i}{duoi}"; i += 1
            KHO.ghi(f"anh/{tm}/{ten}", f.read())
            csdl.them_anh(c, ten, nguoi=request.u["id"], thu_muc=tm)
            co.add(ten); da.append(ten)
    if da and dm:
        csdl.dat_dm_anh(da, dm)
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(da)


DUOI_VIDEO = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi")


@app.post("/api/mau_video/tai")
def api_mau_video_tai():
    """Tải video mẫu lên Google Drive (mau_video/) để máy thợ phân tích — dùng khi link không tải được (riêng tư / cần đăng nhập)."""
    if not KHO.co_san():
        return jsonify(loi="Không truy cập được thư mục du_lieu/kho — kiểm tra ổ đĩa"), 503
    f = request.files.get("tep")
    if not f:
        return jsonify(loi="Chưa chọn video"), 400
    goc, duoi = os.path.splitext(TEN_OK.sub("_", os.path.basename(f.filename or "video.mp4")).strip())
    if duoi.lower() not in DUOI_VIDEO:
        return jsonify(loi="Chỉ nhận file video (mp4, mov, webm...)"), 400
    ten = f"{csdl.thu_muc_tk(request.u['ten_dang_nhap'])}/{time.strftime('%m%d_%H%M%S')}_{goc[:60]}{duoi.lower()}"
    KHO.ghi(f"mau_video/{ten}", f.read())
    return jsonify(tep=ten)


@app.post("/api/anh/danh_muc")
def api_anh_dm():
    j = request.json
    csdl.dat_dm_anh([os.path.basename(x) for x in j.get("ten", [])], csdl.tach_dm(j.get("danh_muc")), j.get("che_do", "them"))
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(ok=True)


@app.delete("/api/anh/<ten>")
def api_anh_xoa(ten):
    ten = os.path.basename(ten); rel = csdl.rel_anh(ten)
    if KHO.ton_tai(rel):
        KHO.xoa(rel)                                  # bản local: xoá hẳn khỏi ổ
    csdl.xoa_anh(ten)
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(ok=True)


# ---------- thùng rác ảnh / video: file trong thung_rac/ trên Drive (cả file xoá trước khi có bảng rac)
DUOI_VIDEO = (".mp4", ".mov", ".webm")


def _ten_rac(ten):
    ten = os.path.basename(ten or "")
    if not ten or ten.startswith("."):
        abort(400)
    return ten


@app.get("/api/rac")
def api_rac():
    tt = csdl.ds_rac(); out = []
    hd = {x["ten"]: x for x in hang_d()}
    ids = csdl.chu_thay_duoc(request.u); chu = {v["id"]: v.get("nguoi_tao") for v in csdl.ds_viec(2000, da_xoa=True)} if ids is not None else {}
    for ten, luc, co in KHO.ds_file("thung_rac"):
        d = ten.lower()
        loai = "anh" if d.endswith(csdl.DUOI_ANH) else "video" if d.endswith(DUOI_VIDEO) else None
        if not loai:
            continue
        t = tt.get(ten, {})
        if hd.get(ten, {}).get("tt") in ("cho", "dang"):           # đang chờ máy thợ chuyển sang ổ D
            continue
        if ids is not None and t.get("viec_id") and chu.get(t["viec_id"], -1) not in ids:     # video của người khác
            continue
        out.append({"ten": ten, "loai": loai, "co": co, "xoa_luc": t.get("xoa_luc") or luc, "goc": t.get("goc", ""),
                    "danh_muc": t.get("danh_muc", []), "nguoi_xoa": t.get("nguoi_xoa"), "viec_id": t.get("viec_id"),
                    "loi_d": hd.get(ten, {}).get("loi")})
    out.sort(key=lambda x: x["xoa_luc"], reverse=True)
    return jsonify(out)


@app.get("/f/rac/<path:ten>")
def tep_rac(ten):
    return gui_tu_kho("thung_rac/" + _ten_rac(ten))


@app.post("/api/rac/khoi_phuc")
def api_rac_khoi_phuc():
    ten = _ten_rac(request.json.get("ten"))
    if not KHO.ton_tai("thung_rac/" + ten):
        return jsonify(loi="Không còn file này trong thung_rac trên Drive"), 404
    r = _khoi_phuc_rac(ten)
    if r is None:
        abort(400)
    return jsonify(r)


def _khoi_phuc_rac(ten):
    """thung_rac/<ten> -> chỗ cũ (ảnh: đúng danh mục; video: chỗ cũ + gắn lại vào việc). Trả dict kết quả, None nếu không phải ảnh/video."""
    nguon = "thung_rac/" + ten
    t = csdl.ds_rac().get(ten, {})
    if ten.lower().endswith(csdl.DUOI_ANH):
        dm = t.get("danh_muc") or []
        tm = csdl.ten_thu_muc(dm[0] if dm else None)
        co = set(KHO.quet_anh() or {})
        goc, duoi = os.path.splitext(ten); moi, i = ten, 1
        while moi in co:                              # đã có ảnh trùng tên trong kho -> đặt tên khác
            moi = f"{goc}_{i}{duoi}"; i += 1
        cu = str(t.get("goc") or "").split("/")             # ảnh AI (anh_tao/<tài khoản>/...) về lại thư mục kết quả của tài khoản đó
        goc_a = "/".join(cu[:2]) if len(cu) >= 3 and cu[0] == "anh_tao" and ".." not in cu else "anh"
        KHO.chuyen(nguon, f"{goc_a}/{tm}/{moi}")
        with csdl.Phien() as c:
            csdl.them_anh(c, moi, nguoi=request.u["id"], thu_muc=tm, goc=goc_a)
        if dm:
            csdl.dat_dm_anh([moi], dm)
        if hasattr(KHO, "lam_moi"):
            KHO.lam_moi()
        csdl.bo_rac(ten)
        return dict(ok=True, loai="anh", ten=moi)
    if ten.lower().endswith(DUOI_VIDEO):
        dich = t.get("goc") or ""
        if not dich.startswith("video/") or ".." in dich.split("/") or KHO.ton_tai(dich):
            dich = "video/Khôi phục/" + ten
        KHO.chuyen(nguon, dich)
        vid = t.get("viec_id"); v = csdl.lay_viec(vid) if vid else None
        if v and not v.get("video_ra"):
            csdl.sua_viec(vid, video_ra=dich[len("video/"):], them_log=f"video khôi phục từ thùng rác bởi {request.u['ho_ten']}")
        csdl.bo_rac(ten)
        return dict(ok=True, loai="video", rel=dich, viec=bool(v))
    return None


# ---- XOÁ VĨNH VIỄN = chuyển file sang ổ D của PC (máy thợ làm): D:\XuongVideo_LuuTru\<ngày>\da_xoa\<tên>
KHOA_D = threading.Lock()


def hang_d():
    try:
        return json.loads(csdl.cau_hinh("chuyen_d") or "[]")
    except Exception:
        return []


def luu_hang_d(ds):
    csdl.cau_hinh("chuyen_d", json.dumps(ds[-3000:], ensure_ascii=False))


def _ten_an_toan(t, dai=50):
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(t or "")).strip()
    return re.sub(r"\s+", " ", t)[:dai].strip() or "khong_ten"


def luu_txt_d(thu_muc, ten, noi_dung):
    """Dữ liệu chữ (prompt / kết quả) bị xoá vĩnh viễn -> hàng chờ ghi file .txt vào <ổ D>/<ngày>/da_xoa/<thu_muc>/ (máy thợ ghi;
    nội dung giữ trong hàng chờ trên máy chủ nên máy thợ tắt cũng không mất)."""
    with KHOA_D:
        ds = hang_d()
        ds.append({"ten": ten, "loai": "txt", "thu_muc": thu_muc, "noi_dung": noi_dung[:300000], "tt": "cho", "ts": time.time(),
                   "nguoi": request.u["ho_ten"] if getattr(request, "u", None) else ""})
        luu_hang_d(ds)


def txt_prompt(p):
    dong = [f"PROMPT {'ẢNH' if p.get('loai') == 'anh' else 'VIDEO'}: {p.get('ten', '')}", "=" * 60,
            f"Mã: {p.get('id')}", f"Người tạo: {p.get('nguoi') or ''}", f"Tạo lúc: {p.get('tao_luc') or ''}", f"Sửa lúc: {p.get('sua_luc') or ''}",
            f"Xoá lúc: {p.get('xoa_luc') or ''}", f"Danh mục: {', '.join(p.get('danh_muc') or [])}"]
    if p.get("model"):
        dong.append(f"Model: {p['model']}")
    if p.get("giong"):
        dong.append(f"Giọng: {json.dumps(p['giong'], ensure_ascii=False)}")
    if p.get("anh"):
        dong.append(f"Ảnh đi kèm: {', '.join(p['anh'])}")
    if p.get("lien_ket"):
        dong.append(f"Prompt liên kết (mã): {p['lien_ket']}")
    dong += ["", "NỘI DUNG", "-" * 60, p.get("noi_dung") or ""]
    if p.get("loi"):
        dong += ["", "LỜI THOẠI", "-" * 60, p["loi"]]
    return "\n".join(dong) + "\n"


def txt_viec(v):
    nhan = {"anh": "tạo ảnh", "video": "tạo video", "anh_video": "tạo ảnh → video", "xu_huong": "phân tích xu hướng", "mau_video": "phân tích video mẫu"}
    dong = [f"KẾT QUẢ: {nhan.get(v.get('loai'), v.get('loai'))} · {v.get('id')}", "=" * 60,
            f"Người tạo: {v.get('nguoi') or ''}", f"Tạo lúc: {v.get('tao_luc') or ''}", f"Trạng thái: {v.get('trang_thai') or ''}",
            f"Xoá lúc: {v.get('xoa_luc') or ''}"]
    for k, t in (("model", "Model"), ("giay", "Độ dài (giây)"), ("ten_y", "Ý tưởng"), ("chu_de", "Chủ đề"), ("video_ra", "Video (Drive)"),
                 ("anh_ra", "Ảnh tạo ra"), ("loi_chay", "Lỗi"), ("luu_tru", "Đã chuyển sang")):
        if v.get(k):
            dong.append(f"{t}: {v[k] if not isinstance(v[k], (list, dict)) else json.dumps(v[k], ensure_ascii=False)}")
    for k, t in (("prompt_anh_text", "PROMPT ẢNH"), ("prompt_video_text", "PROMPT VIDEO"), ("loi", "LỜI THOẠI"), ("bai_dang", "NỘI DUNG ĐĂNG")):
        if v.get(k):
            dong += ["", t, "-" * 60, str(v[k])]
    if v.get("log"):
        dong += ["", "NHẬT KÝ", "-" * 60, *[str(x) for x in v["log"]]]
    dong += ["", "TOÀN BỘ DỮ LIỆU (JSON)", "-" * 60, json.dumps({k: x for k, x in v.items() if k != "log"}, ensure_ascii=False, indent=2, default=str)]
    return "\n".join(dong) + "\n"


def tho_song():
    return any(time.time() - n.get("luc", 0) < 150 for n in NHIP_THO.values())


@app.delete("/api/rac/<path:ten>")
def api_rac_xoa_han(ten):
    if request.u["vai_tro"] != "quan_tri":
        return jsonify(loi="Chỉ quản trị viên được xoá vĩnh viễn"), 403
    ten = _ten_rac(ten)
    if not KHO.ton_tai("thung_rac/" + ten):
        csdl.bo_rac(ten)
        return jsonify(ok=True)
    if not tho_song():
        return jsonify(loi="Máy thợ đang tắt — xoá vĩnh viễn = chuyển file sang ổ D của máy tính, do máy thợ làm. Chạy CHAY_THO.bat rồi bấm lại"), 409
    with KHOA_D:
        ds = [x for x in hang_d() if not (x["ten"] == ten and x["tt"] == "loi")]      # lần trước lỗi -> xếp lại
        if not any(x["ten"] == ten for x in ds):
            ds.append({"ten": ten, "tt": "cho", "ts": time.time(), "nguoi": request.u["ho_ten"]})
        luu_hang_d(ds)
    return jsonify(ok=True, cho_d=True)


@app.post("/api/tho/chuyen_d")
def tho_chuyen_d():
    """Máy thợ lấy các file cần chuyển sang ổ D (cho -> dang). Việc 'dang' quá 30 phút (máy thợ mất giữa chừng) giao lại."""
    with KHOA_D:
        ds = hang_d(); lay, txt = [], []
        for x in ds:
            if x["tt"] == "cho" or (x["tt"] == "dang" and time.time() - x.get("ts_dang", 0) > 1800):
                x.update(tt="dang", ts_dang=time.time())
                if x.get("loai") == "txt":
                    txt.append({k: x[k] for k in ("ten", "thu_muc", "noi_dung")})
                else:
                    lay.append(x["ten"])
        if lay or txt:
            luu_hang_d(ds)
    return jsonify(ten=lay, txt=txt)


@app.post("/api/tho/chuyen_d_xong")
def tho_chuyen_d_xong():
    """Máy thợ báo: xong = đã chuyển sang ổ D (bỏ khỏi thùng rác); loi = {tên: lý do} (trả lại thùng rác, báo trên web)."""
    j = request.get_json(silent=True) or {}
    xong, loi = set(j.get("xong") or []), dict(j.get("loi") or {})
    for ten in xong:
        csdl.bo_rac(ten)
    if hasattr(KHO, "quen"):
        KHO.quen("thung_rac")
    with KHOA_D:
        ds = [x for x in hang_d() if x["ten"] not in xong]
        for x in ds:
            if x["ten"] in loi:
                x.update(tt="cho" if x.get("loai") == "txt" else "loi", loi=str(loi[x["ten"]])[:200])   # .txt lỗi: thử lại lần sau
        luu_hang_d(ds)
    if j.get("thu_muc"):
        csdl.cau_hinh("chuyen_d_cuoi", json.dumps({"luc": time.strftime("%d/%m %H:%M"), "so": len(xong), "thu_muc": j["thu_muc"]}, ensure_ascii=False))
    return jsonify(ok=True)


@app.get("/api/danh_muc")
def api_dm():
    return jsonify(csdl.ds_danh_muc())


def _loai_dm(v):
    if v not in ("anh", "prompt"):
        abort(400)
    return v


@app.get("/api/danh_muc/thong_ke")
def api_dm_thong_ke():
    return jsonify(csdl.thong_ke_danh_muc(_loai_dm(request.args.get("loai", "anh"))))


@app.post("/api/danh_muc/xoa")
def api_dm_xoa():
    """Gỡ nhiều danh mục khỏi ảnh (loai=anh) hoặc khỏi prompt (loai=prompt) — ảnh / prompt giữ nguyên."""
    j = request.json or {}
    ds, loai = j.get("ten") or [], _loai_dm(j.get("loai", "anh"))
    if not isinstance(ds, list) or len(ds) > 200:
        abort(400)
    n = sum(csdl.xoa_danh_muc(str(t), loai) for t in ds)
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(da=len(ds), so=n)


@app.post("/api/danh_muc/doi_ten")
def api_dm_doi_ten():
    j = request.json or {}
    try:
        n = csdl.doi_ten_danh_muc(str(j.get("cu", "")), str(j.get("moi", "")), _loai_dm(j.get("loai", "anh")))
    except ValueError as e:
        return jsonify(loi=str(e)), 400
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(so=n)


# =================================================================== PROMPT
@app.get("/api/mau")
def api_mau():
    return jsonify(thay_duoc(csdl.ds_prompt()))


@app.post("/api/mau")
def api_mau_luu():
    m = request.json
    if m.get("loai") not in ("anh", "video") or not (m.get("ten") or "").strip() or not (m.get("noi_dung") or "").strip():
        return jsonify(loi="Thiếu tên / loại / nội dung"), 400
    return jsonify({"id": csdl.luu_prompt(m, nguoi=request.u["id"])})


@app.delete("/api/mau/<int:pid>")
def api_mau_xoa(pid):
    csdl.xoa_prompt(pid); csdl.xoa_han_prompt(pid)          # bản local: xoá hẳn khỏi CSDL
    return jsonify(ok=True)


@app.get("/api/mau/thung_rac")
def api_mau_rac():
    return jsonify(thay_duoc(csdl.ds_prompt(da_xoa=True)))


@app.post("/api/mau/<int:pid>/khoi_phuc")
def api_mau_khoi_phuc(pid):
    csdl.khoi_phuc_prompt(pid)
    return jsonify(ok=True)


@app.delete("/api/mau/<int:pid>/vinh_vien")
def api_mau_xoa_han(pid):
    if request.u["vai_tro"] != "quan_tri":
        return jsonify(loi="Chỉ quản trị viên được xoá vĩnh viễn"), 403
    p = csdl.lay_prompt(pid)
    if p and p.get("xoa_luc"):                     # lưu nội dung thành .txt trên ổ D trước khi xoá khỏi CSDL
        luu_txt_d("prompt", f"prompt_{pid}_{_ten_an_toan(p.get('ten'))}.txt", txt_prompt(p))
    csdl.xoa_han_prompt(pid)
    return jsonify(ok=True, cho_d=bool(p))


@app.post("/api/kiem_tra_loi")
def api_kt():
    j = request.json or {}
    if "prompt" in j:                       # giọng + lời thoại viết sẵn trong nội dung prompt -> tự tách lời thoại
        loi = tach_loi(j["prompt"]); r = kiem_tra_loi(loi, doan_toc_do(j["prompt"]))
    else:
        loi = j.get("loi", ""); r = kiem_tra_loi(loi, j.get("toc_do", "vừa"))
    try:                                    # kinh nghiệm: từ từng bị model đọc sai
        kn = csdl.canh_bao_doc_sai(loi)
        tu_kn = {c.split("”")[0].lstrip("“").lower() for c in kn}
        cu = [c for c in r.get("canh_bao", []) if not any(f"'{t}'" in c.lower() for t in tu_kn)]   # trùng từ -> giữ lời khuyên từ kinh nghiệm
        r["canh_bao"] = cu + kn
    except Exception:
        pass
    return jsonify(dict(r, loi=loi))


@app.get("/api/kinh_nghiem")
def api_kinh_nghiem():
    return jsonify(dict(csdl.kinh_nghiem(), khoi=csdl.khoi_kinh_nghiem()))


@app.post("/api/ghep_prompt")
def api_ghep():
    j = request.json
    return jsonify(prompt=ghep_prompt(j.get("than", ""), j.get("loi", ""), j.get("giong")))


# =================================================================== VIỆC
KHOA_MA = threading.Lock()


@app.get("/api/viec")
def api_viec():
    bd = csdl.ban_do_may(ca_khi_tat=True); ids = csdl.chu_thay_duoc(request.u); out = []
    for v in csdl.ds_viec():
        v = dict(v, may=bd.get(v.get("nguoi_tao")))
        if ids is None or v.get("nguoi_tao") in ids:
            out.append(v)
        elif v["trang_thai"] not in ("xong", "lỗi"):     # việc người khác đang chạy / chờ trên máy thợ: chỉ hiện tóm tắt (Tiến độ)
            out.append({**{k: v.get(k) for k in ("id", "loai", "trang_thai", "tao_ts", "tao_luc", "model", "giay", "xuat", "nguoi", "nguoi_tao", "may")}, "an": True})
    return jsonify(out)


# ---------- cấu hình video (Flow): mặc định lưu trong CSDL, đổi trên trang Tạo video (quản trị)
MODEL_VIDEO = {   # model -> độ dài cho phép (None = cố định 8 giây), có chọn độ phân giải tạo không
    "Omni 1.2 Flash": (list(range(3, 16)), True), "Omni 1.1 Flash": ([4, 6, 8, 10], True),
    "Veo 3.1 - Lite": (None, False), "Veo 3.1 - Fast": (None, False), "Veo 3.1 - Quality": (None, False)}
CH_VIDEO_GOC = {"model": "Omni 1.2 Flash", "ti_le": "9:16", "res": "720p", "xuat": "1080p", "giay": "10"}


def ch_video():
    try:
        return {**CH_VIDEO_GOC, **json.loads(csdl.cau_hinh("video_mac_dinh") or "{}")}
    except Exception:
        return dict(CH_VIDEO_GOC)


def chuan_hoa_video(v, mac_dinh):
    """Điền mặc định + ép giá trị hợp lệ theo model. Trả về lỗi (chuỗi) hoặc None."""
    for k in ("model", "ti_le", "res", "xuat"):
        v[k] = v.get(k) or mac_dinh[k]
    if v["model"] not in MODEL_VIDEO:
        return f"Model không hỗ trợ: {v['model']}"
    if v["ti_le"] not in ("9:16", "16:9") or v["res"] not in ("720p", "360p") or v["xuat"] not in ("720p", "1080p"):
        return "Cấu hình video không hợp lệ"
    ds_giay, co_res = MODEL_VIDEO[v["model"]]
    if not co_res:
        v["res"] = "720p"
    if ds_giay is None:
        v["giay"] = 8                                   # Veo 3.1: cố định 8 giây
    elif v.get("giay"):
        g = int(v["giay"])
        v["giay"] = min(ds_giay, key=lambda x: abs(x - g))
    return None


@app.get("/api/cau_hinh_video")
def api_ch_video():
    return jsonify(mac_dinh=ch_video(), model={k: {"giay": g, "res": r} for k, (g, r) in MODEL_VIDEO.items()})


@app.post("/api/cau_hinh_video")
def api_ch_video_luu():
    if request.u["vai_tro"] != "quan_tri":
        return jsonify(loi="Chỉ quản trị viên được đổi cấu hình mặc định"), 403
    j = {k: (request.json or {}).get(k) for k in CH_VIDEO_GOC}
    loi = chuan_hoa_video(j, CH_VIDEO_GOC)
    if loi:
        return jsonify(loi=loi), 400
    j["giay"] = str(j["giay"] or "") if j["model"].startswith("Omni") else ""
    csdl.cau_hinh("video_mac_dinh", json.dumps(j, ensure_ascii=False))
    return jsonify(mac_dinh=ch_video())


CAN_2_PHOI = re.compile(r"(phôi|ảnh)\s*(số\s*)?(2|hai)(?!\w)|(hai|2)\s*(ảnh\s*)?phôi|ảnh\s*thứ\s*(2|hai)", re.I)
# prompt ảnh dựa vào ảnh gửi kèm (phôi trang phục) -> bắt buộc chọn ảnh, không thì ChatGPT trả lời hỏi xin ảnh -> việc treo
CAN_PHOI = re.compile(r"phôi|ảnh\s*(số\s*)?(1|một)(?!\w)|ảnh\s*(đính\s*kèm|tham\s*chiếu|gốc|mẫu|sản\s*phẩm|đầu\s*vào)|"
                      r"reference\s*image|attached\s*image|uploaded\s*image", re.I)


@app.post("/api/viec")
def api_viec_tao():
    v = request.json or {}
    kq, loi, ma = tao_viec_moi(v, request.u["id"], xep_hang=bool(v.pop("xep_hang", False)))
    return jsonify(kq) if kq else (jsonify(loi), ma)


def tao_viec_moi(v, uid, xep_hang=False):
    """Kiểm tra + tạo 1 việc. Trả (việc, None, 200) hoặc (None, {loi...}, mã lỗi). Dùng cho nút trên web và hàng chờ kế hoạch."""
    if v.get("loai") not in ("anh", "video", "anh_video", "xu_huong", "mau_video"):
        return None, {"loi": "Loại việc không hợp lệ"}, 400
    if "danh_muc" in v:
        v["danh_muc"] = csdl.tach_dm(v.get("danh_muc"))        # luôn là danh sách (trang Xu hướng gửi dạng chữ)
    if v["loai"] == "xu_huong":
        v["anh"] = [os.path.basename(str(x)) for x in (v.get("anh") or [])][:4]
        if not (v.get("chu_de") or "").strip():
            if not v["anh"]:
                return None, dict(loi="Nhập chủ đề hoặc chọn ảnh sản phẩm"), 400
            v["chu_de"] = "Mẫu " + os.path.splitext(v["anh"][0])[0][:60]      # ChatGPT đặt tên sản phẩm sau khi xem ảnh
    if v["loai"] == "mau_video":                 # phân tích video mẫu: link công khai hoặc video đã tải lên
        v["link"] = str(v.get("link") or "").strip()[:1000]
        tep = [x for x in str(v.get("tep") or "").replace("\\", "/").split("/") if x]     # <tài khoản>/<tên> (mau_video/ trên Drive)
        v["tep"] = "/".join(tep[-2:]) if tep and ".." not in tep else ""
        if not v["tep"] and not re.match(r"https?://\S+$", v["link"]):
            return None, dict(loi="Dán link video (http...) hoặc tải video lên"), 400
    if v["loai"] in ("video", "anh_video") and not (v.get("mau_video") or v.get("prompt_video_text")):
        return None, dict(loi="Chọn prompt video"), 400
    if v["loai"] in ("anh", "anh_video") and not (v.get("mau_anh") or v.get("prompt_anh_text")):
        return None, dict(loi="Chọn prompt ảnh"), 400
    if v["loai"] == "video" and not v.get("anh"):
        return None, dict(loi="Chọn ít nhất 1 ảnh tham chiếu cho video"), 400
    if v["loai"] in ("anh", "anh_video"):
        nd = v.get("prompt_anh_text") or (csdl.lay_prompt(v.get("mau_anh")) or {}).get("noi_dung", "")
        if CAN_PHOI.search(nd or "") and not v.get("anh"):
            return None, dict(loi="Prompt ảnh này cần ảnh phôi (trang phục của shop) — chọn ít nhất 1 ảnh phôi rồi tạo lại"), 400
        if CAN_2_PHOI.search(nd or "") and len(v.get("anh") or []) < 2:
            return None, dict(loi="Prompt ảnh này cần 2 ảnh phôi — chọn đủ 2 ảnh (ảnh 1, ảnh 2) rồi tạo lại"), 400
    if dang_don():
        return None, dict(loi="Đang dọn cuối ngày (chuyển kết quả sang ổ D) — chờ vài phút rồi tạo việc"), 409
    nd_u = csdl.lay_nguoi_dung(uid) if uid else None
    may = csdl.may_cua(uid) if uid else None        # máy thợ tài khoản dùng: máy riêng hoặc máy dùng chung
    if nd_u and may is None and not TU_CHAY_VIEC and nd_u.get("dung_may") and not nd_u.get("cong_chrome"):
        chu = csdl.lay_nguoi_dung(nd_u["dung_may"]) or {}
        if chu.get("cong_chrome") and not chu.get("cho_dung_chung", 1):
            return None, dict(loi=f"{chu.get('ho_ten') or 'Chủ máy'} đang tạm tắt dùng chung máy thợ — chờ bật lại "
                               "(việc của bạn trong hàng chờ vẫn giữ nguyên)"), 409
    if nd_u and may is None and not TU_CHAY_VIEC:
        return None, dict(loi="Tài khoản của bạn chưa có máy thợ (Chrome + Google Flow + ChatGPT) — nhờ quản trị viên bật máy riêng hoặc cho dùng chung máy ở trang Tài khoản"), 400
    if nd_u and v["loai"] in csdl.LOAI_VIDEO and nd_u.get("gioi_han_video") is not None:
        da = csdl.so_video_hom_nay(uid)
        if da >= nd_u["gioi_han_video"]:
            return None, dict(loi=f"Bạn đã dùng hết giới hạn {nd_u['gioi_han_video']} video hôm nay (đã tạo / đang chờ {da}) — "
                               f"mai tạo tiếp hoặc nhờ quản trị viên nâng giới hạn ở trang Tài khoản"), 429
    with KHOA_MA:                                   # khoá: mỗi máy thợ 1 việc một lúc; các máy thợ chạy song song
        dang = csdl.viec_dang_lam(may if not TU_CHAY_VIEC else None)
        tt = "chờ"
        if xep_hang:                                # hàng chờ: máy thợ chạy lần lượt, mỗi lúc 1 việc (không chạy song song)
            if v["loai"] == "xu_huong":
                return None, dict(loi="Phân tích xu hướng không xếp hàng — chạy riêng ở trang Xu hướng"), 400
            if csdl.so_xep_hang(may) >= 20:
                return None, dict(loi="Hàng chờ của máy thợ đã có 20 việc — chờ bớt rồi thêm tiếp"), 400
            if dang or csdl.so_xep_hang(may):
                tt, dang = "xếp hàng", None
        if dang:                                    # mỗi lúc chỉ 1 việc: tránh máy thợ mở nhiều tab / dồn hàng chờ
            ten = {"anh": "tạo ảnh", "video": "tạo video", "anh_video": "tạo ảnh → video", "xu_huong": "phân tích xu hướng"}.get(dang["loai"], dang["loai"])
            return None, dict(loi=f"Máy thợ của bạn đang có việc {ten} ({dang['tao_luc']}, {dang['trang_thai']}) — bấm “Thêm vào hàng chờ”, "
                               f"hoặc huỷ việc đó ở trang Kết quả", dang=dang["id"]), 409
        goc = time.strftime("%m%d_%H%M%S"); vid, i = goc, 1
        while csdl.lay_viec(vid):
            vid = f"{goc}_{i}"; i += 1
        v.update(id=vid, tao_luc=time.strftime("%d/%m %H:%M"), tao_ts=time.time(), trang_thai=tt)
        if v["loai"] in ("video", "anh_video"):
            md = ch_video()
            if not v.get("model"):
                v["model"] = (csdl.lay_prompt(v.get("mau_video")) or {}).get("model") or md["model"]
            if not v.get("giay") and md.get("giay") and v["model"].startswith("Omni"):
                v["giay"] = md["giay"]
            loi_ch = chuan_hoa_video(v, md)
            if loi_ch:
                return None, dict(loi=loi_ch), 400
            nd = v.get("prompt_video_text") or (csdl.lay_prompt(v.get("mau_video")) or {}).get("noi_dung", "")
            if not (v.get("loi") or "").strip():          # lời thoại lấy từ nội dung prompt (dùng để chấm lời + gợi ý độ dài)
                v["loi"] = tach_loi(nd)
            v["giay"] = max(3, min(15, int(v.get("giay") or kiem_tra_loi(v.get("loi", ""), doan_toc_do(nd))["giay_goi_y"])))
            chuan_hoa_video(v, md)                        # độ dài tự tính -> làm tròn theo model (Omni 1.1: 4/6/8/10, Veo: 8)
        csdl.tao_viec(v, nguoi=uid)
    return csdl.lay_viec(vid), None, 200


def _xoa_video_viec(v, ly_do="video đã xoá"):
    """Chuyển video của việc vào thung_rac/ trên Drive (khôi phục được), bỏ liên kết khỏi việc."""
    vid = v["id"]
    rel = "video/" + v["video_ra"].replace("\\", "/").lstrip("/")
    if ".." in rel.split("/"):
        abort(400)
    if KHO.ton_tai(rel):
        KHO.xoa(rel)                                  # bản local: xoá hẳn khỏi ổ
    csdl.sua_viec(vid, video_ra="", qa=None, qa_cu=v.get("qa"),
                  them_log=f"{ly_do} bởi {request.u['ho_ten']} (đã xoá hẳn khỏi ổ)")


@app.delete("/api/viec/<vid>/video")
def api_viec_xoa_video(vid):
    v = csdl.lay_viec(vid)
    if not v or not v.get("video_ra"):
        abort(404)
    _xoa_video_viec(v)
    return jsonify(ok=True)


def _ds_id():
    ids = (request.json or {}).get("ids") or []
    if not isinstance(ids, list) or len(ids) > 500:
        abort(400)
    return [str(x) for x in ids]


@app.post("/api/viec/xoa")
def api_viec_xoa():
    """Xoá nhiều kết quả: vào Thùng rác (khôi phục được); video của việc -> thung_rac trên Drive. Việc đang chạy: bỏ qua."""
    da, bo = 0, []
    for vid in _ds_id():
        v = csdl.lay_viec(vid)
        if not v or v.get("xoa_luc"):
            continue
        if v["trang_thai"] not in ("xong", "lỗi"):
            bo.append(vid); continue
        if v.get("video_ra"):
            _xoa_video_viec(v, "kết quả đã xoá")
        csdl.xoa_han_viec(vid); da += 1               # bản local: xoá hẳn khỏi CSDL
    return jsonify(da=da, bo_qua=bo)


@app.get("/api/viec/thung_rac")
def api_viec_rac():
    return jsonify(thay_duoc(csdl.ds_viec(500, da_xoa=True)))


@app.post("/api/viec/khoi_phuc")
def api_viec_khoi_phuc():
    rac = csdl.ds_rac(); da = 0
    for vid in _ds_id():
        v = csdl.lay_viec(vid)
        if not v or not v.get("xoa_luc"):
            continue
        csdl.dat_xoa_viec(vid, False); da += 1
        for ten, t in rac.items():                    # video của việc còn trong thung_rac -> về chỗ cũ, gắn lại
            if t.get("viec_id") == vid and t.get("loai") == "video" and KHO.ton_tai("thung_rac/" + ten):
                _khoi_phuc_rac(ten)
                if v.get("qa_cu"):
                    csdl.sua_viec(vid, qa=v["qa_cu"])
    return jsonify(da=da)


@app.post("/api/viec/xoa_han")
def api_viec_xoa_han():
    if request.u["vai_tro"] != "quan_tri":
        return jsonify(loi="Chỉ quản trị viên được xoá vĩnh viễn"), 403
    da = 0
    for vid in _ds_id():
        v = csdl.lay_viec(vid)
        if v and v.get("xoa_luc"):                 # lưu thành .txt trên ổ D; video (nếu có) vẫn nằm trong thung_rac — mục Ảnh và video đã xoá
            luu_txt_d("ket_qua", f"ket_qua_{vid}_{_ten_an_toan(v.get('ten_y') or v.get('chu_de') or v.get('loai'), 40)}.txt", txt_viec(v))
            csdl.xoa_han_viec(vid); da += 1
    return jsonify(da=da)


@app.post("/api/viec/hang_thu_tu")
def api_hang_thu_tu():
    """Sắp lại thứ tự hàng chờ máy thợ (trang Kế hoạch)."""
    csdl.sap_hang([str(x) for x in ((request.json or {}).get("ids") or [])][:50])
    return jsonify(ok=True)


@app.get("/api/don_cuoi_ngay")
def api_don_tt():
    dang_don()
    return jsonify(don_tt())


MUC_DON = {"anh_tao": "Ảnh AI", "video": "Video", "xu_huong": "Phân tích xu hướng", "mau_video": "Video mẫu"}


@app.get("/api/don_cuoi_ngay/lua_chon")
@chi_quan_tri
def api_don_lc():
    """Các mục + thư mục tài khoản có thể chọn khi dọn."""
    tk = [{"thu_muc": csdl.thu_muc_tk(u["ten_dang_nhap"]), "ten": u.get("ho_ten") or u["ten_dang_nhap"]} for u in csdl.ds_nguoi_dung()]
    return jsonify(muc=[{"ma": k, "ten": v} for k, v in MUC_DON.items()], tk=tk)


@app.post("/api/don_cuoi_ngay")
@chi_quan_tri
def api_don():
    """Quản trị bấm Dọn cuối ngày: máy thợ (PC) chuyển anh_tao/, video/, xu_huong/, mau_video/ trên Drive sang ổ D theo ngày.
    Ảnh phôi (anh/) giữ nguyên. Chỉ chạy khi không còn việc nào đang làm / đang chờ (tránh mất file của việc dở dang)."""
    if dang_don():
        return jsonify(loi="Đang dọn rồi — chờ máy thợ báo xong"), 409
    con = [v for v in csdl.ds_viec(500) if v["trang_thai"] not in ("xong", "lỗi")]
    if con:
        return jsonify(loi=f"Còn {len(con)} việc đang làm / đang chờ / trong hàng chờ — chờ xong (hoặc huỷ) rồi dọn"), 409
    if not any(time.time() - n.get("luc", 0) < 150 for n in NHIP_THO.values()):
        return jsonify(loi="Máy thợ đang tắt — việc chuyển file sang ổ D do máy thợ trên PC làm. Chạy CHAY_THO.bat rồi bấm lại"), 409
    j = request.get_json(silent=True) or {}
    muc = [m for m in (j.get("muc") or list(MUC_DON)) if m in MUC_DON]
    if not muc:
        return jsonify(loi="Chọn ít nhất 1 mục cần dọn"), 400
    hop_le = {csdl.thu_muc_tk(u["ten_dang_nhap"]) for u in csdl.ds_nguoi_dung()}
    tk = j.get("tk")                                # None / [] = mọi tài khoản + dữ liệu cũ (không theo tài khoản)
    if tk:
        tk = [x for x in tk if x in hop_le]
        if not tk:
            return jsonify(loi="Tài khoản đã chọn không hợp lệ"), 400
    d = {"trang_thai": "yeu_cau", "ts": time.time(), "luc": time.strftime("%d/%m %H:%M"), "nguoi": request.u["ho_ten"],
         "muc": muc, "tk": tk or None, "mo_ta": ", ".join(MUC_DON[m] for m in muc) + (" · tài khoản: " + ", ".join(tk) if tk else " · mọi tài khoản")}
    csdl.cau_hinh("don_cuoi_ngay", json.dumps(d, ensure_ascii=False))
    return jsonify(d)


@app.post("/api/viec/<vid>/huy")
def api_viec_huy(vid):
    """Huỷ việc chưa xong (kẹt vì máy thợ tắt / lỗi giữa chừng) để mở khoá tạo việc mới.
    Việc 'chờ' ai cũng huỷ được; việc máy thợ đang chạy: chỉ người tạo hoặc quản trị viên."""
    v = csdl.lay_viec(vid)
    if not v:
        abort(404)
    if v["trang_thai"] in ("xong", "lỗi"):
        return jsonify(loi="Việc này đã kết thúc"), 400
    if v["trang_thai"] not in ("chờ", "xếp hàng") and request.u["vai_tro"] != "quan_tri" and v.get("nguoi_tao") != request.u["id"]:
        return jsonify(loi="Chỉ người tạo việc hoặc quản trị viên được huỷ việc đang chạy"), 403
    csdl.sua_viec(vid, trang_thai="lỗi", loi_chay=f"đã huỷ bởi {request.u['ho_ten']}", them_log=f"huỷ bởi {request.u['ho_ten']}")
    return jsonify(ok=True)


# =================================================================== MÁY THỢ (gọi từ tho.py, xác thực bằng TOKEN_THO)
# Mỗi tài khoản có cổng Chrome = 1 máy thợ (luồng riêng trong tho.py, Chrome + Google Flow + ChatGPT riêng); tho.py gửi
# X-Tho-May = id tài khoản. Không có (tho.py cũ) -> máy thợ của tài khoản giữ cổng 9333.
def may_cua_yeu_cau():
    m = request.headers.get("X-Tho-May", "")
    if m.isdigit():
        return int(m)
    return next((x["uid"] for x in csdl.ds_may_tho() if x["cong"] == csdl.CONG_DAU), None)


def nhip_cua(uid):
    return NHIP_THO.setdefault(uid, {})


@app.post("/api/tho/khoi_dong")
def tho_khoi_dong():
    """tho.py khởi động: lấy danh sách máy thợ (tài khoản + cổng Chrome + thư mục). Có X-Tho-May: 1 máy thợ khởi động lại."""
    m = request.headers.get("X-Tho-May", "")
    if m.isdigit():
        danh_dau_viec_do_dang("máy thợ khởi động lại giữa chừng — tạo lại việc này", int(m))
        nhip_cua(int(m))["luc"] = time.time()
    return jsonify(ok=True, may=csdl.ds_may_tho())


@app.post("/api/tho/nhip")
def tho_nhip():
    n = nhip_cua(may_cua_yeu_cau()); n.update(request.json or {}); n["luc"] = time.time()
    return jsonify(ok=True)


@app.post("/api/tho/nhan")
def tho_nhan():
    uid = may_cua_yeu_cau()
    nhip_cua(uid)["luc"] = time.time()
    if uid is None or dang_don():                  # đang dọn cuối ngày: không giao việc
        return jsonify(viec=None)
    v = csdl.nhan_viec_cho(uid)                     # chỉ việc của tài khoản này (việc chỉ được tạo ở trang Tạo video)
    if not v and not csdl.viec_dang_lam(uid) and csdl.day_hang(uid):     # rảnh -> lấy việc kế tiếp trong hàng chờ của tài khoản
        v = csdl.nhan_viec_cho(uid)
    return jsonify(viec=lam_giau(v))


@app.post("/api/tho/don")
def tho_don():
    """Máy thợ hỏi: có lệnh dọn cuối ngày? Có -> nhận (yeu_cau -> dang) và trả lệnh."""
    d = don_tt()
    if d.get("trang_thai") != "yeu_cau":
        return jsonify(don=None)
    d.update(trang_thai="dang", bat_dau=time.strftime("%H:%M:%S")); csdl.cau_hinh("don_cuoi_ngay", json.dumps(d, ensure_ascii=False))
    return jsonify(don=d)


@app.post("/api/tho/don_xong")
def tho_don_xong():
    """Máy thợ báo kết quả dọn: số file, dung lượng, thư mục ổ D; video đã chuyển -> ghi chỗ lưu vào kết quả."""
    j = request.get_json(silent=True) or {}
    d = don_tt()
    d.update(trang_thai="xong" if j.get("ok") else "loi", xong_luc=time.strftime("%d/%m %H:%M"),
             **{k: j.get(k) for k in ("thu_muc", "so_file", "mb", "loi", "chi_tiet")})
    csdl.cau_hinh("don_cuoi_ngay", json.dumps(d, ensure_ascii=False))
    da = set(j.get("video") or [])
    if da:
        for v in csdl.ds_viec(2000):
            if v.get("video_ra") and v["video_ra"].replace("\\", "/") in da:
                csdl.sua_viec(v["id"], luu_tru=j.get("thu_muc"))
    if hasattr(KHO, "quen"):                       # Drive: bỏ id đã nhớ của các thư mục kết quả vừa chuyển đi
        for g in ("anh_tao", "video", "xu_huong", "mau_video"):
            KHO.quen(g)
    XH_NHO.clear()
    try:
        csdl.dong_bo_anh()                         # ảnh AI đã chuyển sang ổ D rời thư viện
    except Exception:
        pass
    return jsonify(ok=True)


@app.post("/api/tho/sua/<vid>")
def tho_sua(vid):
    csdl.sua_viec(vid, **(request.json or {}))
    return jsonify(ok=True)


@app.post("/api/tho/kinh_nghiem")
def tho_kinh_nghiem():
    return jsonify(khoi=csdl.khoi_kinh_nghiem())


@app.post("/api/tho/gan_day")
def tho_gan_day():
    """giam_sat.py: việc mới nhất (trạng thái, lỗi, nhật ký, cổng Chrome của máy thợ làm việc đó) + nhịp từng máy thợ."""
    may = csdl.ds_may_tho(); cong = {m["uid"]: m["cong"] for m in may}; bd = csdl.ban_do_may(ca_khi_tat=True)
    ds = [dict({k: v.get(k) for k in ("id", "loai", "trang_thai", "loi_chay", "tao_ts", "video_ra", "giay", "nguoi_tao")},
               cong=cong.get(bd.get(v.get("nguoi_tao"))), log=(v.get("log") or [])[-60:])
          for v in csdl.ds_viec(5 + 3 * len(may))]
    nhip = {str(m["uid"]): time.time() - NHIP_THO.get(m["uid"], {}).get("luc", 0) for m in may}
    return jsonify(viec=ds, nhip=min(nhip.values(), default=time.time()), nhip_may=nhip, may=may)


@app.post("/api/tho/viec/<vid>")
def tho_viec(vid):
    v = csdl.lay_viec(vid)
    return jsonify(viec=lam_giau(v) if v else None)


@app.post("/api/tho/anh_moi")
def tho_anh_moi():
    j = request.json or {}
    goc = str(j.get("goc") or "anh")
    if goc != "anh" and not re.fullmatch(r"anh_tao/[^/\\]+", goc):
        abort(400)
    csdl.ghi_anh_tao(os.path.basename(j["ten"]), j.get("thu_muc") or CHUA_PL, csdl.tach_dm(j.get("danh_muc")), j.get("gan_vao_mau"), j.get("nguoi"), goc)
    return jsonify(ok=True)


@app.post("/api/tho/xu_huong")
def tho_xu_huong():
    j = request.json or {}
    csdl.them_xu_huong(j["chu_de"], j["rel"], viec_id=j.get("viec"), nguoi=j.get("nguoi"))
    return jsonify(ok=True)


# =================================================================== XU HƯỚNG
def doc_json_kho(rel):
    try:
        return json.loads(KHO.doc(rel))
    except Exception:
        return None


@app.get("/api/xu_huong")
def api_xh_ds():
    return jsonify([{"rel": x["thu_muc"], "chu_de": x["chu_de"], "lan": x["thu_muc"].split("/")[-1], "nguoi": x["nguoi"], "xong": True}
                    for x in thay_duoc(csdl.ds_xu_huong())])


def _xoa_kho(rel):
    """Xoá 1 file / thư mục trong kho (Drive: vào Thùng rác Google, tự xoá sau 30 ngày). Không có thì bỏ qua."""
    try:
        p = KHO.duong_dan(rel) if hasattr(KHO, "duong_dan") else None
        if p and os.path.isdir(p):
            import shutil
            shutil.rmtree(p)
        elif KHO.ton_tai(rel):
            KHO.xoa(rel)
    except Exception:
        pass


@app.post("/api/phan_tich/go")
def api_phan_tich_go():
    """Gỡ dữ liệu phân tích cũ (xu hướng chỉ đúng 1 thời gian): lần phân tích xu hướng + video mẫu — xoá hẳn, không vào Thùng rác web.
    Prompt đã lưu vào thư viện từ các phân tích này vẫn giữ."""
    j = request.json or {}; da = 0
    for rel in [str(x) for x in (j.get("xu_huong") or [])][:100]:
        if ".." in rel.split("/") or not rel.strip("/"):
            continue
        _xoa_kho(f"xu_huong/{rel}")
        vid = csdl.xoa_xu_huong(rel)
        if vid:
            csdl.xoa_han_viec(vid)
        XH_NHO.pop(rel, None); da += 1
    for vid in [str(x) for x in (j.get("mau_video") or [])][:100]:
        v = csdl.lay_viec(vid)
        if not v or v["loai"] != "mau_video" or v["trang_thai"] not in ("xong", "lỗi"):
            continue
        for anh in v.get("khung") or []:
            _xoa_kho(csdl.rel_anh(anh)); csdl.xoa_anh(anh)
        if v.get("tep"):
            tep = str(v["tep"]).replace("\\", "/")
            if ".." not in tep.split("/"):
                _xoa_kho(f"mau_video/{tep}")
        csdl.xoa_han_viec(vid); da += 1
    csdl._KN_NHO[:] = [0, None]                       # chủ đề đã phân tích nằm trong kinh nghiệm shop -> tính lại
    if hasattr(KHO, "lam_moi"):
        KHO.lam_moi()
    return jsonify(da=da)


XH_NHO = {}            # rel -> chi tiết 1 lần phân tích ĐÃ XONG (có goi_y.json) — không đổi nữa nên nhớ lại, khỏi đọc Drive


@app.get("/api/xu_huong/<path:rel>")
def api_xh_ct(rel):
    if ".." in rel.split("/"):
        abort(404)
    if rel in XH_NHO:
        return jsonify(XH_NHO[rel])
    r = {"rel": rel}
    for f, k in (("goi_y.json", "goi_y"), ("tu_khoa.json", "tu_khoa")):
        d = doc_json_kho(f"xu_huong/{rel}/{f}")
        if d is not None:
            r[k] = d
    dl = doc_json_kho(f"xu_huong/{rel}/du_lieu.json")
    if dl:
        try:                                                  # 1 lần liệt kê thư mục khung thay vì hỏi Drive từng ảnh
            co_khung = {f[0] for f in KHO.ds_file(f"xu_huong/{rel}/khung")}
        except Exception:
            co_khung = set()
        r["video"] = [{"tieu_de": v.get("tieu_de"), "kenh": v.get("kenh"), "url": v.get("url"), "luot_xem": v.get("luot_xem"),
                       "vuot_troi": v.get("vuot_troi"), "giay": v.get("giay"),
                       "khung": f"{rel}/khung/{v['id']}.jpg" if f"{v['id']}.jpg" in co_khung else None}
                      for v in dl.get("top", [])]
        r["google_trends"] = dl.get("google_trends")
    sp = doc_json_kho(f"xu_huong/{rel}/san_pham.json")
    if sp:
        r["san"] = {"nguon": sp.get("nguon"), "thong_ke": sp.get("thong_ke"), "tiktok": (sp.get("tiktok") or [])[:10],
                    "top": [{k: x.get(k) for k in ("nguon", "ten", "gia", "da_ban", "anh", "url")} for x in (sp.get("top") or [])[:16]]}
    if not r.get("goi_y") and not r.get("tu_khoa") and not KHO.ton_tai(f"xu_huong/{rel}"):
        r["da_don"] = True                              # người dùng đã sao lưu + xoá thư mục kết quả trên Drive
    if r.get("goi_y") and dl:
        if len(XH_NHO) > 50:
            XH_NHO.clear()
        XH_NHO[rel] = r
    return jsonify(r)


# =================================================================== TRẠNG THÁI
_CHROME_TT = (0, {"chrome": False, "google": False, "chatgpt": False})


@app.get("/api/trang_thai")
def api_tt():
    chung = {"hang": csdl.so_viec_cho(), "kho_ok": KHO.co_san(), "don": (dang_don(), don_tt())[1], "kho_anh": "Google Drive / XuongVideo / anh" if KHO.loai == "drive"
             else os.path.join(KHO.goc, "anh"), "may_chu": TREN_MAY_CHU}
    if TU_CHAY_VIEC:                              # máy thợ chạy ngay trong chương trình -> kiểm tra Chrome trực tiếp
        import tho
        # nối CDP vào Chrome làm Chrome đổi thư mục tải sang thư mục tạm của lần nối đó (rồi xoá) -> Flow đang tải video bị lỗi / tải lại liên tục:
        # chỉ kiểm tra tối đa 1 lần / phút và KHÔNG kiểm tra khi máy thợ đang làm việc (dùng kết quả cũ)
        global _CHROME_TT
        if not tho.DANG_LAM and time.time() - _CHROME_TT[0] > 60:
            _CHROME_TT = (time.time(), tho.kiem_tra_chrome())
        return jsonify(**chung, **_CHROME_TT[1], tho=True, co_may=True, cong=tho.MAY_MAC_DINH["cong"],
                       **tho.HAN.get(tho.MAY_MAC_DINH["cong"], {}), **tho.dung_luong(KHO))
    cac_may = []
    for m in csdl.ds_may_tho():
        n = NHIP_THO.get(m["uid"], {}); song = time.time() - n.get("luc", 0) < 150
        dang = csdl.viec_dang_lam(m["uid"])
        cac_may.append({**m, "tho": song, "chrome": song and n.get("chrome", False), "google": song and n.get("google", False),
                        "chatgpt": song and n.get("chatgpt", False), "dang": dang and dang["id"], "hang": csdl.so_viec_cho(m["uid"]),
                        **{k: n.get(k) for k in ("tin_flow", "tin_luc", "gpt_het", "gpt_tb", "gpt_luc", "drive_trong", "drive_tong")}})
    dl = max((n for n in NHIP_THO.values() if n.get("drive_tong")), key=lambda n: n.get("luc", 0), default={})
    chung.update(drive_trong=dl.get("drive_trong"), drive_tong=dl.get("drive_tong"))   # dung lượng Drive (máy thợ đo, chung mọi máy)
    may_toi = csdl.may_cua(request.u["id"])
    toi = next((m for m in cac_may if m["uid"] == may_toi), None)
    chung["hang"] = csdl.so_viec_cho(may_toi) if may_toi else 0
    u = request.u; chu = csdl.lay_nguoi_dung(u["dung_may"]) if u.get("dung_may") and not u.get("cong_chrome") else None
    chung.update(chung_tat=(chu.get("ho_ten") or chu["ten_dang_nhap"]) if chu and chu.get("cong_chrome") and not chu.get("cho_dung_chung", 1) else None,
                 may_uid=may_toi, gioi_han_video=request.u.get("gioi_han_video"), video_hom_nay=csdl.so_video_hom_nay(request.u["id"]),
                 dung_chung=toi["ho_ten"] if toi and may_toi != request.u["id"] else None)
    if not toi:                                       # tài khoản chưa có máy thợ
        return jsonify(**chung, co_may=False, tho=False, chrome=False, google=False, chatgpt=False, cac_may=cac_may)
    return jsonify(**chung, co_may=True, tho=toi["tho"], chrome=toi["chrome"], google=toi["google"], chatgpt=toi["chatgpt"],
                   **{k: toi.get(k) for k in ("tin_flow", "tin_luc", "gpt_het", "gpt_tb", "gpt_luc")},
                   cong=toi["cong"], may_tho=NHIP_THO.get(toi["uid"], {}).get("may", ""), cac_may=cac_may)


# =================================================================== KHỞI ĐỘNG
def khoi_dong_tho_noi_bo():
    if not TU_CHAY_VIEC:
        return
    import tho
    danh_dau_viec_do_dang("bị ngắt khi tắt chương trình")
    threading.Thread(target=tho.vong_lap, args=(tho.NoiBo(lam_giau), KHO), kwargs={"nghi": 2}, daemon=True).start()


if __name__ == "__main__":
    khoi_dong_tho_noi_bo()
    print("Mở http://127.0.0.1:5010  (bản local — dữ liệu trong", os.path.join(ROOT, "du_lieu") + ")")
    app.run(host="127.0.0.1", port=5010, debug=False, threaded=True)
