# Xưởng video bán hàng — bản local

Tạo video bán hàng thời trang dọc 9:16 chạy hoàn toàn trên máy: **ChatGPT** tạo ảnh người mẫu mặc đúng phôi → **Google Flow** (Omni 1.2 / Veo 3.1) tạo video nhân vật nói tiếng Việt → **whisper** chấm lời thoại.

- Không cần đăng nhập web, CSDL **SQLite** + ảnh / video nằm trong thư mục `du_lieu\` của project.
- Bấm **Xoá** trên web = xoá hẳn khỏi ổ (không thùng rác, không sao lưu).
- Chrome điều khiển riêng cổng **9340**, web ở **http://127.0.0.1:5010**.

## Cấu hình máy

| | Tối thiểu (chạy được) | Khuyên dùng (ổn định) |
|---|---|---|
| Hệ điều hành | Windows 10 64-bit | Windows 11 64-bit |
| CPU | 4 nhân (Core i5 đời 8 / Ryzen 5 2xxx) | 6 nhân trở lên (i5 đời 12 / Ryzen 5 5xxx) |
| RAM | 8 GB | **16 GB** |
| Ổ cứng | SSD, trống 15 GB | SSD, trống ≥ 50 GB |
| Mạng | 10 Mbps, ổn định | ≥ 30 Mbps |
| Card đồ hoạ | Không cần | Không cần |

- **RAM**: Chrome mở Flow + ChatGPT tốn khoảng 2–3 GB, whisper chấm lời tốn khoảng 2 GB trong lúc chấm. Máy 8 GB nên tắt bớt phần mềm khác khi tạo video.
- **CPU**: whisper chạy bằng CPU. Mỗi video 10 giây chấm mất khoảng 30–60 giây (6 nhân) đến 2–3 phút (4 nhân đời cũ).
- **Ổ cứng**: phần mềm + môi trường whisper khoảng 3 GB, mô hình whisper khoảng 1,5 GB (tự tải ở lần chấm đầu). Mỗi video khoảng 6–12 MB, mỗi ảnh khoảng 1–3 MB.
- **Mạng**: ảnh / video được tạo trên máy chủ Google / OpenAI nên máy yếu vẫn tạo được, nhưng mạng phải ổn định (một video Flow có thể chờ 3–15 phút).

## Cài đặt

### Bước 1: Cài phần mềm (một lần)
Mở **PowerShell**:

```powershell
winget install Python.Python.3.13
winget install Git.Git
winget install Gyan.FFmpeg
winget install Google.Chrome
```

Cài xong thì **đóng PowerShell rồi mở lại**.

- Chrome phải ở chỗ mặc định `C:\Program Files\Google\Chrome\` (`MO_CHROME_VEO.bat` gọi theo đường dẫn này).
- Nếu cài Python bằng bộ cài từ python.org thì tích ô **"Add python.exe to PATH"**.

### Bước 2: Clone và cài thư viện
```powershell
cd C:\
git clone https://github.com/vinh1010/ToolGenVideoAiLocal.git MaketingOutfit_Local
cd C:\MaketingOutfit_Local
python -m pip install -r requirements.txt
python -m playwright install chromium
```

### Bước 3: Cài môi trường chấm lời (whisper)
```powershell
python -m venv 03_CONG_CU\tach_nen_env
03_CONG_CU\tach_nen_env\Scripts\pip install faster-whisper numpy
```
Bỏ qua bước này thì video vẫn tạo được, chỉ không có phần "✓ Đạt kiểm tra lời".

### Bước 4: Chạy lần đầu
1. Bấm đúp `CHAY_LOCAL.bat`.
2. Một **cửa sổ Chrome riêng** hiện ra (cổng 9340). Trong cửa sổ đó:
   - tab flow.google.com: đăng nhập tài khoản Google **có gói Google AI Pro**;
   - tab chatgpt.com: đăng nhập ChatGPT.
3. Trình duyệt tự mở http://127.0.0.1:5010. Thanh bên trái hiện chấm xanh ở **Chrome / Google Flow / ChatGPT** là sẵn sàng.
4. Thêm ảnh phôi ở **2 · Ảnh**, viết prompt ở **3 · Prompt**, tạo video ở **4 · Tạo video**.

Lần chấm lời đầu tiên chậm hơn vì máy tự tải mô hình whisper khoảng 1,5 GB.

## Cơ sở dữ liệu (SQLite)

CSDL là file `du_lieu\du_lieu.db`, **tự tạo** ở lần chạy `CHAY_LOCAL.bat` đầu tiên. Muốn tạo / kiểm tra riêng:

```powershell
KHOI_TAO_DB.bat               # tạo mới; đã có thì chỉ bổ sung bảng / cột còn thiếu (không mất dữ liệu)
KHOI_TAO_DB.bat --lam-moi     # XOÁ HẲN CSDL cũ rồi tạo lại trống (hỏi xác nhận, gõ CO; ảnh / video giữ nguyên)
```

Script tạo đủ bảng, thư mục kho (`du_lieu\kho\anh`, `anh_tao`, `video`, `xu_huong`, `mau_video`, `du_lieu\tam`) và người dùng `local`, rồi in số dòng từng bảng. Cấu trúc bảng đầy đủ: [`csdl_mau/schema.sql`](csdl_mau/schema.sql).

| Bảng | Nội dung |
|---|---|
| `anh` | ảnh phôi + ảnh AI (tên file, nguồn, thư mục) |
| `danh_muc`, `anh_danh_muc`, `prompt_danh_muc` | danh mục và gán danh mục cho ảnh / prompt |
| `prompt`, `prompt_anh` | prompt ảnh / video (nội dung, model, giọng, liên kết) + ảnh gắn kèm |
| `viec` | việc tạo ảnh / video / phân tích: tham số, trạng thái, kết quả, nhật ký |
| `xu_huong` | các lần phân tích xu hướng / video mẫu |
| `cau_hinh` | cấu hình video mặc định, hàng chờ |
| `nguoi_dung` | người dùng `local` (bản local không đăng nhập) |
| `nhat_ky_dang_nhap`, `ke_hoach`, `rac` | giữ cho tương thích, bản local không dùng |

Nâng cấp code (`git pull`) không cần làm gì với CSDL: chương trình tự thêm bảng / cột mới khi khởi động.

## Dữ liệu

| Thư mục | Nội dung |
|---|---|
| `du_lieu\du_lieu.db` | CSDL SQLite: prompt, danh mục, việc / kết quả, xu hướng |
| `du_lieu\kho\anh\<danh mục>\` | ảnh phôi |
| `du_lieu\kho\anh_tao\`, `video\`, `xu_huong\`, `mau_video\` | kết quả |
| `du_lieu\tam\` | file tạm khi tạo video |
| `.chrome_veo\` | phiên đăng nhập Chrome — **không chia sẻ** |

Cả `du_lieu\` và `.chrome_veo\` đều không đưa lên git.

## Để chạy ổn định
- **Không đóng cửa sổ Chrome riêng** khi đang tạo video, không đăng xuất Google / ChatGPT trong cửa sổ đó.
- Tắt chế độ ngủ khi tạo video (Settings → System → Power → Sleep: Never).
- Sao lưu: tắt chương trình rồi chép thư mục `du_lieu\`.
- Mỗi tài khoản Google / ChatGPT chỉ nên chạy trên **một máy một lúc**: dùng chung tài khoản giữa nhiều máy thì không tạo việc cùng lúc.
- Tắt chương trình: đóng cửa sổ "Xuong video - ban local".
