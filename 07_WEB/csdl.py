"""
CƠ SỞ DỮ LIỆU của Xưởng video — 1 bộ mã chạy được cả:
  - SQLite  (trên máy): file 07_WEB/du_lieu.db — mặc định
  - PostgreSQL (Neon, dùng cho bản trên Render): đặt biến môi trường DATABASE_URL=postgresql://...?sslmode=require
SQL viết theo cú pháp chung của cả hai (ON CONFLICT, RETURNING, lower(), không group_concat / COLLATE NOCASE / rowid).
File ảnh / video / báo cáo nằm trong KHO (kho_luu.py: thư mục Google Drive trên máy hoặc Google Drive API trên Render).
"""
import json, os, re, sqlite3, time

HERE = os.path.dirname(os.path.abspath(__file__))
F_DB = os.path.join(os.path.dirname(HERE), "du_lieu", "du_lieu.db")     # BẢN LOCAL
os.makedirs(os.path.dirname(F_DB), exist_ok=True)
DB_URL = os.environ.get("DATABASE_URL", "")
PG = DB_URL.startswith(("postgres://", "postgresql://"))

LUOC_DO = """
CREATE TABLE IF NOT EXISTS cau_hinh (khoa TEXT PRIMARY KEY, gia_tri TEXT);

CREATE TABLE IF NOT EXISTS nguoi_dung (
  id              {ID},
  ten_dang_nhap   TEXT NOT NULL UNIQUE,
  ho_ten          TEXT NOT NULL DEFAULT '',
  mat_khau_hash   TEXT NOT NULL,
  vai_tro         TEXT NOT NULL DEFAULT 'nhan_vien' CHECK (vai_tro IN ('quan_tri', 'nhan_vien')),
  kich_hoat       INTEGER NOT NULL DEFAULT 1,
  tao_luc         TEXT NOT NULL,
  dang_nhap_cuoi  TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_nguoi_dung_ten ON nguoi_dung (lower(ten_dang_nhap));

CREATE TABLE IF NOT EXISTS nhat_ky_dang_nhap (
  id             {ID},
  ten_dang_nhap  TEXT NOT NULL,
  nguoi_dung_id  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  thanh_cong     INTEGER NOT NULL,
  dia_chi        TEXT,
  luc            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS danh_muc (
  id   {ID},
  ten  TEXT NOT NULL UNIQUE
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_danh_muc_ten ON danh_muc (lower(ten));

CREATE TABLE IF NOT EXISTS anh (
  id         {ID},
  ten_file   TEXT NOT NULL UNIQUE,
  nguon      TEXT NOT NULL DEFAULT 'that' CHECK (nguon IN ('that', 'ai')),
  tao_luc    TEXT NOT NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  thu_muc    TEXT NOT NULL DEFAULT '',         -- thư mục con (= tên danh mục đầu tiên)
  goc        TEXT NOT NULL DEFAULT 'anh'       -- 'anh' (phôi, dùng chung) | 'anh_tao/<tài khoản>' (ảnh AI — kết quả, cuối ngày dọn)
);
CREATE TABLE IF NOT EXISTS anh_danh_muc (
  anh_id       INTEGER NOT NULL REFERENCES anh(id) ON DELETE CASCADE,
  danh_muc_id  INTEGER NOT NULL REFERENCES danh_muc(id) ON DELETE CASCADE,
  luc          {THUC} NOT NULL DEFAULT 0,      -- thứ tự gán (danh mục gán trước = thư mục chứa ảnh)
  PRIMARY KEY (anh_id, danh_muc_id)
);

CREATE TABLE IF NOT EXISTS prompt (
  id         {ID},
  loai       TEXT NOT NULL CHECK (loai IN ('anh', 'video')),
  ten        TEXT NOT NULL,
  noi_dung   TEXT NOT NULL,
  model      TEXT,
  giong      TEXT,                 -- JSON {"vùng","chất","tuổi","tốc độ"}
  loi        TEXT NOT NULL DEFAULT '',
  lien_ket   INTEGER,              -- prompt video: id prompt ảnh đi kèm (khung hình đầu) — tự chọn cặp ở trang Tạo video
  tao_luc    TEXT NOT NULL,
  sua_luc    TEXT NOT NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc    TEXT NOT NULL DEFAULT ''   -- khác rỗng = đã xoá (thùng rác, khôi phục được)
);
CREATE TABLE IF NOT EXISTS prompt_danh_muc (
  prompt_id    INTEGER NOT NULL REFERENCES prompt(id) ON DELETE CASCADE,
  danh_muc_id  INTEGER NOT NULL REFERENCES danh_muc(id) ON DELETE CASCADE,
  PRIMARY KEY (prompt_id, danh_muc_id)
);
CREATE TABLE IF NOT EXISTS prompt_anh (
  prompt_id  INTEGER NOT NULL REFERENCES prompt(id) ON DELETE CASCADE,
  anh_id     INTEGER NOT NULL REFERENCES anh(id) ON DELETE CASCADE,
  thu_tu     INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (prompt_id, anh_id)
);

CREATE TABLE IF NOT EXISTS viec (
  id          TEXT PRIMARY KEY,
  loai        TEXT NOT NULL CHECK (loai IN ('anh', 'video', 'anh_video', 'xu_huong', 'hoc_hoi', 'mau_video')),
  trang_thai  TEXT NOT NULL,
  tham_so     TEXT NOT NULL,       -- JSON: ảnh, prompt, lời thoại, giọng, độ dài...
  ket_qua     TEXT NOT NULL DEFAULT '{}',   -- JSON: anh_ra, video_ra, qa, xu_huong, loi_chay, giay_chay
  log         TEXT NOT NULL DEFAULT '[]',   -- JSON mảng dòng nhật ký
  tao_luc     TEXT NOT NULL,
  tao_ts      {THUC} NOT NULL,
  nguoi_tao   INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc     TEXT NOT NULL DEFAULT ''   -- khác rỗng = kết quả đã xoá (nằm trong Thùng rác, khôi phục được)
);
CREATE INDEX IF NOT EXISTS ix_viec_ts ON viec(tao_ts);

CREATE TABLE IF NOT EXISTS xu_huong (
  id         {ID},
  chu_de     TEXT NOT NULL,
  thu_muc    TEXT NOT NULL UNIQUE,  -- đường dẫn tương đối trong kho xu_huong/
  tao_luc    TEXT NOT NULL,
  viec_id    TEXT REFERENCES viec(id) ON DELETE SET NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS ke_hoach (   -- kế hoạch nội dung: ý tưởng từ Xu hướng -> ảnh -> video -> đã đăng
  id         {ID},
  loai       TEXT NOT NULL DEFAULT 'video',   -- video (ảnh khung đầu + video) | anh (ảnh quảng cáo)
  ten        TEXT NOT NULL,
  chu_de     TEXT NOT NULL DEFAULT '',
  xu_huong   TEXT NOT NULL DEFAULT '',        -- lần phân tích gốc (xu_huong/<rel>)
  y          TEXT NOT NULL DEFAULT '{}',      -- JSON ý tưởng: dinh_dang, nhan_vat, boi_canh, cau_chuyen, loi_thoai, prompt_anh, prompt_video...
  anh        TEXT NOT NULL DEFAULT '[]',      -- ảnh phôi (trang phục shop)
  da_dang    INTEGER NOT NULL DEFAULT 0,
  hieu_qua   TEXT NOT NULL DEFAULT '{}',      -- JSON: luot_xem, don, link, ghi_chu
  hang_doi   TEXT NOT NULL DEFAULT '',        -- khác rỗng = đang xếp hàng chờ máy thợ chạy (thời điểm xếp)
  nguoi_xep  INTEGER,
  tao_luc    TEXT NOT NULL,
  sua_luc    TEXT NOT NULL DEFAULT '',
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rac (     -- ảnh / video đã xoá (file nằm trong thung_rac/ trên Drive): nhớ chỗ cũ để khôi phục
  ten_rac    TEXT PRIMARY KEY,       -- tên file trong thung_rac/
  loai       TEXT NOT NULL,          -- anh | video
  goc        TEXT NOT NULL,          -- đường dẫn cũ trong kho (anh/<thư mục>/<tên>, video/<danh mục>/<tên>.mp4)
  danh_muc   TEXT NOT NULL DEFAULT '[]',
  viec_id    TEXT,
  xoa_luc    TEXT NOT NULL,
  nguoi_xoa  TEXT
);
"""
BANG = ["cau_hinh", "nguoi_dung", "nhat_ky_dang_nhap", "danh_muc", "anh", "anh_danh_muc", "prompt", "prompt_danh_muc",
        "prompt_anh", "viec", "xu_huong", "rac", "ke_hoach"]          # thứ tự tạo / chép (theo khoá ngoại)


