# MoveTrace Desktop — thiết kế (MVP, Windows-first)

Trạng thái: **READY FOR INDEPENDENT QA**. Chưa smoke test trên Windows thật; mọi kiểm thử hiện có chạy trên Linux (Qt `offscreen`).

## 1. Mục tiêu và phạm vi
Vỏ ứng dụng desktop native (PySide6 / Qt 6) bao quanh **Web UI hiện có** (`movetrace-ui`): cửa sổ chính, khay hệ thống,
mascot trong suốt trên desktop, panel tương tác nhỏ, cầu sự kiện ứng dụng → trạng thái mascot. Không viết lại lõi, Web UI,
schema hay CLI. Không LLM, DB, cloud, tài khoản, PGN/MultiPV, heuristic cờ mới, không tự phân tích ảnh khi chưa có xác nhận.

## 2. Kiến trúc
```
movetrace-desktop (gui-script) ─► movetrace/desktop/app.py  DesktopApp (vòng đời)
   ├─ backend.py        EmbeddedServer: movetrace.ui.server.UIServer trong thread nền (127.0.0.1, cổng ngẫu nhiên)
   │                      └─ UIServer(observer=bridge.server_observer)  ← hook quan sát duy nhất thêm vào Web UI
   ├─ main_window.py    MainWindow: QMainWindow + QWebEngineView (profile off-the-record) hiển thị Web UI nguyên vẹn
   ├─ tray.py           Tray: QSystemTrayIcon (Hiện/Ẩn cửa sổ, Hiện/Ẩn mascot, Cài đặt mascot…, Thoát)
   ├─ settings.py       DesktopSettings: QSettings (Windows: HKCU\Software\MoveTrace\MoveTrace Desktop)
   ├─ settings_dialog.py  hộp thoại cài đặt mascot
   ├─ single_instance.py  QLocalServer: instance thứ hai gửi "show" cho instance đầu rồi thoát
   ├─ capture.py        chọn vùng bàn cờ (lớp phủ mọi màn hình) + chụp vùng (QScreen.grabWindow) — D-039
   ├─ game_controller.py  theo dõi ván qua mascot (Qt glue cho movetrace/game, thread nền) — D-039
   └─ mascot/
        events.py      AppEvent(operation, outcome, message, data) + from_server_event (Python thuần)
        controller.py  MascotController: máy trạng thái tất định (Python thuần, hẹn giờ tiêm vào)
        bridge.py      EventBridge (Qt): nhận sự kiện từ mọi thread → thread GUI → controller
        assets.py      registry + manifest asset (Python thuần)
        overlay.py     MascotOverlay: cửa sổ trong suốt, không viền, luôn trên cùng, không lấy focus
        panel.py       MascotPanel: thông điệp trạng thái + nút cố định + vùng kết quả theo dõi ván (không phải trợ lý AI)
        assets/        manifest.json + movetrace_pawn/*.png (asset gốc của dự án)
```
Chỉ `movetrace/desktop/` import PySide6. Lõi (`validator`, `engine`, `evidence`, `delta`, `features`, explanation) không đổi.

**Cách tích hợp cửa sổ chính:** nhúng Web UI bằng QtWebEngine — rủi ro thấp nhất, giữ nguyên 100% luồng ảnh → nhận diện →
sửa ô → metadata → FEN (kể cả cảnh báo, xác nhận đối chiếu, MEDIUM-01 đã được PO chấp nhận như hiện trạng). Điều hướng chỉ
trong origin nội bộ; link ngoài mở bằng trình duyệt hệ thống; chỉ cấp quyền clipboard cho origin nội bộ (Ctrl+V, Copy FEN).

**Thay đổi ngoài `movetrace/desktop/`:** `movetrace/ui/server.py` thêm tham số tùy chọn `UIServer(observer=None)` và
`UIServer.notify()`. Mặc định `None` → hành vi, phản hồi, API không đổi; lỗi của observer bị nuốt (có test). Không đổi API công khai
nào khác, không đổi schema.

## 3. Chính sách vòng đời
- `quitOnLastWindowClosed = False`; app chỉ thoát qua `DesktopApp.quit()`: khay → Thoát, menu *MoveTrace → Thoát MoveTrace*
  (Ctrl+Q), hoặc đóng cửa sổ khi chính sách = `exit`.
