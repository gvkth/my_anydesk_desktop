# MyAnydesk — Windows Host

Điều khiển máy Windows từ điện thoại (Flutter app trong `MyAnydeskApp`).

## Yêu cầu

- Windows 10/11
- Python 3.10+ (đã test với 3.14)

## Cài đặt

```powershell
cd D:\SIDE_PROJ\MyAnydesk
python -m pip install -r requirements.txt
```

## Chạy

GUI:

```powershell
python main.py
```

Headless:

```powershell
python main.py --headless
```

1. Bấm **Start Host**
2. Ghi lại **LAN IP** + **Password**
3. Mở app điện thoại, nhập IP và password (cùng Wi‑Fi)
4. Cho phép Windows Firewall nếu được hỏi (port mặc định `7070`)

## Ghi chú MVP

- Kết nối **LAN trực tiếp** (IP + password). Desk ID sẵn sàng cho lớp relay/signaling sau.
- Stream màn hình JPEG qua WebSocket; touch/mouse/keyboard từ client.
- Chưa có: NAT traversal, clipboard, file transfer, multi-monitor chọn màn, mã hóa E2E đầy đủ.