def bay_gio():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ============================================================ KẾT NỐI (SQLite / PostgreSQL)
class Hang(dict):
    """1 dòng kết quả: đọc theo tên cột (r["ten"]) hoặc vị trí (r[0]); lặp / giải nén theo giá trị như tuple."""
    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)

    def __iter__(self):
        return iter(list(self.values()))


class _KetNoi:
    def __init__(self):
        if PG:
            import psycopg
            # Neon / PgBouncer (gộp kết nối): tắt prepared statement tự động; chuỗi kết nối Neon đã có sslmode=require
            self.c = psycopg.connect(DB_URL, prepare_threshold=None, connect_timeout=15,
                                     row_factory=lambda cur: (lambda vals, ten=[d.name for d in (cur.description or [])]: Hang(zip(ten, vals))))
        else:
            self.c = sqlite3.connect(F_DB, timeout=15)
            self.c.row_factory = lambda cur, row: Hang(zip([d[0] for d in cur.description], row))
            self.c.execute("PRAGMA foreign_keys = ON")
            self.c.execute("PRAGMA journal_mode = WAL")

    def execute(self, sql, tham=()):
        if PG:
            sql = sql.replace("?", "%s")
        return self.c.execute(sql, tuple(tham))

    def commit(self):
        self.c.commit()

    def rollback(self):
        self.c.rollback()

    def close(self):
        self.c.close()


def ket_noi():
    return _KetNoi()


class Phien:
    """with Phien() as c: ... -> tự commit / rollback, tự đóng."""
    def __enter__(self):
        self.c = ket_noi(); return self.c

    def __exit__(self, t, v, tb):
        (self.c.rollback if t else self.c.commit)(); self.c.close()


def _luoc_do():
    return LUOC_DO.replace("{ID}", "SERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY") \
                  .replace("{THUC}", "DOUBLE PRECISION" if PG else "REAL")


def _co_cot(c, bang, cot):
    if PG:
        return bool(c.execute("SELECT 1 FROM information_schema.columns WHERE table_name=? AND column_name=?", (bang, cot)).fetchone())
    return cot in [r["name"] for r in c.execute(f"PRAGMA table_info({bang})")]


def khoi_tao():
    with Phien() as c:
        for cau in [x.strip() for x in re.sub(r"--[^\n]*", "", _luoc_do()).split(";") if x.strip()]:
            c.execute(cau)
        # nâng cấp CSDL SQLite cũ (tạo trước khi có các cột này)
        if not _co_cot(c, "anh", "thu_muc"):
            c.execute("ALTER TABLE anh ADD COLUMN thu_muc TEXT NOT NULL DEFAULT ''")
        if not _co_cot(c, "anh_danh_muc", "luc"):
            c.execute("ALTER TABLE anh_danh_muc ADD COLUMN luc REAL NOT NULL DEFAULT 0")
        if not _co_cot(c, "prompt", "xoa_luc"):
            c.execute("ALTER TABLE prompt ADD COLUMN xoa_luc TEXT NOT NULL DEFAULT ''")
        if _co_cot(c, "ke_hoach", "id") and not _co_cot(c, "ke_hoach", "hang_doi"):
            c.execute("ALTER TABLE ke_hoach ADD COLUMN hang_doi TEXT NOT NULL DEFAULT ''")
            c.execute("ALTER TABLE ke_hoach ADD COLUMN nguoi_xep INTEGER")
        if not _co_cot(c, "prompt", "lien_ket"):
            c.execute("ALTER TABLE prompt ADD COLUMN lien_ket INTEGER")
        if not _co_cot(c, "viec", "xoa_luc"):
            c.execute("ALTER TABLE viec ADD COLUMN xoa_luc TEXT NOT NULL DEFAULT ''")
        if not _co_cot(c, "anh", "goc"):
            c.execute("ALTER TABLE anh ADD COLUMN goc TEXT NOT NULL DEFAULT 'anh'")
        if not _co_cot(c, "nguoi_dung", "cong_chrome"):      # máy thợ riêng của tài khoản: Chrome cổng riêng (NULL = chưa có)
            c.execute("ALTER TABLE nguoi_dung ADD COLUMN cong_chrome INTEGER")
            r = c.execute("SELECT id FROM nguoi_dung WHERE vai_tro='quan_tri' ORDER BY id LIMIT 1").fetchone()
            if r:                                             # máy thợ + Chrome 9333 sẵn có = của quản trị viên đầu tiên
                c.execute("UPDATE nguoi_dung SET cong_chrome=9333 WHERE id=?", (r[0],))
        if not _co_cot(c, "nguoi_dung", "dung_may"):         # dùng chung máy thợ của tài khoản khác (id chủ máy)
            c.execute("ALTER TABLE nguoi_dung ADD COLUMN dung_may INTEGER")
        if not _co_cot(c, "nguoi_dung", "cho_dung_chung"):   # chủ máy tạm tắt dùng chung (0) -> người dùng chung tạm dừng
            c.execute("ALTER TABLE nguoi_dung ADD COLUMN cho_dung_chung INTEGER NOT NULL DEFAULT 1")
        if not _co_cot(c, "nguoi_dung", "chung_du_lieu"):    # 1 = thấy / cho thấy dữ liệu với các tài khoản cũng bật
            c.execute("ALTER TABLE nguoi_dung ADD COLUMN chung_du_lieu INTEGER NOT NULL DEFAULT 0")
        if not _co_cot(c, "nguoi_dung", "gioi_han_video"):   # số video tối đa mỗi ngày (NULL = không giới hạn)
            c.execute("ALTER TABLE nguoi_dung ADD COLUMN gioi_han_video INTEGER")
        _cho_loai_viec_moi(c)


def _cho_loai_viec_moi(c):
    """CSDL cũ: ràng buộc loai của bảng viec chưa có loại mới (hoc_hoi: rút bài học, mau_video: mổ xẻ video mẫu) -> nới ràng buộc."""
    LOAI = "('anh', 'video', 'anh_video', 'xu_huong', 'hoc_hoi', 'mau_video')"
    if PG:
        r = c.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='viec'::regclass AND conname='viec_loai_check'").fetchone()
        if r and "mau_video" not in r[0]:
            c.execute("ALTER TABLE viec DROP CONSTRAINT viec_loai_check")
            c.execute(f"ALTER TABLE viec ADD CONSTRAINT viec_loai_check CHECK (loai IN {LOAI})")
        return
    r = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='viec'").fetchone()
    if not r or "mau_video" in r[0]:
        return
    cot = "id, loai, trang_thai, tham_so, ket_qua, log, tao_luc, tao_ts, nguoi_tao, xoa_luc"
    import re as _re
    c.execute(_re.sub(r"loai IN \([^)]*\)", "loai IN " + LOAI, r[0].replace("CREATE TABLE viec", "CREATE TABLE viec_moi", 1), count=1))
    lien = c.execute("SELECT id, viec_id FROM xu_huong WHERE viec_id IS NOT NULL").fetchall()   # DROP xoá khoá ngoại -> giữ lại
    c.execute(f"INSERT INTO viec_moi({cot}) SELECT {cot} FROM viec")
    c.execute("DROP TABLE viec")
    c.execute("ALTER TABLE viec_moi RENAME TO viec")
    c.execute("CREATE INDEX IF NOT EXISTS ix_viec_ts ON viec(tao_ts)")
    for r in lien:
        c.execute("UPDATE xu_huong SET viec_id=? WHERE id=?", (r[1], r[0]))


def cau_hinh(khoa, gia_tri=None):
    with Phien() as c:
        if gia_tri is None:
            r = c.execute("SELECT gia_tri FROM cau_hinh WHERE khoa=?", (khoa,)).fetchone()
            return r[0] if r else None
        c.execute("INSERT INTO cau_hinh(khoa, gia_tri) VALUES(?, ?) ON CONFLICT(khoa) DO UPDATE SET gia_tri=excluded.gia_tri", (khoa, gia_tri))