- Đóng cửa sổ, chính sách `hide` (mặc định): ẩn cửa sổ nếu còn đường quay lại (khay có sẵn, hoặc mascot đang hiện) — lần đầu có
  thông báo ở khay; nếu không còn gì hiển thị → thoát (không để tiến trình chạy ngầm vô hình).
- Mọi thao tác ẩn khiến không còn cửa sổ/mascot/khay → hiện lại cửa sổ chính.
- `shutdown()` (idempotent, cũng gắn `aboutToQuit`): đóng panel, mascot, khay, cửa sổ (huỷ page trước profile), dừng server
  nội bộ (port đóng). Web UI không gọi Stockfish; chỉ tính năng theo dõi ván (D-039, `docs/game-tracking-design.md`) chạy
  Stockfish khi người dùng bấm mascot (mỗi lần phân tích một tiến trình, đóng ngay khi xong).
- Khay không có (`QSystemTrayIcon.isSystemTrayAvailable() == False`): app vẫn chạy; chính sách trên tự xử lý.
- Một instance: lần chạy thứ hai hiện cửa sổ của instance đang chạy rồi thoát (`--allow-multiple` để bỏ qua).

## 4. Trạng thái mascot và sự kiện
Trạng thái: `idle`, `listening`, `processing`, `success`, `warning`, `error`.

| Sự kiện thật (nguồn) | AppEvent | Trạng thái |
|---|---|---|
| Bắt đầu `POST /api/recognize` | recognition/started | processing |
| `/api/recognize` 202 (model đang chuẩn bị) | model/started | processing |
| `/api/recognize` 200, không cảnh báo | recognition/succeeded | success → idle (3 s) |
| `/api/recognize` 200, có N cảnh báo hoặc `no_board` | recognition/warning | warning → idle (8 s) |
| `/api/recognize` ≥ 400 | recognition/failed | error → idle (8 s) |
| `GET /api/model` trạng thái `error` | model/failed | error |
| `POST /api/image` ≥ 400 | image/failed | error |
| `POST /api/fen` có FEN (`ok` và `fen` khác rỗng) | fen/succeeded | success |
| `POST /api/fen` không có FEN (N vấn đề) | fen/warning | warning |
| `POST /api/fen` ≥ 400 | fen/failed | error |
| Trang Web UI không tải được | window/failed | error |
| Mở panel | — | listening (nếu đang idle) |
| Đóng panel | — | idle (nếu đang listening) |

Theo dõi ván (D-039): bắt đầu chụp/nhận diện/phân tích → analysis/started (processing); kết quả `ok` → analysis/succeeded;
đứt mạch, mơ hồ, có trường FEN giả định, cảnh báo nhận diện, chưa đến lượt → analysis/warning; lỗi chụp/nhận diện/thế cờ không
hợp lệ/Stockfish → analysis/failed; model đang chuẩn bị → model/started. Khi đang theo dõi ván, thông điệp idle đổi thành lời nhắc
bấm mascot; kết quả lượt gần nhất nằm trong vùng riêng của panel (không mất khi trạng thái tạm hết hạn).

Bỏ qua: `/api/check` (chẩn đoán nền sau mỗi lần sửa), `/api/image` 200, `/api/config`, các trạng thái model khác, 403
`forbidden_origin` (không phải thao tác của app). `processing` tự về idle sau 10 phút nếu không có kết quả (an toàn).
Warning/error **không bao giờ** thành success; hẹn giờ cũ bị vô hiệu khi trạng thái đổi. Khi panel đang mở, trạng thái tạm hết
hạn chuyển về `listening`. Thông điệp chỉ mô tả việc đã xảy ra + số đếm lấy nguyên từ phản hồi (số cảnh báo/vấn đề); không nhận xét
nước đi/thế cờ. `Operation.ANALYSIS` do tính năng theo dõi ván phát (Web UI vẫn không chạy phân tích/giải thích); nội dung nhận
xét nước nằm trong vùng kết quả ván của panel, dựng từ dữ liệu đã kiểm chứng (`movetrace/game/report.py`).

