# COC Tool

Tool tự chơi Clash of Critters (Chiến Thú Hỗn Chiến) trên giả lập Android, chạy trên Windows. Hai bản game dùng chung một bộ mã:

| Bấm đúp | Game | Giả lập đã thử |
|---|---|---|
| `chay.bat` | bản Việt | LDPlayer 14 |
| `chay-trung.bat` | bản Trung | MuMu |

## Dùng trên máy khác

1. Đăng nhập GitHub (repo để riêng tư), bấm **Code → Download ZIP** ở trang này rồi giải nén.
2. Cài giả lập, cài game, đăng nhập tài khoản game. Trong phần Cài đặt của giả lập:
   - Màn hình dọc **900 x 1600**, DPI 240.
   - Mục Khác, phần gỡ lỗi ADB: chọn kết nối cục bộ (local).
3. Bấm đúp `chay.bat` hoặc `chay-trung.bat`. Lần đầu nó tự cài Python 3.12 và thư viện, mất vài phút. Từ lần sau là mở luôn.
4. Chọn tool bên trái rồi bấm **Bắt đầu**.

Cần Windows 10/11 bản 64-bit và có mạng. Máy 8 GB RAM thì chỉ nên mở một giả lập.

Game chỉ cho đăng nhập một nơi: mở ở máy này thì máy kia bị thoát, tool ở máy kia sẽ tự dừng.

## Các tool

| Tool | Làm gì | Bản Việt | Bản Trung |
|---|---|---|---|
| Tìm cổ vật | Chạy lượt săn cổ vật, có món phá kỷ lục thì gặp Zobo là rút lui | đã chạy thật | chỉ xem, chưa cho bấm |
| Chạy ải | Tự sắp đội hình theo critterformations.com rồi đánh, thua thì đổi đội | đã chạy thật | đã chạy thật |
| Tổng tiến công | Canh loa báo rồi vào xin tham gia. Bật "Chạy song song" ở Chạy ải để làm cả hai | đã chạy thật | đã chạy thật |
| Câu cá | Thả cần, canh vùng vàng và kéo ở Cuộc Thi Câu Cá | mới thử bằng ảnh và video | khóa |

Tool không bấm nút có giá tiền. Nhưng đây vẫn là tool tự bấm thay người, nhà phát hành có thể khóa tài khoản.

## Trí nhớ của tool

Đội nào thắng, thua ở ải nào và chỗ của từng thẻ thú nằm trong `doi-hinh/da-hoc*.json` và `doi-hinh/nho-the*.json` (đuôi `-trung` là của bản Trung), nên sang máy khác không phải học lại. Đổi tài khoản thì tool tự biết và học lại thẻ.

Nhật ký lần chạy gần nhất ở `nhat-ky.txt`.

## Mã nguồn

| Tệp | Việc |
|---|---|
| `app.py` | cửa sổ chính |
| `coc/tools.py` | danh sách tool, muốn thêm tool mới thì thêm vào đây |
| `coc/climb.py`, `arrange.py`, `guess.py`, `formation.py` | chạy ải: vòng chính, kéo thú vào ô, chọn đội, tải đội hình |
| `coc/rally.py` | tổng tiến công |
| `coc/engine.py`, `codex.py`, `fast.py` | tìm cổ vật |
| `coc/fish.py` | câu cá |
| `coc/device.py`, `vision.py`, `faces.py` | chụp và bấm giả lập, đọc chữ, nhận mặt thú |
| `kich-ban/` | luật tìm cổ vật và chữ tiếng Trung |

Bài thử nằm trong `tests/`, chỉ có khi tải bằng `git clone`:

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```