# ============================================================ DANH MỤC
def tach_dm(v):
    if isinstance(v, list):
        v = ",".join(map(str, v))
    out = []
    for x in (v or "").split(","):
        x = " ".join(x.split())
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out


def _dm_ids(c, ten_ds):
    ids = []
    for t in tach_dm(ten_ds):
        r = c.execute("SELECT id FROM danh_muc WHERE lower(ten)=lower(?)", (t,)).fetchone()
        ids.append(r[0] if r else c.execute("INSERT INTO danh_muc(ten) VALUES(?) RETURNING id", (t,)).fetchone()[0])
    return ids


def don_dm_trong():
    """Tự xoá danh mục không còn ảnh nào VÀ không còn prompt nào (kể cả prompt trong thùng rác — để khôi phục còn nhãn)."""
    with Phien() as c:
        c.execute("""DELETE FROM danh_muc WHERE NOT EXISTS (SELECT 1 FROM anh_danh_muc WHERE danh_muc_id=danh_muc.id)
                     AND NOT EXISTS (SELECT 1 FROM prompt_danh_muc WHERE danh_muc_id=danh_muc.id)""")


def ds_danh_muc():
    don_dm_trong()
    with Phien() as c:
        return [r[0] for r in c.execute("""SELECT ten FROM danh_muc d WHERE EXISTS (SELECT 1 FROM anh_danh_muc WHERE danh_muc_id=d.id)
                                          OR EXISTS (SELECT 1 FROM prompt_danh_muc WHERE danh_muc_id=d.id) ORDER BY lower(ten)""")]


def thong_ke_danh_muc(loai="anh"):
    """loai='anh': danh mục đang gắn cho ít nhất 1 ảnh + số ảnh. loai='prompt': gắn cho ít nhất 1 prompt (chưa xoá) + số prompt."""
    don_dm_trong()
    sql = ("""SELECT d.ten, COUNT(*) FROM danh_muc d JOIN anh_danh_muc ad ON ad.danh_muc_id=d.id
              GROUP BY d.id, d.ten ORDER BY lower(d.ten)""" if loai == "anh" else
           """SELECT d.ten, COUNT(*) FROM danh_muc d JOIN prompt_danh_muc pd ON pd.danh_muc_id=d.id
              JOIN prompt p ON p.id=pd.prompt_id WHERE p.xoa_luc='' GROUP BY d.id, d.ten ORDER BY lower(d.ten)""")
    with Phien() as c:
        return [{"ten": r[0], "so": r[1]} for r in c.execute(sql)]


def xoa_danh_muc(ten, loai="anh"):
    """Gỡ 1 danh mục khỏi mọi ẢNH (loai='anh') hoặc mọi PROMPT (loai='prompt') — không xoá ảnh / prompt, không đụng loại kia.
    Ảnh đang nằm ở thư mục danh mục này -> chuyển sang thư mục danh mục kế tiếp, hết -> 'Chưa phân loại'.
    Danh mục rỗng (không còn ảnh, không còn prompt) tự bị xoá. Trả số mục bị ảnh hưởng."""
    with Phien() as c:
        r = c.execute("SELECT id FROM danh_muc WHERE lower(ten)=lower(?)", (ten,)).fetchone()
        if not r:
            return 0
        if loai == "prompt":
            n = c.execute("SELECT COUNT(*) FROM prompt_danh_muc WHERE danh_muc_id=?", (r[0],)).fetchone()[0]
            c.execute("DELETE FROM prompt_danh_muc WHERE danh_muc_id=?", (r[0],))
            return n
        anh_ids = [x[0] for x in c.execute("SELECT anh_id FROM anh_danh_muc WHERE danh_muc_id=?", (r[0],)).fetchall()]
        c.execute("DELETE FROM anh_danh_muc WHERE danh_muc_id=?", (r[0],))
        for a in anh_ids:
            _sap_xep(c, a)
        return len(anh_ids)


def doi_ten_danh_muc(cu, moi, loai="anh"):
    """Đổi tên danh mục của ẢNH (loai='anh') hoặc PROMPT (loai='prompt'). Tên mới đã có -> gộp vào danh mục đó.
    Chỉ đổi chữ hoa/thường -> đổi thẳng tên. Ảnh chuyển sang thư mục theo tên mới trên Drive. Trả số mục được chuyển."""
    moi = " ".join((moi or "").split())
    if not moi or _KY_TU_CAM.search(moi):
        raise ValueError('Tên danh mục không được trống và không chứa \\ / : * ? " < > |')
    with Phien() as c:
        r = c.execute("SELECT id FROM danh_muc WHERE lower(ten)=lower(?)", (cu,)).fetchone()
        if not r:
            raise ValueError(f"Không thấy danh mục “{cu}”")
        id_cu = r[0]
        if cu.lower() == moi.lower():                               # chỉ đổi hoa / thường: đổi tên chung
            c.execute("UPDATE danh_muc SET ten=? WHERE id=?", (moi, id_cu))
            ids = [x[0] for x in c.execute("SELECT anh_id FROM anh_danh_muc WHERE danh_muc_id=?", (id_cu,)).fetchall()]
            for a in ids:
                _sap_xep(c, a)
            return len(ids)
        id_moi = _dm_ids(c, [moi])[0]
        if loai == "prompt":
            ids = [x[0] for x in c.execute("SELECT prompt_id FROM prompt_danh_muc WHERE danh_muc_id=?", (id_cu,)).fetchall()]
            for p in ids:
                c.execute("INSERT INTO prompt_danh_muc(prompt_id, danh_muc_id) VALUES(?,?) ON CONFLICT DO NOTHING", (p, id_moi))
            c.execute("DELETE FROM prompt_danh_muc WHERE danh_muc_id=?", (id_cu,))
            return len(ids)
        rows = c.execute("SELECT anh_id, luc FROM anh_danh_muc WHERE danh_muc_id=?", (id_cu,)).fetchall()
        for a, luc in rows:                                         # giữ thứ tự gán (danh mục đầu = thư mục chứa ảnh)
            c.execute("INSERT INTO anh_danh_muc(anh_id, danh_muc_id, luc) VALUES(?,?,?) ON CONFLICT DO NOTHING", (a, id_moi, luc))
        c.execute("DELETE FROM anh_danh_muc WHERE danh_muc_id=?", (id_cu,))
        for a, _ in rows:
            _sap_xep(c, a)
        return len(rows)


# ============================================================ ẢNH — file ở KHO: anh/<thư mục danh mục>/<tên file>
KHO = None                                   # app.py / tho.py gán: kho_luu.KhoMay(...) hoặc kho_luu.KhoDrive(...)
CHUA_PL = "Chưa phân loại"
DUOI_ANH = (".png", ".jpg", ".jpeg", ".webp")
_KY_TU_CAM = re.compile(r'[\\/:*?"<>|]+')


def ten_thu_muc(dm):
    return (_KY_TU_CAM.sub("_", dm).strip(" .") or CHUA_PL) if dm else CHUA_PL


def rel_anh(ten_file, c=None):
    """Đường dẫn tương đối trong kho của 1 ảnh: <gốc>/<thư mục>/<tên> — gốc 'anh' (phôi) hoặc 'anh_tao/<tài khoản>' (ảnh AI)."""
    def _tm(c):
        r = c.execute("SELECT goc, thu_muc FROM anh WHERE ten_file=?", (ten_file,)).fetchone()
        return (r[0] or "anh", r[1]) if r else ("anh", "")
    if c is None:
        with Phien() as c2:
            goc, tm = _tm(c2)
    else:
        goc, tm = _tm(c)
    return "/".join(x for x in (goc, tm, ten_file) if x)


def thu_muc_tk(ten_dang_nhap):
    """Tên thư mục con của 1 tài khoản trong các thư mục kết quả (anh_tao/, video/, xu_huong/, mau_video/)."""
    return ten_thu_muc(ten_dang_nhap or "") if ten_dang_nhap else "chung"


def them_anh(c, ten_file, nguoi=None, nguon=None, tao_luc=None, thu_muc="", goc="anh"):
    nguon = nguon or ("ai" if ten_file.startswith("AI_") else "that")
    c.execute("INSERT INTO anh(ten_file, nguon, tao_luc, nguoi_tao, thu_muc, goc) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
              (ten_file, nguon, tao_luc or bay_gio(), nguoi, thu_muc, goc or "anh"))
    return c.execute("SELECT id FROM anh WHERE ten_file=?", (ten_file,)).fetchone()[0]


