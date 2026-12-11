# M0 spike — nhận diện screenshot chess.com (Pillow + numpy)

> **Trạng thái (2026-12-11, D-037):** thuật toán M0 nội bộ đã được **thay thế cho hướng tích hợp** bằng thư viện bên thứ ba
> `chessimg2pos` trong Web UI. Đây là quyết định của PO, **không** phải vì M0 được chứng minh Go (M0 vẫn PARTIAL — SYNTHETIC ONLY).
> Spike, `REPORT.md` và `results/` được giữ nguyên làm lịch sử; không nằm trên production path. Benchmark tổng hợp ở đây
> không được dùng để đánh giá độ chính xác của chessimg2pos.

Spike **độc lập** (không import/sửa `movetrace`, không thêm dependency vào core). Mục đích: thu bằng chứng Go/No-Go cho phương án trong `docs/technical-design-screenshot-input.md` §4. **Không phải tính năng Screenshot → FEN.** Kết quả và kết luận: `REPORT.md`.

## Cài & chạy lại
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # từ thư mục gốc repo (chess, pydantic, pytest) – chỉ cần cho bộ dựng/test
pip install pillow numpy           # dependency của spike (KHÔNG thuộc pyproject.toml của core)
cd spikes/m0_screenshot
python -m pytest tests -q -p no:cacheprovider        # vài phút (xem REPORT.md cho số test)
python -m m0spike.bench --dev --out results          # tập DEV (được phép dùng để chỉnh logic) -> results/dev_*.md
python -m m0spike.bench --freeze --out results       # khóa logic (hash mã nguồn) -> results/LOCK.json
python -m m0spike.bench --holdout --out results      # holdout seed mới: chạy MỘT LẦN sau freeze; từ chối nếu logic đổi/đã chạy
```
`pytest` ở thư mục gốc repo **không** thu thập test của spike (`testpaths = ["tests"]`), nên regression cũ không đổi.

## Dùng với ảnh thật (PO)
```bash
# 1) hiệu chuẩn từ screenshot THẾ CỜ BAN ĐẦU, Trắng ở dưới (mỗi theme/bộ quân một lần)
python -m m0spike.cli calibrate start.png profile_t1.npz
# 2) nhận diện một ảnh (in lưới 8x8 theo hàng ảnh, hướng, ô uncertain + nguyên nhân)
python -m m0spike.cli recognize pos.png profile_t1.npz [--box X Y S]
# 3) benchmark trên bộ ảnh có nhãn chuẩn của PO
python -m m0spike.bench --manifest data/real/manifest.json --out results
```
Đặt ảnh ở `spikes/m0_screenshot/data/` (đã `.gitignore`, không commit). Định dạng `manifest.json` xem docstring `m0spike/real.py`: mỗi ảnh đánh giá có `placement` (trường 1 của FEN, **do PO xác nhận bằng mắt**), `orientation`, `labels_visible`, `theme`; ảnh `role:"calibration"` cho mỗi theme. Dưới 30 ảnh đánh giá hoặc thiếu ảnh hiệu chuẩn → báo cáo ghi `BLOCKED ON PO DATA`.

## Cấu trúc
| File | Vai trò |
|---|---|
| `m0spike/config.py` | mọi ngưỡng + `THRESHOLDS_VERSION` |
| `m0spike/sprites.py`, `render.py` | sprite **tự vẽ** + bộ dựng screenshot tổng hợp (highlight, nhãn, mũi tên, popup, quân kéo, scale/JPEG/blur) |
| `m0spike/geometry.py` | tìm cặp màu ô, định vị lưới 8x8 (đường biên + kiểm parity), `map_to_square` |
| `m0spike/classify.py` | nền/mực/silhouette/màu nội thất theo ô, so khớp template, quyết định + từ chối |
| `m0spike/profile.py` | hiệu chuẩn từ thế khởi đầu, lưu/đọc `.npz` |
| `m0spike/orientation.py` | hướng bàn cờ từ glyph nhãn (bỏ phiếu 16 glyph); không đủ tín hiệu → `unknown` |
| `m0spike/recognize.py` | pipeline ảnh → `Reading` |
| `m0spike/dataset.py`, `bench.py`, `real.py` | bộ ca tổng hợp (seeded), benchmark/báo cáo, chế độ ảnh thật |

## Quy tắc chấp nhận ảnh (m0spike/placement.py)
`placement_field(reading, orientation=None)` là cổng DUY NHẤT biến kết quả nhận diện thành trường 1 của FEN, và ném `BoardNotAccepted` nếu: status != ok; còn ô `uncertain`; hướng chưa xác định mà người dùng chưa chọn; hướng người dùng mâu thuẫn hướng tự phát hiện. Xác nhận của người dùng KHÔNG thay thế việc từ chối ảnh không đủ bằng chứng.

## Chia dữ liệu (xem REPORT.md §Holdout)
| Vai trò | Nguồn | Được dùng để chỉnh logic? |
|---|---|---|
| Profile/calibration | ảnh thế khởi đầu + 1 ảnh highlight mỗi theme, tham số cố định (`bench.make_profiles`) | — |
| DEV | `bench.SPLITS["dev"]` seed 101 | Có |
| HOLDOUT | `bench.SPLITS["holdout"]` seed 9001, chạy một lần sau `--freeze` | **Không** |
| Reuse profile / cross-theme | seed 777 / 303 | Không dùng chỉnh ngưỡng |
