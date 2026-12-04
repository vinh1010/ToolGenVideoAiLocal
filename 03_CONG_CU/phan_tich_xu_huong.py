#!/usr/bin/env python3
r"""
PHÂN TÍCH XU HƯỚNG thời trang theo thị trường (MIỄN PHÍ: YouTube qua yt-dlp + Google Trends qua pytrends).
  - Tìm Shorts theo từ khóa, xếp hạng theo LƯỢT XEM/NGÀY và ĐỘ VƯỢT TRỘI so với trung vị kênh (cách của skill yt-viral)
  - Từ khóa / hashtag / kiểu mở đầu tiêu đề hay dùng ở video thắng; độ dài video thắng
  - Màu sắc nổi bật trong khung hình các video thắng + lưới khung hình để xem kiểu dáng, bối cảnh, cách quay
  - Google Trends Việt Nam: mức quan tâm 12 tháng + truy vấn đang tăng
Chạy:
  python 03_CONG_CU\phan_tich_xu_huong.py                                 (từ khóa mặc định: thời trang trung niên mùa hè)
  python 03_CONG_CU\phan_tich_xu_huong.py --tu-khoa "set linen trung niên" "đầm suông trung niên" --so 40 --top 12
Ra: Google Drive XuongVideo\phan_tich\xu_huong\<ngày>\bao_cao.md (+ du_lieu.json, khung\*.jpg) -> Claude đọc và đề xuất ý tưởng video.
TikTok / Facebook không cho đọc danh sách khi chưa đăng nhập: dán từng link vào phan_tich_mau.py.
"""
import argparse, collections, datetime as dt, json, os, re, statistics, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TU_KHOA = ["set linen trung niên", "đầm trung niên mùa hè", "thời trang trung niên", "đồ bộ trung niên",
           "đầm linen nữ", "thời trang u50", "áo kiểu trung niên"]
STOP = set("và của cho các là có một những này với mà thì được không đã đang sẽ cũng rất lắm nhé nha ạ ơi shop bộ mẫu mới "
           "giá rẻ đẹp".split())
MAU = {"trắng": (240, 240, 236), "kem / be": (226, 210, 184), "đen": (25, 25, 28), "xám": (128, 128, 128),
       "xanh than": (32, 45, 80), "xanh dương": (60, 120, 200), "xanh lá": (80, 150, 80), "xanh rêu": (90, 105, 70),
       "tím": (150, 120, 180), "hồng": (230, 150, 170), "đỏ": (190, 40, 50), "cam": (225, 130, 60),
       "vàng": (230, 200, 80), "nâu": (120, 80, 55)}


def ydl(opts):
    import yt_dlp
    return yt_dlp.YoutubeDL(dict(quiet=True, no_warnings=True, skip_download=True, **opts))


def tim(kw, n):
    with ydl({"extract_flat": True}) as y:
        r = y.extract_info(f"ytsearch{n}:{kw} shorts", download=False)
    return [e for e in r.get("entries", []) if e and (e.get("duration") or 999) <= 90]


LIEN_QUAN = re.compile(r"trung niên|u40|u50|u60|linen|đũi|đầm|váy|nữ|quý bà|mẹ|set bộ|đồ bộ|áo kiểu|sơ mi nữ|công sở", re.I)
LOAI = re.compile(r"(?<!việt )\bnam\b|bé trai|trẻ em|\bmen\b", re.I)


def lien_quan(title):
    """Chỉ giữ video thời trang NỮ trung niên (YouTube trả kết quả rất rộng)."""
    t = title or ""
    return bool(LIEN_QUAN.search(t)) and not LOAI.search(t)


def chi_tiet(vid):
    with ydl({}) as y:
        return y.extract_info(f"https://www.youtube.com/shorts/{vid}", download=False)


def trung_vi_kenh(cid):
    try:
        with ydl({"extract_flat": True, "playlistend": 30}) as y:
            r = y.extract_info(f"https://www.youtube.com/channel/{cid}/shorts", download=False)
        v = [e.get("view_count") for e in r.get("entries", []) if e and e.get("view_count")]
        return statistics.median(v) if len(v) >= 3 else None
    except Exception:
        return None


def ten_mau(rgb):
    return min(MAU, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, MAU[k])))