def _gan_dm_anh(c, anh_id, dm_id):
    c.execute("INSERT INTO anh_danh_muc(anh_id, danh_muc_id, luc) VALUES(?,?,?) ON CONFLICT DO NOTHING", (anh_id, dm_id, time.time()))


def _sap_xep(c, anh_id):
    """Chuyển file ảnh vào thư mục của danh mục gán đầu tiên; không có danh mục -> 'Chưa phân loại'."""
    r = c.execute("SELECT ten_file, thu_muc, goc FROM anh WHERE id=?", (anh_id,)).fetchone()
    d = c.execute("SELECT d.ten FROM anh_danh_muc ad JOIN danh_muc d ON d.id=ad.danh_muc_id WHERE ad.anh_id=? ORDER BY ad.luc, ad.danh_muc_id LIMIT 1",
                  (anh_id,)).fetchone()
    moi = ten_thu_muc(d[0] if d else None)
    if r["thu_muc"] == moi:
        return
    goc = r["goc"] or "anh"                              # ảnh AI chuyển trong gốc của nó (anh_tao/<tài khoản>/...)
    cu_rel = "/".join(x for x in (goc, r["thu_muc"], r["ten_file"]) if x)
    if KHO is not None and KHO.ton_tai(cu_rel):
        KHO.chuyen(cu_rel, f"{goc}/{moi}/{r['ten_file']}")
    c.execute("UPDATE anh SET thu_muc=? WHERE id=?", (moi, anh_id))


def dong_bo_anh():
    """Ảnh chép thẳng vào thư mục kho (Drive) -> tự ghi vào CSDL (thư mục con = danh mục); ảnh bị xoá / chuyển -> cập nhật theo.
    Kho không truy cập được -> không xoá gì (tránh mất dữ liệu khi Google Drive chưa chạy)."""
    kho = KHO.quet_anh() if KHO is not None else None
    if kho is None:
        return False
    with Phien() as c:
        da = {r["ten_file"]: (r["id"], r["thu_muc"], r["goc"] or "anh") for r in c.execute("SELECT id, ten_file, thu_muc, goc FROM anh")}
        for f, (goc, tm, luc) in kho.items():
            if f not in da:
                aid = them_anh(c, f, thu_muc=tm, tao_luc=luc, goc=goc)
                if tm and tm != CHUA_PL:
                    for d in _dm_ids(c, [tm]):
                        _gan_dm_anh(c, aid, d)
            elif (da[f][1], da[f][2]) != (tm, goc):    # chuyển thư mục trên Drive -> đổi danh mục chính theo
                aid = da[f][0]
                c.execute("UPDATE anh SET thu_muc=?, goc=? WHERE id=?", (tm, goc, aid))
                if tm and tm != CHUA_PL:
                    for d in _dm_ids(c, [tm]):
                        c.execute("DELETE FROM anh_danh_muc WHERE anh_id=? AND danh_muc_id=?", (aid, d))
                        c.execute("INSERT INTO anh_danh_muc(anh_id, danh_muc_id, luc) VALUES(?,?,?)", (aid, d, -time.time()))
        # ảnh không còn trên kho -> bỏ khỏi CSDL; trừ ảnh vừa tạo < 15 phút (máy thợ ghi vào G:, Drive chưa kịp đồng bộ lên mây)
        moc = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 900))
        for f in set(da) - set(kho):
            c.execute("DELETE FROM anh WHERE ten_file=? AND tao_luc < ?", (f, moc))
    return True


def ghi_anh_tao(ten, thu_muc, danh_muc, gan_vao_mau=None, nguoi=None, goc="anh"):
    """Máy thợ báo: đã tạo ảnh AI <ten> trong <goc>/<thu_muc>/ -> ghi CSDL, gán danh mục, gắn vào prompt (không chuyển file)."""
    with Phien() as c:
        aid = them_anh(c, ten, nguoi=nguoi, nguon="ai", thu_muc=thu_muc, goc=goc)
        c.execute("UPDATE anh SET thu_muc=?, goc=?, tao_luc=? WHERE id=?", (thu_muc, goc or "anh", bay_gio(), aid))
        for d in _dm_ids(c, danh_muc):
            _gan_dm_anh(c, aid, d)
    for pid in gan_vao_mau or []:
        gan_anh_prompt(pid, ten)


def ds_anh():
    with Phien() as c:
        rows = c.execute("""SELECT a.id, a.ten_file, a.nguon, a.tao_luc, a.thu_muc, a.goc, a.nguoi_tao, n.ho_ten AS nguoi
                            FROM anh a LEFT JOIN nguoi_dung n ON n.id=a.nguoi_tao ORDER BY a.tao_luc DESC, a.id DESC""").fetchall()
        dm = {}
        for r in c.execute("SELECT ad.anh_id, d.ten FROM anh_danh_muc ad JOIN danh_muc d ON d.id=ad.danh_muc_id"):
            dm.setdefault(r[0], []).append(r[1])
    return [{"ten": r["ten_file"], "ai": r["nguon"] == "ai", "tao_luc": r["tao_luc"], "nguoi": r["nguoi"], "thu_muc": r["thu_muc"],
             "goc": r["goc"] or "anh", "nguoi_tao": r["nguoi_tao"], "danh_muc": sorted(dm.get(r["id"], []), key=str.lower)} for r in rows]


def dat_dm_anh(ten_ds, dm, che_do="them"):
    with Phien() as c:
        dm_ids = _dm_ids(c, dm)
        for t in ten_ds:
            r = c.execute("SELECT id FROM anh WHERE ten_file=?", (t,)).fetchone()
            if not r:
                continue
            if che_do == "dat":
                c.execute("DELETE FROM anh_danh_muc WHERE anh_id=?", (r[0],))
            for d in dm_ids:
                if che_do == "bo":
                    c.execute("DELETE FROM anh_danh_muc WHERE anh_id=? AND danh_muc_id=?", (r[0], d))
                else:
                    _gan_dm_anh(c, r[0], d)
            _sap_xep(c, r[0])


def sap_xep_tat_ca():
    with Phien() as c:
        for r in c.execute("SELECT id FROM anh").fetchall():
            _sap_xep(c, r[0])


def xoa_anh(ten_file):
    with Phien() as c:
        c.execute("DELETE FROM anh WHERE ten_file=?", (ten_file,))


def dm_cua_anh(ten_file):
    with Phien() as c:
        return [r[0] for r in c.execute("""SELECT d.ten FROM anh_danh_muc ad JOIN danh_muc d ON d.id=ad.danh_muc_id
                                           JOIN anh a ON a.id=ad.anh_id WHERE a.ten_file=? ORDER BY ad.luc""", (ten_file,))]


# ============================================================ THÙNG RÁC ẢNH / VIDEO
def ghi_rac(ten_rac, loai, goc, danh_muc=None, viec_id=None, nguoi=None):
    with Phien() as c:
        c.execute("""INSERT INTO rac(ten_rac, loai, goc, danh_muc, viec_id, xoa_luc, nguoi_xoa) VALUES(?,?,?,?,?,?,?)
                     ON CONFLICT(ten_rac) DO UPDATE SET loai=excluded.loai, goc=excluded.goc, danh_muc=excluded.danh_muc,
                     viec_id=excluded.viec_id, xoa_luc=excluded.xoa_luc, nguoi_xoa=excluded.nguoi_xoa""",
                  (ten_rac, loai, goc, json.dumps(danh_muc or [], ensure_ascii=False), viec_id, bay_gio(), nguoi))


def ds_rac():
    with Phien() as c:
        return {r["ten_rac"]: {"loai": r["loai"], "goc": r["goc"], "danh_muc": json.loads(r["danh_muc"] or "[]"),
                               "viec_id": r["viec_id"], "xoa_luc": r["xoa_luc"], "nguoi_xoa": r["nguoi_xoa"]}
                for r in c.execute("SELECT * FROM rac")}


def bo_rac(ten_rac):
    with Phien() as c:
        c.execute("DELETE FROM rac WHERE ten_rac=?", (ten_rac,))


