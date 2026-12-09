# MoveTrace

Nhập một chuỗi FEN → Stockfish tìm nước tốt nhất → xuất kết quả dạng văn bản hoặc **Evidence Package** (JSON có cấu trúc).
Phase 2: chưa có LLM/giải thích; xem `docs/technical-design.md` (thiết kế) và `CLAUDE.md` (trạng thái dự án).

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

## Kiểm thử
```bash
pytest                    # unit test, không cần Stockfish (engine giả)
pytest -m integration     # integration test, cần Stockfish thật
```

## Cấu trúc
`movetrace/validator.py` (kiểm tra FEN) · `engine.py` (Stockfish/UCI) · `evidence.py` (tái dựng PV → Evidence) · `schema.py` (Pydantic) · `app.py` (luồng chính) · `cli.py`.