## 5. Asset mascot
- Registry đọc `assets/manifest.json` (id, display_name, directory, display_size, frame_ms, states, attribution, license, source,
  rights_verified, redistributable). Chỉ mục có `rights_verified` **và** `redistributable` được nạp và được đóng gói
  (`distributable_manifest()`, dùng trong spec PyInstaller). Mục hỏng/thiếu file/đường dẫn thoát khỏi thư mục asset bị loại kèm lý do.
  Id lạ → mascot mặc định; không còn mascot nào → overlay vẽ hình tròn thay thế.
- Asset hiện có: **"Tốt MoveTrace"** (`movetrace-pawn`) — tác phẩm gốc của dự án, vẽ thủ tục bằng `tools/make_mascot_assets.py`
  (Pillow, không dùng ảnh bên thứ ba). Khung 256×256 RGBA, hiển thị 112 px logic (đủ cho DPI 200%).
- `ngoc-thu/shimeji` chỉ được dùng làm **tham chiếu quy ước** (mỗi nhân vật một thư mục khung PNG RGBA vuông 128×128 trong suốt,
  `shimeN.png`, ánh xạ hành động trong `conf/Actions.xml`). Kiểm tra 2026-12-11: repo có 405 thư mục nhân vật, phần lớn là fan-art
  nhân vật thuộc thương hiệu của bên thứ ba, không có giấy phép theo từng ảnh; giấy phép Zlib trong repo áp cho phần mềm Shimeji,
  không chứng minh quyền với hình nhân vật. → **Không** sao chép ảnh, mã, runtime (Shimeji.exe/.jar) nào vào MoveTrace.

## 6. DPI, màn hình, focus
Qt 6 bật high-DPI mặc định (chính sách làm tròn PassThrough, hợp với scale 125%/150% của Windows). Vị trí lưu bằng toạ độ logic;
khung hình vẽ theo `devicePixelRatioF()` của màn hình hiện tại. Kéo/khôi phục luôn kẹp vào `availableGeometry` của màn hình
chứa tâm mascot; vị trí đã lưu nằm ngoài mọi màn hình (tháo màn hình phụ) → vị trí mặc định góc dưới phải màn hình chính.
Overlay: `FramelessWindowHint | WindowStaysOnTopHint | Tool | WindowDoesNotAcceptFocus`, `WA_TranslucentBackground`,
`WA_ShowWithoutActivating`, `NoFocus`; không hiện trên taskbar.

## 7. Cài đặt lưu trữ
`settings_version` (=1), `mascot/enabled`, `mascot/id`, `mascot/pos` ("x,y"), `window/close_behavior` (`hide`|`exit`).
Giá trị sai kiểu/ngoài khoảng → mặc định; phiên bản khác → xoá khoá lạ, giữ khoá đã biết (vẫn được kiểm khi đọc). Không lưu ảnh,
FEN, đường dẫn file hay thông tin nhạy cảm. `--settings-file` dùng file INI (portable/kiểm thử). `--no-mascot` chỉ cho lần chạy đó.

## 8. Đóng gói
`packaging/movetrace-desktop.spec` (PyInstaller, onedir, windowed, icon `resources/app.ico`). Phân biệt chạy dev/đóng gói bằng
`sys.frozen` (`app.IS_FROZEN`); bản windowed không có console nên `sys.stdout/stderr` được thay bằng devnull, self-test ghi báo cáo
bằng `--self-test-report`. Không đóng gói model chessimg2pos (vẫn tải từ GitHub release upstream, kiểm SHA-256, như Web UI) và
không đóng gói Stockfish. Đã build + chạy self-test bản đóng gói trên **Linux** (PyInstaller 6.22.3, ~700 MB do QtWebEngine).
**Chưa** build/chạy trên Windows; chưa có installer (MSI/Inno Setup) — việc còn lại, xem README.

## 9. Giới hạn đã biết
- Chưa smoke test trên Windows 10/11 thật; chưa build Windows. Không khẳng định tương thích Windows.
- Web UI không chạy phân tích/giải thích; sự kiện "analysis" chỉ đến từ tính năng theo dõi ván (D-039).
- Kéo/thả, khay, DPI thực tế, nhiều màn hình chỉ được kiểm ở mức logic/offscreen.
- Kích thước bản đóng gói lớn (QtWebEngine). Model nhận diện vẫn cần mạng ở lần đầu.
- Hook `observer` gọi đồng bộ trên thread request (chỉ phát tín hiệu Qt, không chặn).