# ============================================================ PROMPT
def _prompt_dict(c, r):
    dm = [x[0] for x in c.execute("SELECT d.ten FROM prompt_danh_muc pd JOIN danh_muc d ON d.id=pd.danh_muc_id WHERE pd.prompt_id=? ORDER BY lower(d.ten)", (r["id"],))]
    anh = [x[0] for x in c.execute("SELECT a.ten_file FROM prompt_anh pa JOIN anh a ON a.id=pa.anh_id WHERE pa.prompt_id=? ORDER BY pa.thu_tu", (r["id"],))]
    return {"id": str(r["id"]), "loai": r["loai"], "ten": r["ten"], "noi_dung": r["noi_dung"], "model": r["model"],
            "giong": json.loads(r["giong"]) if r["giong"] else None, "loi": r["loi"] or "", "danh_muc": dm, "anh": anh,
            "tao_luc": r["tao_luc"], "sua_luc": r["sua_luc"], "nguoi": r["nguoi"], "nguoi_tao": r["nguoi_tao"], "xoa_luc": r["xoa_luc"],
            "lien_ket": str(r["lien_ket"]) if "lien_ket" in r.keys() and r["lien_ket"] else None}


def ds_prompt(da_xoa=False):
    """Prompt đang dùng (mặc định) hoặc prompt trong thùng rác (da_xoa=True)."""
    dk = "p.xoa_luc <> ''" if da_xoa else "p.xoa_luc = ''"
    with Phien() as c:
        rows = c.execute(f"SELECT p.*, n.ho_ten AS nguoi FROM prompt p LEFT JOIN nguoi_dung n ON n.id=p.nguoi_tao WHERE {dk} "
                         f"ORDER BY {'p.xoa_luc' if da_xoa else 'p.sua_luc'} DESC, p.id DESC").fetchall()
        return [_prompt_dict(c, r) for r in rows]


