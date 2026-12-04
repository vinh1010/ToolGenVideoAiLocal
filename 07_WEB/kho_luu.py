"""
KHO ẢNH / VIDEO / BÁO CÁO — đường dẫn tương đối dùng "/" tính từ thư mục gốc XuongVideo:
  anh/<danh mục>/<tên>                     ẢNH PHÔI / thư viện dùng chung (giữ lâu dài)
  anh_tao/<tài khoản>/<danh mục>/<tên>      ảnh AI tạo ra  ┐
  video/<tài khoản>/<danh mục>/<tên>.mp4    video          │ KẾT QUẢ theo tài khoản — cuối ngày người dùng
  xu_huong/<tài khoản>/<chủ đề>/<lần>/...   phân tích      │ tự sao lưu rồi xoá (web chịu được file đã dọn)
  mau_video/<tài khoản>/<tên>               video mẫu      ┘
  (dữ liệu cũ trước khi có nhiều tài khoản: video/<danh mục>/..., xu_huong/<chủ đề>/... — vẫn đọc được)
  thung_rac/...
Hai cách truy cập, cùng một bộ lệnh:
  KhoMay   — thư mục trên máy (Google Drive cho máy tính: G:\\My Drive\\XuongVideo) — dùng trên máy bạn + máy thợ
  KhoDrive — Google Drive API (OAuth refresh token của chủ Drive) — dùng trên Render (không có ổ G:)
"""
import io, mimetypes, os, tempfile, threading, time
from datetime import datetime, timedelta, timezone

DUOI_ANH = (".png", ".jpg", ".jpeg", ".webp")
GOC_ANH_TAO = "anh_tao"                 # ảnh AI: anh_tao/<tài khoản>/<danh mục>/
GOC_KET_QUA = (GOC_ANH_TAO, "video", "xu_huong", "mau_video")   # người dùng tự dọn cuối ngày
GIO_VN = timezone(timedelta(hours=7))


class KhoMay:
    loai = "may"

    def __init__(self, goc):
        self.goc = goc

    def duong_dan(self, rel):
        return os.path.join(self.goc, *[x for x in rel.split("/") if x])

    def co_san(self):
        return os.path.isdir(self.goc)

    def ton_tai(self, rel):
        return os.path.exists(self.duong_dan(rel))

    def doc(self, rel):
        return open(self.duong_dan(rel), "rb").read()

    def ghi(self, rel, data):
        p = self.duong_dan(rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)

    def chuyen(self, cu, moi):
        a, b = self.duong_dan(cu), self.duong_dan(moi)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        os.replace(a, b)

    def ds_file(self, rel):
        """[(tên, thời gian, cỡ byte)] các file trong 1 thư mục (không đệ quy)."""
        p = self.duong_dan(rel)
        if not os.path.isdir(p):
            return []
        return [(f.name, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime)), f.stat().st_size)
                for f in os.scandir(p) if f.is_file()]

    def xoa(self, rel):
        os.remove(self.duong_dan(rel))     # thư mục G: đồng bộ Drive -> file vẫn nằm trong Thùng rác của Google Drive 30 ngày

    def _quet_1(self, goc_rel, out):
        goc = self.duong_dan(goc_rel)
        tg = lambda p: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))
        for muc in os.scandir(goc):
            if muc.is_file() and muc.name.lower().endswith(DUOI_ANH):
                out.setdefault(muc.name, (goc_rel, "", tg(muc.path)))
            elif muc.is_dir() and not muc.name.startswith((".", "_")):
                for f in os.scandir(muc.path):
                    if f.is_file() and f.name.lower().endswith(DUOI_ANH):
                        out.setdefault(f.name, (goc_rel, muc.name, tg(f.path)))

    def quet_anh(self):
        """{tên ảnh: (gốc, thư mục con, thời gian)} trong anh/ (phôi) + anh_tao/<tài khoản>/ (ảnh AI). None nếu kho không truy cập được."""
        if not os.path.isdir(self.duong_dan("anh")):
            return None
        out = {}
        self._quet_1("anh", out)
        p = self.duong_dan(GOC_ANH_TAO)
        if os.path.isdir(p):
            for tk in os.scandir(p):
                if tk.is_dir() and not tk.name.startswith((".", "_")):
                    self._quet_1(f"{GOC_ANH_TAO}/{tk.name}", out)
        return out

    def phuc_vu(self, rel):
        """Đường dẫn file trên máy để gửi cho trình duyệt (hỗ trợ tua video)."""
        p = self.duong_dan(rel)
        return p if os.path.isfile(p) else None


