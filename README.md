# MoveTrace

Nhập một chuỗi FEN → Stockfish tìm nước tốt nhất → xuất kết quả dạng văn bản hoặc **Evidence Package** (JSON có cấu trúc).
Hiện có: Stockfish → best move/PV/eval + **delta evidence** của nước đầu PV #1. Chưa có LLM/giải thích; xem `docs/technical-design.md` (thiết kế) và `CLAUDE.md` (trạng thái dự án).

## Cài đặt
Yêu cầu: Python 3.12+ và một binary Stockfish.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```
> Thư viện cờ vua là `python-chess`; trên PyPI gói này hiện tên là `chess` (import `chess`), `pyproject.toml` đã khai báo đúng.

### Cài Stockfish
- Debian/Ubuntu: `sudo apt-get install stockfish` (binary ở `/usr/games/stockfish`, không nằm trong PATH mặc định; MoveTrace tự tìm ở đây).
- Hoặc tải bản chính thức từ https://stockfishchess.org/download/ rồi giải nén.

Chỉ định binary (thứ tự ưu tiên): `--engine <path>` → biến môi trường `MOVETRACE_STOCKFISH` → `stockfish` trong PATH → `/usr/games/stockfish`.
```bash
export MOVETRACE_STOCKFISH=/đường/dẫn/tới/stockfish
```

## Chạy
```bash
movetrace "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
movetrace "<FEN>" --json                 # Evidence Package dạng JSON
movetrace "<FEN>" --depth 20 --multipv 3 --timeout 120 --engine /path/to/stockfish
```
Mặc định: depth 16, MultiPV 1, Threads 1, Hash 64 MB, timeout 60s. Lỗi (FEN sai, thế cờ không hợp lệ/đã kết thúc, engine lỗi/timeout) in ra stderr, mã thoát 1.

## Delta evidence (Phase 3)
`movetrace "<FEN>" --json` có thêm mảng `deltas`: các sự kiện kiểm chứng được giữa position trước/sau **nước đầu tiên của PV #1** (không phân tích các nước sau hay PV khác). Mọi event có `source:"rules"`, `confidence:"exact"`, `step_ref` (vd `L1.S1`) và `id` dạng `L1.S1.<loại>`.

| `event_type` | Ý nghĩa |
|---|---|
| `piece_move` / `promotion` / `castling` | Đúng **một** event chuyển động mỗi nước (nhập thành là một event cho cả vua và xe; phong cấp không kèm `piece_move`) |
| `capture` / `en_passant` | Tối đa một event bắt quân; en passant có `captured_square` khác ô đến |
| `material_change` | Số quân đổi theo màu/loại; là bản **tổng hợp** của capture/en_passant/promotion (xem `derived_from`) |
| `state_change` | Mỗi trường đổi: `side_to_move`, `castling_rights`, `en_passant_square`, `halfmove_clock`, `fullmove_number` (trường không đổi thì không có event) |

Không có kết luận chiến thuật hay đánh giá tốt/xấu. Xem nhanh: `movetrace "<FEN>" --json | python3 -c "import json,sys; [print(d['id'], d['event_type']) for d in json.load(sys.stdin)['deltas']]"`.
**Schema version & tương thích:** chỉ hỗ trợ `0.1-proposed` (Phase 2, không có `deltas`) và `0.2-proposed` (Phase 3, mặc định cho package mới); version khác bị từ chối khi đọc JSON, và version cũ không bị tự nâng. Tương thích **một chiều**: schema mới đọc được package 0.1, nhưng consumer dùng schema Phase 2 (`extra=forbid`) sẽ không đọc được package 0.2 vì có `deltas`. Package 0.1 không được chứa `deltas`. Khi `deltas` không rỗng, schema kiểm: (1) mọi delta thuộc **nước đầu tiên của best line** (`best_line_id`); (2) khớp UCI/SAN/ô/màu với step; (3) **toàn bộ** danh sách được so với delta tái dựng từ `input.fen` + nước đó bằng chính `analyze_move_delta` — event thiếu, thừa, trùng hoặc sai bất kỳ trường nào (kể cả en passant `captured_square`/`captured_color`, castling `side`/`rook_*`, material, state) đều bị từ chối; (4) `fen_after` của step khớp position tái dựng. `deltas` rỗng nghĩa là chưa tính delta và vẫn hợp lệ. Không kiểm: `input.fen` so với `fen_original`, các trường Evaluation/Candidate, và việc sửa object sau khi đã tạo (`validate_assignment` chưa bật, backlog QA-H-006). `all_evidence()` giữ nguyên, `all_records()` gồm cả delta.

## Kiểm thử
```bash
pytest                    # unit test, không cần Stockfish (engine giả)
pytest -m integration     # integration test, cần Stockfish thật
```

## Cấu trúc
`movetrace/validator.py` (kiểm tra FEN) · `engine.py` (Stockfish/UCI) · `evidence.py` (tái dựng PV → Evidence) · `delta.py` (Position Delta Analyzer) · `schema.py` (Pydantic) · `app.py` (luồng chính) · `cli.py`.