def lay_prompt(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    with Phien() as c:
        r = c.execute("SELECT p.*, n.ho_ten AS nguoi FROM prompt p LEFT JOIN nguoi_dung n ON n.id=p.nguoi_tao WHERE p.id=?", (pid,)).fetchone()
        return _prompt_dict(c, r) if r else None


def luu_prompt(m, nguoi=None):
    """Thêm (không có id) hoặc sửa prompt. Trả id dạng chuỗi."""
    gi = json.dumps(m.get("giong"), ensure_ascii=False) if m.get("loai") == "video" and m.get("giong") else None
    model = m.get("model") if m["loai"] == "video" else None
    with Phien() as c:
        if m.get("id"):
            pid = int(m["id"])
            c.execute("UPDATE prompt SET loai=?, ten=?, noi_dung=?, model=?, giong=?, loi=?, sua_luc=? WHERE id=?",
                      (m["loai"], m["ten"].strip(), m["noi_dung"].strip(), model, gi, (m.get("loi") or "").strip(), bay_gio(), pid))
        else:
            pid = c.execute("INSERT INTO prompt(loai, ten, noi_dung, model, giong, loi, tao_luc, sua_luc, nguoi_tao) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id",
                            (m["loai"], m["ten"].strip(), m["noi_dung"].strip(), model, gi, (m.get("loi") or "").strip(),
                             m.get("tao_luc") or bay_gio(), bay_gio(), nguoi)).fetchone()[0]
        _id = lambda x: int(x) if str(x or "").isdigit() else None
        if m["loai"] == "video" and "lien_ket" in m:              # prompt video -> prompt ảnh đi kèm
            c.execute("UPDATE prompt SET lien_ket=? WHERE id=?", (_id(m.get("lien_ket")), pid))
        if m["loai"] == "anh" and "lien_video" in m:              # soạn từ phía prompt ảnh: gắn / gỡ prompt video đi kèm
            c.execute("UPDATE prompt SET lien_ket=NULL WHERE lien_ket=?", (pid,))
            if _id(m.get("lien_video")):
                c.execute("UPDATE prompt SET lien_ket=? WHERE id=? AND loai='video'", (pid, _id(m["lien_video"])))
        c.execute("DELETE FROM prompt_danh_muc WHERE prompt_id=?", (pid,))
        for d in _dm_ids(c, m.get("danh_muc")):
            c.execute("INSERT INTO prompt_danh_muc(prompt_id, danh_muc_id) VALUES(?,?) ON CONFLICT DO NOTHING", (pid, d))
        c.execute("DELETE FROM prompt_anh WHERE prompt_id=?", (pid,))
        for i, t in enumerate(m.get("anh") or []):
            r = c.execute("SELECT id FROM anh WHERE ten_file=?", (t,)).fetchone()
            if r:
                c.execute("INSERT INTO prompt_anh(prompt_id, anh_id, thu_tu) VALUES(?,?,?) ON CONFLICT DO NOTHING", (pid, r[0], i))
    return str(pid)


def gan_anh_prompt(pid, ten_file):
    with Phien() as c:
        a = c.execute("SELECT id FROM anh WHERE ten_file=?", (ten_file,)).fetchone()
        if a:
            n = c.execute("SELECT COALESCE(MAX(thu_tu), -1) + 1 FROM prompt_anh WHERE prompt_id=?", (int(pid),)).fetchone()[0]
            c.execute("INSERT INTO prompt_anh(prompt_id, anh_id, thu_tu) VALUES(?,?,?) ON CONFLICT DO NOTHING", (int(pid), a[0], n))


def xoa_prompt(pid):
    """Chuyển vào thùng rác (giữ trong CSDL — Neon trên Render / SQLite trên máy), khôi phục được."""
    with Phien() as c:
        c.execute("UPDATE prompt SET xoa_luc=? WHERE id=? AND xoa_luc=''", (time.strftime("%Y-%m-%d %H:%M:%S"), int(pid)))


def khoi_phuc_prompt(pid):
    with Phien() as c:
        c.execute("UPDATE prompt SET xoa_luc='' WHERE id=?", (int(pid),))


def xoa_han_prompt(pid):
    """Xoá vĩnh viễn — chỉ prompt đã nằm trong thùng rác."""
    with Phien() as c:
        c.execute("DELETE FROM prompt WHERE id=? AND xoa_luc<>''", (int(pid),))


# ============================================================ VIỆC
CHINH_VIEC = ("id", "loai", "trang_thai", "tao_luc", "tao_ts")


def _viec_dict(r):
    v = {**json.loads(r["tham_so"]), **json.loads(r["ket_qua"])}
    v.update({k: r[k] for k in CHINH_VIEC}); v["log"] = json.loads(r["log"])
    v["nguoi"] = r["nguoi"] if "nguoi" in r.keys() else None
    v["nguoi_tao"] = r["nguoi_tao"]
    v["xoa_luc"] = r["xoa_luc"] if "xoa_luc" in r.keys() else ""
    return v


def tao_viec(v, nguoi=None):
    tham = {k: x for k, x in v.items() if k not in CHINH_VIEC + ("log",)}
    with Phien() as c:
        c.execute("INSERT INTO viec(id, loai, trang_thai, tham_so, tao_luc, tao_ts, nguoi_tao) VALUES(?,?,?,?,?,?,?)",
                  (v["id"], v["loai"], v.get("trang_thai", "chờ"), json.dumps(tham, ensure_ascii=False), v["tao_luc"], v["tao_ts"], nguoi))


def lay_viec(vid):
    with Phien() as c:
        r = c.execute("SELECT v.*, n.ho_ten AS nguoi FROM viec v LEFT JOIN nguoi_dung n ON n.id=v.nguoi_tao WHERE v.id=?", (vid,)).fetchone()
        return _viec_dict(r) if r else None


def ds_viec(gioi_han=300, da_xoa=False):
    """Việc (kết quả) mới nhất; da_xoa=True: các việc trong Thùng rác."""
    dk = "v.xoa_luc <> ''" if da_xoa else "v.xoa_luc = ''"
    with Phien() as c:
        return [_viec_dict(r) for r in c.execute("SELECT v.*, n.ho_ten AS nguoi FROM viec v LEFT JOIN nguoi_dung n ON n.id=v.nguoi_tao "
                                                  f"WHERE {dk} ORDER BY v.tao_ts DESC LIMIT ?", (gioi_han,))]


def dat_xoa_viec(vid, xoa=True):
    with Phien() as c:
        c.execute("UPDATE viec SET xoa_luc=? WHERE id=?", (bay_gio() if xoa else "", vid))


def xoa_han_viec(vid):
    with Phien() as c:
        c.execute("DELETE FROM viec WHERE id=?", (vid,))


def _cua(uid):
    """Điều kiện SQL lọc việc của MÁY THỢ uid (= id chủ máy): việc của chủ máy + của các tài khoản dùng chung máy đó (uid=None: mọi máy)."""
    return ("", ()) if uid is None else (
        " AND (nguoi_tao=? OR nguoi_tao IN (SELECT id FROM nguoi_dung WHERE dung_may=? AND cong_chrome IS NULL"
        " AND EXISTS (SELECT 1 FROM nguoi_dung o WHERE o.id=? AND o.cho_dung_chung=1)))", (int(uid), int(uid), int(uid)))


def ban_do_may(ca_khi_tat=False):
    """{id tài khoản: id chủ máy thợ nó dùng} — máy riêng, hoặc dùng chung máy (đang bật, chủ máy đang cho dùng chung) của tài khoản khác.
    ca_khi_tat=True: tính cả khi chủ máy đang tạm tắt dùng chung (việc đã nằm trên máy đó)."""
    with Phien() as c:
        rs = [dict(r) for r in c.execute("SELECT id, cong_chrome, dung_may, kich_hoat, cho_dung_chung FROM nguoi_dung")]
    co = {r["id"] for r in rs if r["cong_chrome"] is not None and r["kich_hoat"] and (ca_khi_tat or r["cho_dung_chung"])}
    return {r["id"]: r["id"] if r["cong_chrome"] is not None else r["dung_may"] if r["dung_may"] in co else None for r in rs}


def may_cua(uid):
    return ban_do_may().get(int(uid)) if uid is not None else None


LOAI_VIDEO = ("video", "anh_video")


def chu_thay_duoc(u):
    """Tập id chủ dữ liệu mà tài khoản u được thấy (prompt, phân tích, ảnh AI, video / kết quả); None = thấy tất cả.
    Quản trị: tất cả. Người khác: của mình + (nếu bật dùng chung dữ liệu) của mọi tài khoản cũng bật.
    Dữ liệu không rõ người tạo (cũ / tài khoản đã xoá) = của quản trị viên đầu tiên."""
    if not u or u.get("vai_tro") == "quan_tri":
        return None
    ids = {u["id"]}
    with Phien() as c:
        if u.get("chung_du_lieu"):
            ids |= {r[0] for r in c.execute("SELECT id FROM nguoi_dung WHERE chung_du_lieu=1")}
        qt = c.execute("SELECT id FROM nguoi_dung WHERE vai_tro='quan_tri' ORDER BY id LIMIT 1").fetchone()
    if qt and qt[0] in ids:
        ids.add(None)
    return ids


def dau_ngay_vn():
    """Mốc 0 giờ hôm nay theo giờ Việt Nam (máy chủ Render chạy UTC)."""
    t = time.time() + 7 * 3600
    return t - t % 86400 - 7 * 3600


def so_video_hom_nay(uid):
    """Số việc tạo video của tài khoản từ 0 giờ hôm nay (giờ VN) — tính việc đang chờ / xếp hàng / đang làm / xong; việc lỗi / đã huỷ không tính."""
    with Phien() as c:
        return c.execute("SELECT COUNT(*) FROM viec WHERE nguoi_tao=? AND loai IN ('video', 'anh_video') AND trang_thai <> 'lỗi' AND tao_ts >= ?",
                         (int(uid), dau_ngay_vn())).fetchone()[0]


def viec_dang_lam(uid=None):
    """Việc chưa kết thúc (chờ / đã nhận / đang chạy...) cũ nhất của tài khoản uid (None: bất kỳ), hoặc None."""
    dk, ts = _cua(uid)
    with Phien() as c:
        r = c.execute("SELECT id, loai, trang_thai, tao_luc FROM viec WHERE trang_thai NOT IN ('xong', 'lỗi', 'xếp hàng')"
                      + dk + " ORDER BY tao_ts LIMIT 1", ts).fetchone()
        return dict(r) if r else None


def so_xep_hang(uid=None):
    dk, ts = _cua(uid)
    with Phien() as c:
        return c.execute("SELECT COUNT(*) FROM viec WHERE trang_thai='xếp hàng'" + dk, ts).fetchone()[0]


def sap_hang(ids):
    """Đổi thứ tự hàng chờ: gán lại tao_ts (máy thợ lấy theo tao_ts tăng dần) theo thứ tự ids."""
    with Phien() as c:
        ts = []
        for i in ids:
            r = c.execute("SELECT tao_ts FROM viec WHERE id=? AND trang_thai='xếp hàng'", (str(i),)).fetchone()
            if r:
                ts.append((str(i), r[0]))
        for (i, _), t in zip(ts, sorted(t for _, t in ts)):
            c.execute("UPDATE viec SET tao_ts=? WHERE id=? AND trang_thai='xếp hàng'", (t, i))


def day_hang(uid=None):
    """Máy thợ của tài khoản uid rảnh: việc 'xếp hàng' sớm nhất của tài khoản đó -> 'chờ' (nguyên tử). Có -> True."""
    dk, ts = _cua(uid)
    with Phien() as c:
        for r in c.execute("SELECT id FROM viec WHERE trang_thai='xếp hàng'" + dk + " ORDER BY tao_ts LIMIT 3", ts).fetchall():
            if c.execute("UPDATE viec SET trang_thai='chờ' WHERE id=? AND trang_thai='xếp hàng' RETURNING id", (r[0],)).fetchone():
                return True
    return False


def so_viec_cho(uid=None):
    dk, ts = _cua(uid)
    with Phien() as c:
        return c.execute("SELECT COUNT(*) FROM viec WHERE trang_thai IN ('chờ', 'xếp hàng')" + dk, ts).fetchone()[0]


def nhan_viec_cho(uid=None):
    """Máy thợ của tài khoản uid nhận việc 'chờ' cũ nhất của tài khoản đó (đổi trạng thái nguyên tử, không nhận trùng). Không có -> None."""
    dk, ts = _cua(uid)
    with Phien() as c:
        for r in c.execute("SELECT id FROM viec WHERE trang_thai='chờ'" + dk + " ORDER BY tao_ts LIMIT 5", ts).fetchall():
            if c.execute("UPDATE viec SET trang_thai='đã nhận' WHERE id=? AND trang_thai='chờ' RETURNING id", (r[0],)).fetchone():
                vid = r[0]; break
        else:
            return None
    return lay_viec(vid)


def sua_viec(vid, **kw):
    """Cập nhật trạng thái / kết quả / thêm 1 dòng nhật ký (them_log=...)."""
    with Phien() as c:
        r = c.execute("SELECT trang_thai, ket_qua, log FROM viec WHERE id=?", (vid,)).fetchone()
        if not r:
            return
        kq, log, tt = json.loads(r["ket_qua"]), json.loads(r["log"]), r["trang_thai"]
        if "them_log" in kw:
            log.append(kw.pop("them_log")); log = log[-400:]
        da_huy = tt == "lỗi" and str(kq.get("loi_chay", "")).startswith("đã huỷ")
        if "trang_thai" in kw:
            moi = kw.pop("trang_thai")
            if not da_huy:              # việc đã huỷ: máy thợ chạy nốt cũng không mở lại trạng thái (không khoá tạo việc mới)
                if moi in ("xong", "lỗi") and tt not in ("xong", "lỗi"):
                    kq["xong_ts"] = time.time()     # lúc xong: file vừa ghi có thể chưa đồng bộ lên Drive (giao diện chờ, không báo "đã dọn")
                tt = moi
        if da_huy:
            kw.pop("loi_chay", None)
        kq.update(kw)
        c.execute("UPDATE viec SET trang_thai=?, ket_qua=?, log=? WHERE id=?", (tt, json.dumps(kq, ensure_ascii=False), json.dumps(log, ensure_ascii=False), vid))


# ============================================================ XU HƯỚNG
def them_xu_huong(chu_de, thu_muc, viec_id=None, nguoi=None, tao_luc=None):
    with Phien() as c:
        c.execute("INSERT INTO xu_huong(chu_de, thu_muc, tao_luc, viec_id, nguoi_tao) VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING",
                  (chu_de, thu_muc, tao_luc or bay_gio(), viec_id, nguoi))


def xoa_xu_huong(thu_muc):
    """Gỡ 1 lần phân tích xu hướng khỏi CSDL. Trả mã việc đã tạo ra nó (để xoá luôn)."""
    with Phien() as c:
        r = c.execute("SELECT viec_id FROM xu_huong WHERE thu_muc=?", (thu_muc,)).fetchone()
        c.execute("DELETE FROM xu_huong WHERE thu_muc=?", (thu_muc,))
        return r[0] if r else None


def ds_xu_huong():
    with Phien() as c:
        return [dict(r) for r in c.execute("SELECT x.*, n.ho_ten AS nguoi FROM xu_huong x LEFT JOIN nguoi_dung n ON n.id=x.nguoi_tao ORDER BY x.tao_luc DESC")]


# ============================================================ TÀI KHOẢN
def so_nguoi_dung():
    with Phien() as c:
        return c.execute("SELECT COUNT(*) FROM nguoi_dung").fetchone()[0]


def lay_nguoi_dung(uid=None, ten=None):
    with Phien() as c:
        r = c.execute("SELECT * FROM nguoi_dung WHERE id=?", (uid,)).fetchone() if uid is not None else \
            c.execute("SELECT * FROM nguoi_dung WHERE lower(ten_dang_nhap)=lower(?)", (ten,)).fetchone()
        return dict(r) if r else None


def ds_nguoi_dung():
    with Phien() as c:
        return [{k: r[k] for k in ("id", "ten_dang_nhap", "ho_ten", "vai_tro", "kich_hoat", "tao_luc", "dang_nhap_cuoi", "cong_chrome", "dung_may", "gioi_han_video", "cho_dung_chung", "chung_du_lieu")}
                for r in c.execute("SELECT * FROM nguoi_dung ORDER BY vai_tro, lower(ten_dang_nhap)")]


def them_nguoi_dung(ten, ho_ten, mk_hash, vai_tro):
    with Phien() as c:
        return c.execute("INSERT INTO nguoi_dung(ten_dang_nhap, ho_ten, mat_khau_hash, vai_tro, tao_luc) VALUES(?,?,?,?,?) RETURNING id",
                         (ten, ho_ten, mk_hash, vai_tro, bay_gio())).fetchone()[0]


def sua_nguoi_dung(uid, **kw):
    cot = {k: v for k, v in kw.items() if k in ("ho_ten", "mat_khau_hash", "vai_tro", "kich_hoat", "dang_nhap_cuoi", "cong_chrome", "dung_may", "gioi_han_video", "cho_dung_chung", "chung_du_lieu")}
    if cot:
        with Phien() as c:
            c.execute(f"UPDATE nguoi_dung SET {', '.join(k + '=?' for k in cot)} WHERE id=?", (*cot.values(), uid))


CONG_DAU = 9333                                     # Chrome máy thợ: 9333, 9334, ... (mỗi tài khoản 1 cổng + 1 hồ sơ riêng)


def ds_may_tho():
    """Máy thợ đang bật: mỗi tài khoản đang hoạt động có cổng Chrome = 1 máy thợ (dung_chung = tên các tài khoản dùng chung máy này)."""
    with Phien() as c:
        chung = {}
        for r in c.execute("SELECT ho_ten, ten_dang_nhap, dung_may FROM nguoi_dung WHERE dung_may IS NOT NULL AND cong_chrome IS NULL AND kich_hoat=1 ORDER BY id"):
            chung.setdefault(r["dung_may"], []).append(r["ho_ten"] or r["ten_dang_nhap"])
        return [{"uid": r["id"], "ten_dang_nhap": r["ten_dang_nhap"], "ho_ten": r["ho_ten"], "cong": r["cong_chrome"],
                 "thu_muc": thu_muc_tk(r["ten_dang_nhap"]), "dung_chung": chung.get(r["id"], []), "cho_dung_chung": bool(r["cho_dung_chung"])}
                for r in c.execute("SELECT id, ten_dang_nhap, ho_ten, cong_chrome, cho_dung_chung FROM nguoi_dung WHERE cong_chrome IS NOT NULL AND kich_hoat=1 ORDER BY cong_chrome")]


def cong_trong():
    """Cổng Chrome kế tiếp chưa tài khoản nào dùng."""
    with Phien() as c:
        da = {r[0] for r in c.execute("SELECT cong_chrome FROM nguoi_dung WHERE cong_chrome IS NOT NULL")}
    p = CONG_DAU
    while p in da:
        p += 1
    return p


def xoa_nguoi_dung(uid):
    with Phien() as c:
        c.execute("DELETE FROM nguoi_dung WHERE id=?", (uid,))


def so_quan_tri_hoat_dong(tru=None):
    with Phien() as c:
        if tru is None:
            return c.execute("SELECT COUNT(*) FROM nguoi_dung WHERE vai_tro='quan_tri' AND kich_hoat=1").fetchone()[0]
        return c.execute("SELECT COUNT(*) FROM nguoi_dung WHERE vai_tro='quan_tri' AND kich_hoat=1 AND id<>?", (tru,)).fetchone()[0]


def ghi_dang_nhap(ten, uid, ok, dia_chi):
    with Phien() as c:
        c.execute("INSERT INTO nhat_ky_dang_nhap(ten_dang_nhap, nguoi_dung_id, thanh_cong, dia_chi, luc) VALUES(?,?,?,?,?)",
                  (ten, uid, 1 if ok else 0, dia_chi, bay_gio()))


def nhat_ky_dang_nhap(gioi_han=100):
    with Phien() as c:
        return [dict(r) for r in c.execute("SELECT * FROM nhat_ky_dang_nhap ORDER BY id DESC LIMIT ?", (gioi_han,))]


# ============================================================ CHUYỂN DỮ LIỆU FILE CŨ (chỉ dùng trên máy, chạy 1 lần)
def chuyen_tu_file(ANH, PROMPT, KQ, XH):
    if cau_hinh("da_chuyen_file"):
        return None
    bao = {"anh": 0, "prompt": 0, "viec": 0, "xu_huong": 0}
    dong_bo_anh()
    bao["anh"] = len(ds_anh())
    f_dm = os.path.join(ANH, "danh_muc.txt")
    if os.path.exists(f_dm):
        for line in open(f_dm, encoding="utf-8-sig"):
            if ":" in line and not line.lstrip().startswith("#"):
                t, v = line.split(":", 1)
                dat_dm_anh([t.strip()], tach_dm(v))
    for loai in ("anh", "video"):
        d = os.path.join(PROMPT, loai)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.lower().endswith(".txt"):
                continue
            nd = open(os.path.join(d, f), encoding="utf-8-sig").read().strip()
            m = {"loai": loai, "ten": f[:-4], "anh": [], "danh_muc": [], "loi": "", "model": None, "giong": None}
            while True:
                h = re.match(r"(MODEL|ANH|GIONG|LOI|DANH_MUC):[ \t]*(.*)(\r?\n|$)", nd)
                if not h:
                    break
                k, val = h.group(1), h.group(2).strip()
                if k == "MODEL":
                    m["model"] = val
                elif k == "ANH":
                    m["anh"] = [x.strip() for x in val.split("|") if x.strip()]
                elif k == "GIONG":
                    m["giong"] = {a.strip(): b.strip() for a, b in (p.split("=", 1) for p in val.split(";") if "=" in p)}
                elif k == "DANH_MUC":
                    m["danh_muc"] = tach_dm(val)
                else:
                    m["loi"] = val
                nd = nd[h.end():].lstrip()
            m["noi_dung"] = nd
            m["tao_luc"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(os.path.join(d, f))))
            luu_prompt(m); bao["prompt"] += 1
    for vid in sorted(os.listdir(KQ)) if os.path.isdir(KQ) else []:
        f = os.path.join(KQ, vid, "viec.json")
        if not os.path.exists(f):
            continue
        try:
            v = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        KQ_KHOA = ("anh_ra", "video_ra", "qa", "xu_huong", "loi_chay", "giay_chay", "bat_dau")
        tham = {k: x for k, x in v.items() if k not in CHINH_VIEC + ("log",) + KQ_KHOA}
        kq = {k: v[k] for k in KQ_KHOA if k in v}
        for k in ("mau_anh", "mau_video"):
            if isinstance(tham.get(k), str) and "/" in tham[k]:
                tham[k + "_ten"] = tham[k].split("/", 1)[1][:-4]; tham[k] = None
        with Phien() as c:
            c.execute("INSERT INTO viec(id, loai, trang_thai, tham_so, ket_qua, log, tao_luc, tao_ts) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                      (v["id"], v["loai"], v.get("trang_thai", "xong"), json.dumps(tham, ensure_ascii=False), json.dumps(kq, ensure_ascii=False),
                       json.dumps(v.get("log", []), ensure_ascii=False), v.get("tao_luc", ""), v.get("tao_ts", os.path.getmtime(f))))
        bao["viec"] += 1
    for cd in os.listdir(XH) if os.path.isdir(XH) else []:
        for lan in os.listdir(os.path.join(XH, cd)) if os.path.isdir(os.path.join(XH, cd)) else []:
            d = os.path.join(XH, cd, lan)
            if os.path.isdir(d):
                ten = open(os.path.join(d, "chu_de.txt"), encoding="utf-8").read().strip() if os.path.exists(os.path.join(d, "chu_de.txt")) else cd
                them_xu_huong(ten, f"{cd}/{lan}", tao_luc=lan.replace("_", " ")); bao["xu_huong"] += 1
    cau_hinh("da_chuyen_file", bay_gio())
    return bao