class KhoDrive:
    """Google Drive API v3. Cần: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN (03_CONG_CU/lay_token_drive.py),
    DRIVE_THU_MUC (tên thư mục gốc trong My Drive, mặc định XuongVideo) hoặc DRIVE_THU_MUC_ID."""
    loai = "drive"
    THU_MUC = "application/vnd.google-apps.folder"

    def __init__(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        cre = Credentials(None, refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"], client_id=os.environ["GOOGLE_CLIENT_ID"],
                          client_secret=os.environ["GOOGLE_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token",
                          scopes=["https://www.googleapis.com/auth/drive"])
        self.api = build("drive", "v3", credentials=cre, cache_discovery=False)
        self.khoa = threading.RLock()               # thư viện Google không an toàn đa luồng
        self.ids = {}                                # đường dẫn tương đối -> id
        self.meta = {}                               # id -> (thời điểm lấy, modifiedTime, size)
        self.tam = os.path.join(tempfile.gettempdir(), "kho_drive_cache"); os.makedirs(self.tam, exist_ok=True)
        self._quet = (0, None)
        goc_id = os.environ.get("DRIVE_THU_MUC_ID")
        if not goc_id:
            ten = os.environ.get("DRIVE_THU_MUC", "XuongVideo")
            goc_id = self._tim("root", ten, thu_muc=True)
            if not goc_id:          # không tự tạo: thường là cấp quyền nhầm tài khoản Google
                with self.khoa:
                    tk = self.api.about().get(fields="user(emailAddress)").execute()["user"]["emailAddress"]
                raise RuntimeError(f"Không thấy thư mục '{ten}' trong My Drive của tài khoản {tk} — "
                                   f"chạy lại 03_CONG_CU/lay_token_drive.py bằng đúng tài khoản Google đang đồng bộ ổ G:")
        self.ids[""] = goc_id

    # ---------- tiện ích
    @staticmethod
    def _q(s):
        return s.replace("\\", "\\\\").replace("'", "\\'")

    def _tim(self, cha, ten, thu_muc=None):
        q = f"'{cha}' in parents and name='{self._q(ten)}' and trashed=false"
        if thu_muc is not None:
            q += f" and mimeType{'=' if thu_muc else '!='}'{self.THU_MUC}'"
        with self.khoa:
            r = self.api.files().list(q=q, fields="files(id)", pageSize=2, supportsAllDrives=True).execute()
        return r["files"][0]["id"] if r.get("files") else None

    def _tao_thu_muc(self, cha, ten):
        with self.khoa:
            return self.api.files().create(body={"name": ten, "mimeType": self.THU_MUC, "parents": [cha]}, fields="id").execute()["id"]

    def _id(self, rel, tao_thu_muc=False):
        """id của file / thư mục theo đường dẫn tương đối; tao_thu_muc=True: tạo các thư mục còn thiếu."""
        rel = "/".join(x for x in rel.split("/") if x)
        if rel in self.ids:
            return self.ids[rel]
        cha_rel, _, ten = rel.rpartition("/")
        cha = self._id(cha_rel, tao_thu_muc)
        if not cha:
            return None
        i = self._tim(cha, ten)
        if not i and tao_thu_muc:
            i = self._tao_thu_muc(cha, ten)
        if i:
            self.ids[rel] = i
        return i

    def _con(self, cha_id):
        out, tok = [], None
        while True:
            with self.khoa:
                r = self.api.files().list(q=f"'{cha_id}' in parents and trashed=false", pageSize=1000, pageToken=tok,
                                          fields="nextPageToken, files(id, name, mimeType, modifiedTime, size)").execute()
            out += r.get("files", []); tok = r.get("nextPageToken")
            if not tok:
                return out

    @staticmethod
    def _gio(iso):
        try:
            return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(GIO_VN).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return time.strftime("%Y-%m-%d %H:%M:%S")

    # ---------- bộ lệnh chung
    def co_san(self):
        return bool(self.ids.get(""))

    def ton_tai(self, rel):
        try:
            return bool(self._id(rel))
        except Exception:
            return False

    def doc(self, rel):
        i = self._id(rel)
        if not i:
            raise FileNotFoundError(rel)
        with self.khoa:
            return self.api.files().get_media(fileId=i).execute()

    def quen(self, rel):
        """Bỏ id đã nhớ của rel và mọi thứ bên trong (thư mục kết quả có thể đã bị người dùng xoá trên Drive)."""
        rel = "/".join(x for x in rel.split("/") if x)
        for k in [k for k in self.ids if k == rel or k.startswith(rel + "/")]:
            self.ids.pop(k, None)

    def ghi(self, rel, data):
        from googleapiclient.http import MediaIoBaseUpload
        if rel.split("/")[0] in GOC_KET_QUA:              # không ghi vào thư mục đã nằm trong Thùng rác Google
            self.quen(rel.split("/")[0])
        cha_rel, _, ten = rel.rpartition("/")
        cha = self._id(cha_rel, tao_thu_muc=True)
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mimetypes.guess_type(ten)[0] or "application/octet-stream", resumable=len(data) > 5_000_000)
        cu = self._id(rel)
        with self.khoa:
            if cu:
                self.api.files().update(fileId=cu, media_body=media).execute()
            else:
                self.ids[rel] = self.api.files().create(body={"name": ten, "parents": [cha]}, media_body=media, fields="id").execute()["id"]

    def chuyen(self, cu, moi):
        i = self._id(cu)
        if not i:
            raise FileNotFoundError(cu)
        cha_moi_rel, _, ten_moi = moi.rpartition("/")
        cha_moi = self._id(cha_moi_rel, tao_thu_muc=True)
        with self.khoa:
            cha_cu = ",".join(self.api.files().get(fileId=i, fields="parents").execute().get("parents", []))
            self.api.files().update(fileId=i, addParents=cha_moi, removeParents=cha_cu, body={"name": ten_moi}, fields="id").execute()
        self.ids.pop("/".join(x for x in cu.split("/") if x), None); self.ids[moi] = i

    def ds_file(self, rel):
        i = self._id(rel)
        if not i:
            return []
        out = []
        for f in self._con(i):
            if f["mimeType"] != self.THU_MUC:
                self.ids["/".join(x for x in (rel, f["name"]) if x)] = f["id"]
                out.append((f["name"], self._gio(f.get("modifiedTime", "")), int(f.get("size") or 0)))
        return out

    def xoa(self, rel):
        i = self._id(rel)
        if not i:
            raise FileNotFoundError(rel)
        with self.khoa:                    # vào Thùng rác của Google Drive (Google tự xoá sau 30 ngày)
            self.api.files().update(fileId=i, body={"trashed": True}, fields="id").execute()
        self.ids.pop("/".join(x for x in rel.split("/") if x), None)

    def quet_anh(self, ttl=60):
        """Như KhoMay.quet_anh (gốc, thư mục, thời gian); gọi API tối đa 1 lần / 60 giây (đỡ tốn hạn mức)."""
        if time.time() - self._quet[0] < ttl and self._quet[1] is not None:
            return self._quet[1]
        def quet_1(goc_rel, goc_id, out):
            for f in self._con(goc_id):
                if f["mimeType"] == self.THU_MUC:
                    if f["name"].startswith((".", "_")):
                        continue
                    self.ids[f"{goc_rel}/{f['name']}"] = f["id"]
                    for g in self._con(f["id"]):
                        if g["mimeType"] != self.THU_MUC and g["name"].lower().endswith(DUOI_ANH):
                            self.ids[f"{goc_rel}/{f['name']}/{g['name']}"] = g["id"]
                            out.setdefault(g["name"], (goc_rel, f["name"], self._gio(g.get("modifiedTime", ""))))
                elif f["name"].lower().endswith(DUOI_ANH):
                    self.ids[f"{goc_rel}/{f['name']}"] = f["id"]
                    out.setdefault(f["name"], (goc_rel, "", self._gio(f.get("modifiedTime", ""))))
        try:
            out = {}
            quet_1("anh", self._id("anh", tao_thu_muc=True), out)
            self.ids.pop(GOC_ANH_TAO, None)               # người dùng dọn cả thư mục cuối ngày -> không dùng id cũ
            tao = self._id(GOC_ANH_TAO)
            if tao:
                for tk in self._con(tao):
                    if tk["mimeType"] == self.THU_MUC and not tk["name"].startswith((".", "_")):
                        self.ids[f"{GOC_ANH_TAO}/{tk['name']}"] = tk["id"]
                        quet_1(f"{GOC_ANH_TAO}/{tk['name']}", tk["id"], out)
        except Exception:
            return None
        self._quet = (time.time(), out)
        return out

    def lam_moi(self):
        self._quet = (0, None)

    def phuc_vu(self, rel):
        """Tải file về bộ nhớ tạm của máy chủ (giữ lại lần sau) và trả đường dẫn — để gửi cho trình duyệt (có tua video)."""
        i = self._id(rel)
        if not i:
            return None
        m = self.meta.get(i)
        if not m or time.time() - m[0] > 300:
            with self.khoa:
                f = self.api.files().get(fileId=i, fields="modifiedTime, size").execute()
            m = self.meta[i] = (time.time(), f.get("modifiedTime", ""), f.get("size", ""))
        duoi = os.path.splitext(rel)[1]
        p = os.path.join(self.tam, f"{i}_{m[1].replace(':', '')}{duoi}")
        if not os.path.exists(p):
            tmp = p + ".tai"
            open(tmp, "wb").write(self.doc(rel))
            os.replace(tmp, p)
        return p


def tao_kho(goc_may):
    """Có cấu hình Google Drive API (Render) -> KhoDrive; ngược lại -> thư mục trên máy."""
    if os.environ.get("GOOGLE_REFRESH_TOKEN"):
        try:
            return KhoDrive()
        except Exception as e:     # web vẫn chạy (đăng nhập, prompt...), giao diện báo ○ Google Drive
            print("LỖI KHO GOOGLE DRIVE:", e, flush=True)
            return KhoMay(os.path.join(tempfile.gettempdir(), "kho_khong_ket_noi_duoc"))
    return KhoMay(goc_may)
