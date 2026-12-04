"""Kiểm tra lời thoại trước khi tạo (miễn phí): từ ngoại cần viết phiên âm. Dùng trong 07_WEB/app.py."""
import re

# từ mượn hay gặp trong thời trang -> cách viết để model đọc đúng
PHIEN_AM = {"linen": "li-nen", "set": "sét", "size": "sai", "sale": "seo", "ok": "ô kê", "online": "on-lai",
            "shop": "sốp", "freeship": "phri-síp", "freesize": "phri-sai", "basic": "bê-sích", "vintage": "vin-tịch",
            "style": "xờ-tai", "trend": "tren", "hot": "hót", "livestream": "lai-xờ-trim", "voucher": "vao-chơ"}
VN = set("aăâbcdđeêghiklmnoôơpqrstuưvxyáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")


AM_TIET = re.compile(r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(ch|ng|nh|[cmnpt])?")


def tu_ngoai(cau):
    """Từ có vẻ không phải tiếng Việt: có trong PHIEN_AM, hoặc viết không dấu mà không khớp cấu trúc 1 âm tiết tiếng Việt
    (vd 'linen', 'style'). Từ có dấu tiếng Việt hoặc dạng phiên âm có gạch nối (li-nen) được coi là tiếng Việt."""
    out = []
    for w in re.findall(r"[A-Za-zÀ-ỹđĐ]+(?:-[A-Za-zÀ-ỹđĐ]+)*", cau):
        lw = w.lower()
        if lw in PHIEN_AM:
            out.append((w, PHIEN_AM[lw])); continue
        if "-" in lw or not lw.isascii():
            continue
        if not AM_TIET.fullmatch(lw):
            out.append((w, "?"))
    return out