# ============================================================ KẾ HOẠCH NỘI DUNG (bảng cũ — giao diện đã bỏ, chỉ còn đọc tên cho việc cũ)
def ten_ke_hoach(kid):
    with Phien() as c:
        r = c.execute("SELECT ten FROM ke_hoach WHERE id=?", (int(kid),)).fetchone()
        return r[0] if r else None


# ============================================================ KINH NGHIỆM CỦA SHOP (tự học từ lịch sử việc)
# Kinh nghiệm nền đã kiểm chứng (chấm lời whisper 01/12/2026) — dùng ngay cả khi lịch sử còn ít
KN_NEN_DOC_SAI = {"linen": ("ly nần", "viết “li-nen”"), "sale": ("sell", "viết “xả giá” / “giảm giá”"),
                  "phom": ("phong", "viết “form” hoặc “kiểu dáng”")}
KN_NEN_LUU_Y = ["Model video nói ~4,5 chữ/giây; thời lượng dư thì LẶP câu cuối -> lời thoại vừa khít độ dài (10 giây ≈ 35-45 chữ)",
                "Số viết bằng chữ (4 màu -> bốn màu), từ tiếng Anh viết phiên âm (li-nen, sét)",
                "Không để chỉ dẫn thời lượng trong prompt mâu thuẫn với độ dài đã chọn (vd prompt ghi 12-15 giây nhưng tạo 10 giây)",
                "Kiểu tóc người mẫu có thể đổi giữa các đoạn — prompt video nên ghi rõ giữ nguyên kiểu tóc suốt video"]
