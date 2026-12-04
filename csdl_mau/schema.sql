-- Cấu trúc CSDL SQLite bản local (tham khảo). Tạo thật: KHOI_TAO_DB.bat hoặc python 07_WEB\khoi_tao_db.py

CREATE TABLE anh (
  id         INTEGER PRIMARY KEY,
  ten_file   TEXT NOT NULL UNIQUE,
  nguon      TEXT NOT NULL DEFAULT 'that' CHECK (nguon IN ('that', 'ai')),
  tao_luc    TEXT NOT NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  thu_muc    TEXT NOT NULL DEFAULT '',         
  goc        TEXT NOT NULL DEFAULT 'anh'       
);

CREATE TABLE anh_danh_muc (
  anh_id       INTEGER NOT NULL REFERENCES anh(id) ON DELETE CASCADE,
  danh_muc_id  INTEGER NOT NULL REFERENCES danh_muc(id) ON DELETE CASCADE,
  luc          REAL NOT NULL DEFAULT 0,      
  PRIMARY KEY (anh_id, danh_muc_id)
);

CREATE TABLE cau_hinh (khoa TEXT PRIMARY KEY, gia_tri TEXT);

CREATE TABLE danh_muc (
  id   INTEGER PRIMARY KEY,
  ten  TEXT NOT NULL UNIQUE
);

CREATE TABLE ke_hoach (   
  id         INTEGER PRIMARY KEY,
  loai       TEXT NOT NULL DEFAULT 'video',   
  ten        TEXT NOT NULL,
  chu_de     TEXT NOT NULL DEFAULT '',
  xu_huong   TEXT NOT NULL DEFAULT '',        
  y          TEXT NOT NULL DEFAULT '{}',      
  anh        TEXT NOT NULL DEFAULT '[]',      
  da_dang    INTEGER NOT NULL DEFAULT 0,
  hieu_qua   TEXT NOT NULL DEFAULT '{}',      
  hang_doi   TEXT NOT NULL DEFAULT '',        
  nguoi_xep  INTEGER,
  tao_luc    TEXT NOT NULL,
  sua_luc    TEXT NOT NULL DEFAULT '',
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc    TEXT NOT NULL DEFAULT ''
);

CREATE TABLE nguoi_dung (
  id              INTEGER PRIMARY KEY,
  ten_dang_nhap   TEXT NOT NULL UNIQUE,
  ho_ten          TEXT NOT NULL DEFAULT '',
  mat_khau_hash   TEXT NOT NULL,
  vai_tro         TEXT NOT NULL DEFAULT 'nhan_vien' CHECK (vai_tro IN ('quan_tri', 'nhan_vien')),
  kich_hoat       INTEGER NOT NULL DEFAULT 1,
  tao_luc         TEXT NOT NULL,
  dang_nhap_cuoi  TEXT
, cong_chrome INTEGER, dung_may INTEGER, cho_dung_chung INTEGER NOT NULL DEFAULT 1, chung_du_lieu INTEGER NOT NULL DEFAULT 0, gioi_han_video INTEGER);

CREATE TABLE nhat_ky_dang_nhap (
  id             INTEGER PRIMARY KEY,
  ten_dang_nhap  TEXT NOT NULL,
  nguoi_dung_id  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  thanh_cong     INTEGER NOT NULL,
  dia_chi        TEXT,
  luc            TEXT NOT NULL
);

CREATE TABLE prompt (
  id         INTEGER PRIMARY KEY,
  loai       TEXT NOT NULL CHECK (loai IN ('anh', 'video')),
  ten        TEXT NOT NULL,
  noi_dung   TEXT NOT NULL,
  model      TEXT,
  giong      TEXT,                 
  loi        TEXT NOT NULL DEFAULT '',
  lien_ket   INTEGER,              
  tao_luc    TEXT NOT NULL,
  sua_luc    TEXT NOT NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc    TEXT NOT NULL DEFAULT ''   
);

CREATE TABLE prompt_anh (
  prompt_id  INTEGER NOT NULL REFERENCES prompt(id) ON DELETE CASCADE,
  anh_id     INTEGER NOT NULL REFERENCES anh(id) ON DELETE CASCADE,
  thu_tu     INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (prompt_id, anh_id)
);

CREATE TABLE prompt_danh_muc (
  prompt_id    INTEGER NOT NULL REFERENCES prompt(id) ON DELETE CASCADE,
  danh_muc_id  INTEGER NOT NULL REFERENCES danh_muc(id) ON DELETE CASCADE,
  PRIMARY KEY (prompt_id, danh_muc_id)
);

CREATE TABLE rac (     
  ten_rac    TEXT PRIMARY KEY,       
  loai       TEXT NOT NULL,          
  goc        TEXT NOT NULL,          
  danh_muc   TEXT NOT NULL DEFAULT '[]',
  viec_id    TEXT,
  xoa_luc    TEXT NOT NULL,
  nguoi_xoa  TEXT
);

CREATE TABLE viec (
  id          TEXT PRIMARY KEY,
  loai        TEXT NOT NULL CHECK (loai IN ('anh', 'video', 'anh_video', 'xu_huong', 'hoc_hoi', 'mau_video')),
  trang_thai  TEXT NOT NULL,
  tham_so     TEXT NOT NULL,       
  ket_qua     TEXT NOT NULL DEFAULT '{}',   
  log         TEXT NOT NULL DEFAULT '[]',   
  tao_luc     TEXT NOT NULL,
  tao_ts      REAL NOT NULL,
  nguoi_tao   INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL,
  xoa_luc     TEXT NOT NULL DEFAULT ''   
);

CREATE TABLE xu_huong (
  id         INTEGER PRIMARY KEY,
  chu_de     TEXT NOT NULL,
  thu_muc    TEXT NOT NULL UNIQUE,  
  tao_luc    TEXT NOT NULL,
  viec_id    TEXT REFERENCES viec(id) ON DELETE SET NULL,
  nguoi_tao  INTEGER REFERENCES nguoi_dung(id) ON DELETE SET NULL
);

CREATE INDEX ix_viec_ts ON viec(tao_ts);

CREATE UNIQUE INDEX ux_danh_muc_ten ON danh_muc (lower(ten));

CREATE UNIQUE INDEX ux_nguoi_dung_ten ON nguoi_dung (lower(ten_dang_nhap));

