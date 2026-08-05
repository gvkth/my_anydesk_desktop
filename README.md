# MyAnydesk — Windows Host + Client

App Windows: **Host** (nhận điều khiển) và **Connect** (điều khiển máy Windows khác).  
Client mobile: Flutter app trong `MyAnydeskApp`.

## Yêu cầu

- Windows 10/11
- Python 3.10+ (đã test với 3.14)

## Cài đặt

```powershell
cd D:\SIDE_PROJ\MyAnydesk
python -m pip install -r requirements.txt
```

## Chạy

```powershell
python main.py
```

Headless (chỉ Host, không GUI):

```powershell
python main.py --headless
```

### Windows → điện thoại / PC khác điều khiển máy này

1. Tab **Host** → **Start Host**
2. Ghi **LAN IP** + **Password**
3. Mở app điện thoại *hoặc* tab **Connect** trên máy Windows khác
4. Cho phép Windows Firewall nếu được hỏi (port mặc định `7070`)

### Windows → Windows

1. Máy A: tab **Host** → Start Host  
2. Máy B: tab **Connect** → nhập IP + password của máy A → **Connect**  
3. Cửa sổ remote: chuột / phím điều khiển máy A (cùng Wi‑Fi)

## Ghi chú MVP

- Kết nối **LAN trực tiếp** (IP + password). Desk ID sẵn sàng cho lớp relay/signaling sau.
- Client: Flutter (Android) **và** Windows Connect tab.
- Stream màn hình JPEG qua WebSocket; touch/mouse/keyboard từ client.
- Chưa có: NAT traversal, clipboard, file transfer, multi-monitor chọn màn, mã hóa E2E đầy đủ.