_RX_SAI = re.compile(r"'([^']+)'\s*->\s*'([^']*)'")
_KN_NHO = [0, None]


def kinh_nghiem(gioi_han=400):
    """Tổng hợp từ lịch sử việc: video chấm lời tốt, từ hay bị đọc sai, lặp câu, lỗi hay gặp, chủ đề + ý tưởng đã gợi ý.
    Nhớ 5 phút (gọi mỗi lần gõ lời thoại)."""
    if _KN_NHO[1] is not None and time.time() - _KN_NHO[0] < 300:
        return _KN_NHO[1]
    ds = ds_viec(gioi_han)
    co_qa = [v for v in ds if isinstance(v.get("qa"), dict) and v["qa"].get("khop") is not None]
    tot = [v for v in co_qa if v["qa"].get("dat") and (v["qa"].get("khop") or 0) >= 95 and v.get("loi")]
    doc_sai, lap = {}, 0
    for v in co_qa:
        for x in v["qa"].get("sai") or []:
            if "chấp nhận" in x:
                continue
            if x.startswith("insert:"):
                lap += 1; continue
            m = _RX_SAI.search(x)
            if m and m.group(1).strip():
                k = m.group(1).strip().lower()
                d = doc_sai.setdefault(k, {"thanh": m.group(2).strip(), "lan": 0}); d["lan"] += 1
    loi = {}
    for v in ds:
        lc = str(v.get("loi_chay") or "")
        if v["trang_thai"] == "lỗi" and lc and not lc.startswith("đã huỷ"):
            k = re.sub(r"\s+", " ", lc)[:90]; loi[k] = loi.get(k, 0) + 1
    kq = {"so_video_cham": len(co_qa), "khop_tb": round(sum(v["qa"]["khop"] for v in co_qa) / len(co_qa)) if co_qa else None,
          "video_tot": [{"id": v["id"], "loi": v["loi"], "giay": v.get("giay"), "model": v.get("model"), "khop": v["qa"]["khop"]}
                        for v in tot[:6]],
          "doc_sai": dict(sorted(doc_sai.items(), key=lambda kv: -kv[1]["lan"])[:15]), "lap_cau": lap,
          "loi_hay_gap": dict(sorted(loi.items(), key=lambda kv: -kv[1])[:5]),
          "chu_de_gan_day": [x["chu_de"] for x in ds_xu_huong()][:8]}
    _KN_NHO[:] = [time.time(), kq]
    return kq


def canh_bao_doc_sai(loi):
    """Cảnh báo từ trong lời thoại từng bị model đọc sai (lịch sử + kinh nghiệm nền)."""
    t = (loi or "").lower(); kn = kinh_nghiem(); out = []
    gop = {k: (v["thanh"], f"đã gặp {v['lan']} lần") for k, v in kn["doc_sai"].items()}
    for k, (thanh, goi_y) in KN_NEN_DOC_SAI.items():
        gop.setdefault(k, (thanh, goi_y))
    for k, (thanh, ghi) in gop.items():
        if re.search(r"(?<![\wÀ-ỹ])" + re.escape(k) + r"(?![\wÀ-ỹ])", t):
            out.append(f"“{k}” từng bị đọc thành “{thanh}” ({ghi})")
    return out


def khoi_kinh_nghiem():
    """Khối chữ đưa vào yêu cầu gửi ChatGPT khi phân tích xu hướng."""
    kn = kinh_nghiem(); L = ["KINH NGHIỆM CỦA SHOP (từ các video đã làm — hãy tận dụng):"]
    if kn["so_video_cham"]:
        L.append(f"- Đã chấm lời {kn['so_video_cham']} video, khớp trung bình {kn['khop_tb']}%; {kn['lap_cau']} lần model nói lặp / thêm câu.")
    for v in kn["video_tot"]:
        L.append(f"- Video tốt (khớp {v['khop']}%, {v['giay']} giây" + (f", {v['model']}" if v.get("model") else "") + f"): lời thoại “{v['loi']}”")
    doc = {**{k: (v[0], v[1]) for k, v in KN_NEN_DOC_SAI.items()}, **{k: (v["thanh"], f"{v['lan']} lần") for k, v in kn["doc_sai"].items()}}
    if doc:
        L.append("- Từ model hay đọc sai (TRÁNH trong lời thoại, dùng cách viết khác): " +
                 "; ".join(f"“{k}” -> nghe thành “{a}” ({b})" for k, (a, b) in doc.items()))
    L += [f"- {x}" for x in KN_NEN_LUU_Y]
    for k, n in kn["loi_hay_gap"].items():
        L.append(f"- Lỗi đã gặp ({n} lần): {k}")
    if kn["chu_de_gan_day"]:
        L.append("- Chủ đề đã phân tích gần đây: " + "; ".join(kn["chu_de_gan_day"]))
    return "\n".join(L)


# ------------------------------------------------------------ tự dọn danh mục rỗng sau mọi thay đổi ảnh / prompt
def _kem_don_dm(f):
    def g(*a, **k):
        r = f(*a, **k)
        try:
            don_dm_trong()
        except Exception:
            pass
        return r
    g.__name__, g.__doc__ = f.__name__, f.__doc__
    return g


for _ten in ("dat_dm_anh", "xoa_anh", "luu_prompt", "xoa_han_prompt", "dong_bo_anh", "xoa_danh_muc", "ghi_anh_tao", "doi_ten_danh_muc"):
    globals()[_ten] = _kem_don_dm(globals()[_ten])