def mau_chu_dao(mp4):
    """Màu nổi bật vùng giữa khung (nơi thường là trang phục) — k-means đơn giản trên điểm ảnh mẫu."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp4, "-vf", "fps=1,crop=iw*0.5:ih*0.5:iw*0.25:ih*0.35,scale=48:48",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.float32)
    if len(x) < 50:
        return []
    rng = np.random.default_rng(0); c = x[rng.choice(len(x), 5, replace=False)]
    for _ in range(12):
        lab = ((x[:, None] - c[None]) ** 2).sum(-1).argmin(1)
        c = np.array([x[lab == k].mean(0) if (lab == k).any() else c[k] for k in range(5)])
    cnt = np.bincount(lab, minlength=5) / len(lab)
    out = collections.Counter()
    for k in range(5):
        out[ten_mau(c[k])] += cnt[k]
    return [(m, round(p * 100)) for m, p in out.most_common(3)]


def google_trends(kws):
    import time
    for lan in range(3):
        r = _google_trends(kws)
        if "loi" not in r or "429" not in r["loi"]:
            return r
        print(f"  Google Trends bận (429), chờ {30 * (lan + 1)}s rồi thử lại...", flush=True)
        time.sleep(30 * (lan + 1))
    return r


def _google_trends(kws):
    try:
        from pytrends.request import TrendReq
        pt = TrendReq(hl="vi-VN", tz=420, timeout=(10, 30))
        kws = kws[:5]
        pt.build_payload(kws, timeframe="today 12-m", geo="VN")
        iot = pt.interest_over_time()
        res = {"trung_binh": {}, "3_thang_gan": {}, "tang": {}}
        for k in kws:
            if k in iot:
                res["trung_binh"][k] = round(float(iot[k].mean()), 1)
                res["3_thang_gan"][k] = round(float(iot[k].tail(13).mean()), 1)
        rq = pt.related_queries()
        for k in kws:
            r = (rq.get(k) or {}).get("rising")
            if r is not None and len(r):
                res["tang"][k] = [(q, str(v)) for q, v in zip(r["query"][:8], r["value"][:8])]
        return res
    except Exception as e:
        return {"loi": f"Google Trends không trả dữ liệu ({type(e).__name__}: {str(e)[:120]}). Thử lại sau vài phút."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tu-khoa", nargs="+", default=TU_KHOA); ap.add_argument("--so", type=int, default=40)
    ap.add_argument("--top", type=int, default=12); ap.add_argument("--khung", type=int, default=6, help="số video thắng tải về xem hình")
    ap.add_argument("--out", default=None, help="thư mục ra (mặc định Google Drive XuongVideo/phan_tich/xu_huong/<ngày>)")
    ap.add_argument("--loc", default=None, help="regex từ liên quan (thay bộ lọc trung niên mặc định), vd 'tết|áo dài|đầm'")
    a = ap.parse_args()
    global LIEN_QUAN
    if a.loc:
        LIEN_QUAN = re.compile(a.loc, re.I)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from kho import kho
    out = a.out or kho("phan_tich", "xu_huong", dt.date.today().isoformat()); os.makedirs(os.path.join(out, "khung"), exist_ok=True)
    print("1/5 tìm Shorts theo từ khóa...", flush=True)
    pool = {}
    for kw in a.tu_khoa:
        try:
            for e in tim(kw, a.so):
                if lien_quan(e.get("title")):
                    pool.setdefault(e["id"], dict(e, tu_khoa=kw))
        except Exception as ex:
            print("  lỗi tìm", kw, ex)
    cand = sorted(pool.values(), key=lambda e: e.get("view_count") or 0, reverse=True)[: a.top * 3]
    print(f"2/5 lấy chi tiết {len(cand)} video (ngày đăng, hashtag)...", flush=True)
    vids, today = [], dt.date.today()
    for e in cand:
        try:
            d = chi_tiet(e["id"])
        except Exception:
            continue
        up = d.get("upload_date")
        days = max(1, (today - dt.datetime.strptime(up, "%Y%m%d").date()).days) if up else None
        vids.append({"id": e["id"], "tieu_de": d.get("title"), "kenh": d.get("channel"), "kenh_id": d.get("channel_id"),
                     "luot_xem": d.get("view_count") or 0, "thich": d.get("like_count"), "binh_luan": d.get("comment_count"),
                     "giay": d.get("duration"), "ngay_dang": up, "so_ngay": days, "xem_ngay": round((d.get("view_count") or 0) / days) if days else None,
                     "hashtag": sorted(set(re.findall(r"#\w+", (d.get("description") or "") + " " + (d.get("title") or "")))),
                     "tags": d.get("tags") or [], "tu_khoa": e["tu_khoa"], "url": f"https://www.youtube.com/shorts/{e['id']}"})
    print("3/5 tính độ vượt trội so với kênh...", flush=True)
    med = {}
    for cid in {v["kenh_id"] for v in vids if v["kenh_id"]}:
        med[cid] = trung_vi_kenh(cid)
    for v in vids:
        m = med.get(v["kenh_id"]); v["vuot_troi"] = round(v["luot_xem"] / m, 1) if m else None
    gan = [v for v in vids if v["so_ngay"] and v["so_ngay"] <= 365]
    if len(gan) < a.top // 2:
        gan = [v for v in vids if v["so_ngay"] and v["so_ngay"] <= 730]
    top = sorted(gan or vids, key=lambda v: (v["vuot_troi"] or 0, v["xem_ngay"] or 0), reverse=True)[: a.top]
    print(f"4/5 tải {min(a.khung, len(top))} video thắng để xem hình + màu...", flush=True)
    for v in top[: a.khung]:
        mp4 = os.path.join(out, "khung", v["id"] + ".mp4")
        subprocess.run([sys.executable, "-m", "yt_dlp", "-q", "--js-runtimes", "node", "-f",
                        "bv*[ext=mp4][height<=720]/b[ext=mp4][height<=720]/bv*/b", "-o", mp4, v["url"]],
                       capture_output=True)
        if os.path.exists(mp4):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-vf", "fps=1,scale=160:-1,tile=8x1", "-frames:v", "1",
                            os.path.join(out, "khung", v["id"] + ".jpg")])
            v["mau"] = mau_chu_dao(mp4); os.remove(mp4)
    print("5/5 Google Trends Việt Nam...", flush=True)
    gt = google_trends(a.tu_khoa)
    # tổng hợp chữ
    tags = collections.Counter(h.lower() for v in top for h in v["hashtag"])
    words = collections.Counter()
    for v in top:
        ws = [w for w in re.findall(r"\w+", (v["tieu_de"] or "").lower()) if w not in STOP and not w.isdigit() and len(w) > 1]
        words.update(" ".join(p) for p in zip(ws, ws[1:]))
    mo_dau = [" ".join((v["tieu_de"] or "").split()[:4]) for v in top]
    mau = collections.Counter()
    for v in top:
        for m, p in v.get("mau", []):
            mau[m] += p
    dai = [v["giay"] for v in top if v["giay"]]
    json.dump({"video": vids, "top": top, "google_trends": gt}, open(os.path.join(out, "du_lieu.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = [f"# Xu hướng thời trang — {today.isoformat()}", "", f"Từ khóa: {', '.join(a.tu_khoa)}", f"Shorts tìm được: {len(pool)} · phân tích chi tiết: {len(vids)} · trong 12 tháng: {len(gan)}", "",
         "## Video thắng (xếp theo độ vượt trội so với trung vị kênh, rồi lượt xem/ngày)", "",
         "| # | Tiêu đề | Kênh | Xem | Xem/ngày | Vượt trội | Giây | Màu nổi bật | Link |", "|---|---|---|---|---|---|---|---|---|"]
    for i, v in enumerate(top, 1):
        L.append(f"| {i} | {(v['tieu_de'] or '')[:70]} | {v['kenh']} | {v['luot_xem']:,} | {v['xem_ngay'] or '-'} | "
                 f"{str(v['vuot_troi']) + 'x' if v['vuot_troi'] else '-'} | {v['giay']} | {', '.join(f'{m} {p}%' for m, p in v.get('mau', []))} | {v['url']} |")
    if not top:
        L.append("| - | (không tìm thấy video phù hợp — thử từ khóa khác) | | | | | | | |")
    L += ["", f"**Độ dài video thắng:** trung vị {statistics.median(dai):.0f}s (từ {min(dai)}s đến {max(dai)}s)" if dai else "",
          "", "## Hashtag hay dùng ở video thắng", ", ".join(f"{h} ({n})" for h, n in tags.most_common(15)) or "(ít hashtag)",
          "", "## Cụm từ trong tiêu đề video thắng", ", ".join(f"{w} ({n})" for w, n in words.most_common(15)),
          "", "## Kiểu mở đầu tiêu đề", *[f"- {m}…" for m in mo_dau],
          "", "## Màu nổi bật trong khung hình (cộng dồn các video thắng)", ", ".join(f"{m} {p}" for m, p in mau.most_common(8)) or "(chưa tải được video)",
          "", "Lưới khung hình từng video: `khung/<id>.jpg` (kiểu dáng, bối cảnh, cách quay, người mẫu).",
          "", "## Google Trends Việt Nam (12 tháng, thang 0-100 so với nhau)"]
    if "loi" in gt:
        L.append(gt["loi"])
    else:
        L.append("| Từ khóa | TB 12 tháng | TB 3 tháng gần |"); L.append("|---|---|---|")
        L += [f"| {k} | {gt['trung_binh'].get(k)} | {gt['3_thang_gan'].get(k)} |" for k in gt["trung_binh"]]
        for k, qs in gt["tang"].items():
            L.append(f"- **Đang tăng quanh '{k}':** " + ", ".join(f"{q} ({v})" for q, v in qs))
    L += ["", "## Ghi chú", "- Dữ liệu YouTube Shorts công khai; TikTok/Facebook cần dán từng link vào phan_tich_mau.py.",
          "- 'Vượt trội' = lượt xem ÷ trung vị 30 Shorts gần nhất của chính kênh đó (>3x = nội dung thắng thật, không phải nhờ kênh to)."]
    open(os.path.join(out, "bao_cao.md"), "w", encoding="utf-8").write("\n".join(L))
    print("Xong:", os.path.join(out, "bao_cao.md"))


if __name__ == "__main__":
    main()
