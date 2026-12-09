# MoveTrace — Technical Design & Architecture Proposal (P1-B)

> **Trạng thái toàn bộ tài liệu: `[PROPOSED]`** — chưa có hạng mục nào được PO phê duyệt. Không có gì ở đây là `[CONFIRMED]` trừ phần trích lại yêu cầu từ `docs/product-requirements.md`.
> Nhãn: `[CONFIRMED]` PO đã chốt · `[PROPOSED]` đề xuất · `[TBD]` chưa quyết định.
> Nhãn độ tin cậy thông tin: **[ĐÃ XÁC MINH]** = đối chiếu nguồn chính thức trong phiên P1-B · **[CHƯA XÁC MINH]** = kiến thức nền/giả định, cần kiểm tra trước khi code.
> Ngày: 2026-12-09. Không có source code, dependency hay prototype nào được tạo trong P1-B.

---

## 1. Executive Summary

**Vấn đề.** Nhận một FEN → engine tìm nước tốt nhất → giải thích "tại sao nước này hay" mà **LLM không được bịa** (D-002).

**Ý tưởng kiến trúc cốt lõi.** LLM chỉ là *người diễn đạt*, không phải *người phân tích*. Mọi sự thật (nước đi, eval, bắt quân, chiếu, đòn chiến thuật) được tạo ra bởi **engine + luật cờ + bộ phát hiện tất định**, đóng gói thành một **Evidence Package** (JSON có cấu trúc, mỗi mục có `id` và `source`). LLM chỉ nhận package đó, và đầu ra được **kiểm tra tự động** (mọi nước/ID/số trích dẫn phải có trong package).

**Khuyến nghị Tech Stack `[PROPOSED]`:**

| Lớp | Khuyến nghị |
|---|---|
| Ngôn ngữ | Python 3.12+ |
| Giao diện MVP | CLI (lõi là thư viện thuần, API/Web thêm sau); không làm frontend |
| Engine | Stockfish binary chạy tiến trình con qua UCI, điều khiển bằng `python-chess` |
| Thư viện cờ | `python-chess` (FEN, luật, SAN/UCI, tấn công/ghim) — không tự viết luật |
| Schema | Pydantic v2 (sinh JSON Schema, validate hai chiều) |
| LLM | Lớp `LLMProvider` trừu tượng; adapter đầu tiên: 1 nhà cung cấp hạng "cân bằng giá/chất lượng", structured output JSON; chọn cụ thể là quyết định PO (Q-06) |
| Test | pytest; Stockfish thật chỉ ở integration test; LLM mock ở unit test |

**Kiến trúc đơn giản hóa so với 6 module** `[PROPOSED]`: gộp M2+M3+M4 thành một gói **Evidence Builder** (3 analyzer nhỏ, dùng chung một cấu trúc `Position`), hoãn M5 sang Stage 2, M6 thành **Explanation Service** gồm prompt + provider + grounding validator.

**Điểm cần PO quyết định nhất:** (1) ngôn ngữ/stack, (2) nhà cung cấp LLM, (3) đối tượng người dùng + ngôn ngữ giải thích (quyết định prompt), (4) giấy phép GPL (Stockfish & python-chess) nếu có kế hoạch phân phối đóng. Xem §18.

---

## 2. Technical Requirements

### 2.1 Từ PO `[CONFIRMED]` (trích `product-requirements.md`)
- R-01 Input: một chuỗi FEN, một vị trí mỗi lần. Kiểm tra hợp lệ cơ bản.
- R-02 Output: văn bản gồm nước đi tốt nhất + giải thích "Tại sao nước đi này hay?".
- R-03 LLM không bịa nước/biến/đánh giá/đòn chiến thuật.
- R-04 Stage 1: chạy được end-to-end. Stage 2: chính xác, kiểm chứng, đánh giá chất lượng.
- R-05 Ngoài MVP: PGN, toàn ván, nhiều vị trí, benchmark.

### 2.2 Yêu cầu kỹ thuật suy ra `[PROPOSED]`
| ID | Yêu cầu | Lý do |
|---|---|---|
| T-01 | Truy vết: mỗi khẳng định trong lời giải thích trỏ về ≥1 `evidence_id` | R-03 |
| T-02 | Phần phân tích tất định: cùng FEN + cấu hình → cùng Evidence Package | Yêu cầu phi chức năng đề xuất §8 PRD; dễ test |
| T-03 | Provider LLM thay được mà không sửa logic phân tích | Tránh khóa nhà cung cấp |
| T-04 | Không tự viết luật cờ | Giảm rủi ro lỗi |
| T-05 | Lỗi rõ ràng: FEN sai, thế cờ không hợp lệ, hết nước đi (chiếu hết/hòa bí), engine lỗi, LLM lỗi | PRD §4 |
| T-06 | Chạy được trên máy dev thường, 1 request tại một thời điểm | MVP đơn vị trí |
| T-07 | Thời gian phản hồi mục tiêu | `[TBD]` (Q-10); đề xuất tham khảo: vài giây engine + vài giây LLM |

---

## 3. Programming Language

### 3.1 Phương án
| Tiêu chí | **Python 3.12+** | **TypeScript (Node)** | **Rust** |
|---|---|---|---|
| Tích hợp Stockfish (UCI) | Rất tốt: `python-chess` có sẵn engine API sync/async | Khá: thư viện UCI nhỏ/ít chuẩn hóa, hoặc tự viết giao thức | Tốt nhưng phải tự viết hoặc dùng crate ít phổ biến |
| Thư viện luật cờ | `python-chess` (đầy đủ, tài liệu tốt) | `chess.js` (luật tốt, ít công cụ tấn công/ghim) | `shakmaty` (nhanh, đầy đủ) |
| Phân tích thế cờ (attack maps, pin, ray) | Có sẵn: `attackers`, `attacks`, `pin`, `is_pinned`, `ray`… | Phải tự viết nhiều | Có sẵn tốt |
| Tích hợp LLM | SDK chính thức của hầu hết nhà cung cấp | SDK chính thức tốt | SDK cộng đồng, ít |
| Hiệu năng | Đủ (1 vị trí; nút cổ chai là engine + LLM) | Đủ | Dư thừa |
| Độ phức tạp phát triển | Thấp | Thấp–vừa | Cao |
| Mở rộng sau (API, batch, benchmark Stage 2) | Tốt (FastAPI, multiprocessing, pandas) | Tốt | Tốt nhưng chi phí dev cao |

### 3.2 Kết luận `[PROPOSED]`
**Chọn Python 3.12+.** Lý do quyết định: hệ sinh thái cờ vua của Python là thứ duy nhất cho phép đáp ứng T-04 (không tự viết luật) **và** có sẵn công cụ phân tích (tấn công/ghim/tia) mà Position Delta và Tactical Detector cần. Hiệu năng không phải ràng buộc: thời gian bị chi phối bởi Stockfish và LLM. TypeScript chỉ nên cân nhắc nếu PO quyết định làm web app thuần JS; Rust là over-engineering cho MVP.

**Hạn chế:** Python chậm hơn khi cần chạy hàng nghìn vị trí (benchmark Stage 2) — giảm nhẹ bằng chạy song song nhiều tiến trình engine; không ảnh hưởng MVP.
**Phiên bản Python:** 3.12+ là đề xuất; phiên bản tối thiểu mà `python-chess` hỗ trợ **[CHƯA XÁC MINH]** — kiểm tra khi khởi tạo dự án.

---

## 4. Application Framework

### 4.1 Phương án
| | **A. CLI** (khuyến nghị) | **B. HTTP API** (FastAPI) | **C. Web app** (API + frontend) |
|---|---|---|---|
| Phù hợp PRD | Có: input 1 FEN, output văn bản; PRD không yêu cầu giao diện | Chưa cần | PRD không bắt buộc frontend |
| Tốc độ làm MVP | Nhanh nhất | Nhanh | Chậm (thêm frontend, CORS, UI state) |
| Test | Dễ (gọi hàm lõi + chạy CLI subprocess) | Dễ (test client) | Thêm E2E UI |
| Chi phí vận hành | Gần 0 | Cần host | Cần host + frontend |
| Mở rộng | Lõi thư viện → bọc API sau | — | — |

### 4.2 Kết luận `[PROPOSED]`
**Xây lõi thành thư viện Python thuần (`movetrace/`), giao diện MVP là CLI** (Typer hoặc `argparse`; Typer chỉ là dependency tùy chọn — tính xác nhận sau). Cấu trúc *ports & adapters*: các lớp `EngineAdapter`, `LLMProvider` là interface; orchestrator không biết nhà cung cấp cụ thể. Khi PO chọn giao diện (Q-05), thêm FastAPI mỏng bọc cùng hàm `analyze(fen) -> Result` mà không đụng lõi.

**Lý do không làm frontend:** PRD §9 liệt "giao diện" là `[TBD]`; xây UI trước khi biết đối tượng người dùng là đầu tư có rủi ro cao.

Cấu trúc thư mục đề xuất (chỉ minh họa, **chưa tạo**):
```
movetrace/
  domain/        # Pydantic models: EvidencePackage, Claim, ...
  validation/    # fen_validator
  engine/        # EngineAdapter (Stockfish/UCI)
  evidence/      # reconstructor, delta, tactics, builder
  explain/       # prompt, LLMProvider, adapters, grounding_validator
  app.py         # orchestrator: analyze(fen)
  cli.py
tests/
```

---

## 5. Stockfish Integration

### 5.1 Phiên bản hiện hành
- **[ĐÃ XÁC MINH qua tìm kiếm web, 1 nguồn blog chính thức + tổng hợp]** Stockfish 19 phát hành 05/09/2026 (blog chính thức stockfishchess.org), kế nhiệm Stockfish 18 (đầu 2026). Nhánh dev hằng đêm không phải bản chính thức.
- Đề xuất: **ghim một bản stable cụ thể** (hiện là 19) và ghi version trong Evidence Package để tái lập kết quả. Cần PO/Dev xác nhận lại trang tải chính thức khi cài.

### 5.2 Phương án tích hợp
| Phương án | Cách làm | Ưu | Nhược | Độ phức tạp |
|---|---|---|---|---|
| **A. Binary độc lập + UCI qua `python-chess`** (khuyến nghị) | Chạy `stockfish` như tiến trình con; `chess.engine.SimpleEngine.popen_uci` | Chuẩn UCI, dùng đúng binary chính thức, tách tiến trình (lỗi engine không làm sập app), nâng cấp bản chỉ cần thay binary, `python-chess` lo parse `info`/`score`/`pv` | Cần cài binary riêng ở môi trường chạy | Thấp |
| B. Tự viết lớp UCI (subprocess + parse text) | Gửi `uci`, `position fen …`, `go depth …` thủ công | Không phụ thuộc thư viện | Tái phát minh parse `info`, xử lý timeout, mate score, MultiPV; dễ lỗi | Vừa |
| C. Wrapper PyPI đóng gói binary (vd. gói `stockfish`) | Gọi hàm bọc quanh binary | Ít dòng code | Tên/bảo trì/độ cập nhật phiên bản không đáng tin **[CHƯA XÁC MINH]**; che mất chi tiết UCI cần cho MultiPV/PV | Thấp |
| D. Stockfish biên dịch WebAssembly / Stockfish.js | Chạy trong trình duyệt/Node | Không cần server | Chỉ hợp nếu làm web client-side; hiệu năng và tính tái lập kém hơn | Vừa |
| E. Dịch vụ cloud eval (API ngoài) | Gọi API phân tích bên thứ ba | Không cài engine | Phụ thuộc dịch vụ, giới hạn rate, không kiểm soát depth/MultiPV, không tất định | Thấp |

**Khuyến nghị: A.** Lý do: giữ giao tiếp UCI *tường minh* (cần MultiPV, PV, mate score làm bằng chứng), thư viện đã giải quyết phần dễ sai nhất (parse), và kiến trúc `EngineAdapter` cho phép đổi sang engine/phương án khác sau.

### 5.3 Giao tiếp UCI — luồng cơ bản `[ĐÃ XÁC MINH khái niệm UCI; chi tiết API python-chess cần kiểm tra theo version cài]`
1. Khởi động: gửi `uci` → engine trả `uciok`; đặt option `setoption name MultiPV value N`, `Threads`, `Hash`; gửi `isready` → `readyok`.
2. Gửi vị trí: `position fen <FEN>` (python-chess làm việc này khi bạn truyền `chess.Board`).
3. Phân tích: `go depth D` (hoặc `movetime`); engine in các dòng `info depth … multipv k score cp|mate … pv m1 m2 …`.
4. Kết thúc: `bestmove <move> [ponder <move>]`.

Trong python-chess: `engine.analyse(board, limit, multipv=N)` trả danh sách `info` (mỗi phần tử gồm `score`, `pv`, `depth`, `seldepth`, `nodes`…), `engine.play()` trả `bestmove`. Tên tham số: **[CHƯA XÁC MINH với version mới nhất]**; doc các bản 1.x xác nhận có `multipv` trong `analyse`.

### 5.4 Các quyết định cấu hình `[PROPOSED]`
| Chủ đề | Đề xuất | Lý do / ghi chú |
|---|---|---|
| **Best move** | Lấy từ PV #1 của `analyse` (hoặc `play`) — *một nguồn duy nhất* | Tránh hai kết quả khác nhau |
| **MultiPV** | 3 (tham số cấu hình) | Cho phép nêu "nước thay thế kém hơn bao nhiêu" làm bằng chứng so sánh; MVP chỉ cần PV #1 làm phân tích sâu, #2–#3 chỉ ở mức điểm số |
| **PV** | Giữ tối đa ~6–8 nửa nước mỗi PV | Đủ giải thích; PV dài tăng token và rủi ro LLM đi lạc |
| **Evaluation** | Lưu **cả** `cp`/`mate` theo góc nhìn bên đi (relative) *và* White; lưu `wdl` nếu bật (cần option `UCI_ShowWDL` **[CHƯA XÁC MINH]**) | Tránh nhầm dấu; mate là loại riêng, không quy đổi sang cp |
| **Depth vs thời gian** | Giới hạn theo **depth** (ví dụ 18–20, `[TBD]` Q-09), không theo thời gian | Depth cố định tái lập tốt hơn movetime (movetime phụ thuộc CPU) |
| **Tất định** | `Threads=1`, `Hash` cố định, tắt ponder | Đa luồng làm kết quả không lặp lại (hành vi đã biết của search song song) **[CHƯA XÁC MINH mức độ trên SF19]** — kiểm bằng test lặp |
| **Tiến trình** | MVP: mở engine bằng context manager **mỗi request**, đóng bằng `quit()`; có `timeout` tổng và kill nếu treo | Đơn giản, không rò tiến trình. Stage sau: pool tiến trình dùng lại khi cần throughput |
| **Đường dẫn binary** | Cấu hình qua biến môi trường/config; kiểm tra tồn tại + chạy `uci` lúc khởi động | Lỗi sớm, thông báo rõ |
| **Ghi version** | Đọc `id name` từ UCI và lưu vào `meta.engine` | Truy vết |

**Giấy phép:** Stockfish theo GPLv3 **[CHƯA XÁC MINH trong phiên này, kiến thức nền]**. Chạy như tiến trình riêng thay vì liên kết vào code thường tránh nghĩa vụ lan truyền, nhưng nếu phân phối binary kèm sản phẩm thì phải tuân thủ GPL. → Q-12.

---

## 6. Chess Libraries

### 6.1 Phương án
| | **`python-chess`** (khuyến nghị) | Tự viết luật | `chess.js` / `shakmaty` |
|---|---|---|---|
| FEN parse + kiểm tra | Có (`Board(fen)`, `board.status()` trả cờ lỗi, `is_valid()`) | Phải tự làm (en passant, nhập thành…) | Có |
| Sinh/áp dụng nước, legality | Có (`legal_moves`, `push`) | Rất dễ sai ở ca biên | Có |
| UCI ↔ SAN | Có (`parse_uci`, `san`, `parse_san`, `variation_san`) | Tự làm | `chess.js` có SAN |
| Công cụ tấn công/ghim/tia | Có (`attackers`, `attacks`, `is_pinned`, `pin`, `ray`, `between`…) | Tự làm | `chess.js` yếu; `shakmaty` tốt |
| Giao tiếp engine | Có | — | Không |
| Rủi ro | Giấy phép GPL-3.0+ **[CHƯA XÁC MINH]** | Lỗi luật | — |

### 6.2 Kết luận `[PROPOSED]`
**Dùng `python-chess` cho toàn bộ: parse FEN, validate, sinh nước, tái dựng vị trí theo PV, UCI↔SAN, tính tấn công/ghim.** Không tự triển khai luật. Phần *tự viết* chỉ là logic phân tích bên trên (delta, tactics) — vì không thư viện nào nhận diện "fork/skewer" sẵn **[CHƯA XÁC MINH]**.

**Validation FEN đề xuất (tầng 1: bắt buộc — khớp D-008):**
1. Chuỗi parse được (6 trường; ranks/ký tự đúng).
2. `board.status()` không có cờ lỗi (thiếu/dư vua, tốt ở hàng 1/8, quá nhiều quân, vua đối phương đang bị chiếu khi đến lượt bên kia, nhập thành/en passant không hợp lý…). Danh sách chính xác của các cờ **[CHƯA XÁC MINH]** — liệt kê lại khi viết test.
3. Có ≥1 nước hợp lệ; nếu không → báo "chiếu hết" hoặc "hòa bí" thay vì gọi engine.
4. Giới hạn độ dài chuỗi (chặn input rác/prompt injection qua FEN).

**Lưu ý:** python-chess chấp nhận một số FEN "lỏng" (thiếu số nước) — chính sách chấp nhận/chuẩn hóa là Q-11.

---

## 7. LLM Provider

> Không có số liệu giá/độ trễ nào được xác minh trong P1-B (tìm kiếm không trả về bảng giá). Tất cả so sánh định tính; **PO/Dev phải lấy giá từ trang giá chính thức khi chọn**.

### 7.1 Nhóm phương án
| Nhóm | Ưu | Nhược |
|---|---|---|
| **1. API LLM thương mại hạng "cân bằng" (tầm Sonnet/GPT-mid/Gemini-Flash-Pro)** | Chất lượng văn bản tốt, tuân thủ schema tốt, vận hành 0 hạ tầng | Chi phí theo token; phụ thuộc mạng; dữ liệu đi ra ngoài (FEN không nhạy cảm) |
| **2. API hạng "nhỏ/rẻ" (tầm Haiku/mini/Flash)** | Rẻ, nhanh; đủ nếu prompt chặt và dữ liệu đã có sẵn | Có thể diễn đạt kém mạch lạc; dễ "thêm thắt" hơn khi bằng chứng thưa → cần grounding validator mạnh |
| **3. API hạng "mạnh nhất"** | Văn phong tốt nhất | Đắt, chậm; **vượt nhu cầu** vì LLM chỉ diễn đạt dữ liệu có sẵn, không suy luận cờ |
| **4. Mô hình mở tự host (Llama/Qwen…)** | Không phí API, kiểm soát dữ liệu | Cần GPU/hạ tầng; chất lượng và tuân thủ JSON không đảm bảo; vận hành phức tạp |

### 7.2 Kết luận `[PROPOSED]`
- **Bắt đầu với nhóm 1 hoặc 2 qua adapter**, đo lại ở Stage 2 để quyết định hạ/nâng cấp. Lý do: nhiệm vụ là *chuyển dữ liệu có cấu trúc thành văn bản có dẫn chứng* — không cần khả năng suy luận cờ vua của model lớn nhất (suy luận cờ do Stockfish làm). Mức "mạnh nhất" chỉ đáng khi Stage 2 chứng minh nhóm dưới không đạt chất lượng.
- Ứng viên nên thử (không tự chọn): Anthropic Claude, OpenAI, Google Gemini. Phiên P1-B xác minh được: **tài liệu chính thức của Anthropic nêu có tính năng structured outputs (`output_config.format` với JSON Schema)** **[ĐÃ XÁC MINH qua tìm kiếm tài liệu]**; chưa xác minh tên model/giá cụ thể cho các ứng viên → Q-06.
- Tiêu chí chọn cuối (so sánh trên bộ FEN mẫu): (a) tuân thủ schema không cần retry, (b) tỷ lệ khẳng định không có nguồn (đo bởi validator), (c) chi phí/request, (d) độ trễ, (e) chất lượng văn phong theo đối tượng người dùng.

### 7.3 Thiết kế lớp `LLMProvider` `[PROPOSED]`
```python
# MÔ TẢ GIAO DIỆN — không phải code triển khai
class LLMProvider(Protocol):
    def generate(self, request: ExplanationRequest) -> ExplanationResponse: ...

ExplanationRequest:  system_prompt, evidence_json (str), output_schema (JSON Schema),
                     max_output_tokens, temperature, language
ExplanationResponse: parsed (dict|None), raw_text, usage{input_tokens,output_tokens},
                     provider, model, latency_ms, error|None
```
Nguyên tắc:
1. Adapter mỗi nhà cung cấp (`AnthropicProvider`, `OpenAIProvider`…) chỉ dịch request/response; **prompt, schema, validator nằm ngoài adapter**.
2. Cấu hình provider/model/temperature qua config, không hard-code.
3. Nếu nhà cung cấp không hỗ trợ structured output gốc → fallback "yêu cầu JSON + parse + validate + retry ≤ 1".
4. Có `FakeProvider` trả kết quả cố định để test.
5. Ghi `usage` để theo dõi chi phí (§15).

### 7.4 Kiểm soát hallucination (3 lớp) `[PROPOSED]`
1. **Hạn chế đầu vào:** LLM chỉ thấy Evidence Package; prompt cấm dùng kiến thức cờ ngoài package; yêu cầu mỗi câu khẳng định kèm `evidence_ids`.
2. **Hạn chế đầu ra:** output là JSON theo schema (`claims[]` mỗi claim có `text` + `evidence_ids`), `temperature` thấp.
3. **Kiểm tra sau (MVP tối thiểu, tất định):** (a) mọi `evidence_id` tồn tại; (b) mọi nước đi trích (SAN/UCI) thuộc tập nước trong package; (c) mọi số eval/độ sâu khớp package; (d) không có tên motif ngoài danh sách đã phát hiện. Vi phạm → retry 1 lần với thông báo lỗi, vẫn lỗi → trả bản giải thích *mẫu* ghép từ evidence (không qua LLM) và đánh dấu. Kiểm chứng ngữ nghĩa sâu hơn (câu có thật sự được evidence ủng hộ?) là **Stage 2**.

*Giới hạn trung thực:* lớp 3 chỉ bắt được nhóm lỗi có thể đối chiếu máy; một câu diễn giải sai nghĩa nhưng dùng đúng ID/nước vẫn lọt → rủi ro R-03 ở §18.

---

## 8. Evidence Data Schema

### 8.1 Nguyên tắc thiết kế
1. **Mỗi bản ghi có `id` ổn định và `source`** ∈ {`input`, `engine`, `rules` (python-chess), `heuristic` (luật tự viết)}.
2. **Phân tầng độ tin cậy** `confidence`: `exact` (suy ra từ luật cờ, ví dụ bắt quân/chiếu) · `engine` (do Stockfish ở depth đã nêu) · `heuristic` (luật xấp xỉ, có thể sai).
3. **Tách "dữ kiện" khỏi "diễn giải":** package chỉ chứa dữ kiện + nhãn có điều kiện; không chứa câu kết luận kiểu "nước này mạnh". Quyết định "nước hay vì…" là việc của LLM *dựa trên* dữ kiện và bị validator kiểm tra.
4. **Một nguồn sự thật:** package đủ để dựng lại mọi thứ LLM được phép nói; LLM không có kênh khác.
5. **Có `schema_version`**, trường mới thêm = tương thích ngược.
6. **Không đưa dữ liệu chưa tính được:** tính năng chưa triển khai thì *vắng mặt* (hoặc `null` + `status:"not_computed"`), không đoán.

### 8.2 Cấu trúc cấp cao
```
EvidencePackage
 ├─ schema_version
 ├─ meta            (engine name/version, depth, multipv, threads, library versions, thời điểm)
 ├─ input           (fen đã chuẩn hóa, side_to_move, fullmove)
 ├─ root_position   (material, features gốc)            [rules/heuristic]
 ├─ candidates[]    (PV #1..N: move, eval, pv)          [engine]
 │    └─ line → steps[] (từng nước PV: SAN/UCI, FEN sau, captured, check, ...)   [rules]
 ├─ best_line_id
 ├─ deltas[]        (thay đổi đặc điểm theo từng step của PV chính)   [rules/heuristic]
 ├─ tactics[]       (motif phát hiện, kèm chứng cứ ô/quân)            [rules/heuristic]
 ├─ comparisons[]   (best vs thay thế: chênh eval)                    [engine]
 ├─ limitations[]   (những thứ KHÔNG được khẳng định)
 └─ evidence_index  (id → mô tả ngắn, để validator tra)
```

### 8.3 Ví dụ minh họa
> **Minh họa định dạng.** FEN là thế cờ có thật (sau 1.e4 e5 2.Qh5 Nc6 3.Bc4 Nf6, Trắng chiếu hết bằng Qxf7#). Giá trị engine (`depth`, `nodes`, thứ tự candidate) là **giả lập**, KHÔNG phải kết quả chạy thật vì P1-B không chạy Stockfish. Phần quân/ô được suy luận tay từ luật cờ; cần kiểm bằng test khi triển khai.

```json
{
  "schema_version": "0.1-proposed",
  "meta": {
    "engine": {"name": "Stockfish 19", "depth_limit": 18, "multipv": 3, "threads": 1, "hash_mb": 128},
    "libraries": {"python_chess": "<ghi lúc chạy>"},
    "deterministic_config": true
  },
  "input": {
    "fen": "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
    "side_to_move": "white",
    "validation": {"status": "ok", "legal_moves_count": "<tính lúc chạy>", "source": "rules"}
  },
  "root_position": {
    "id": "E-ROOT",
    "source": "rules",
    "confidence": "exact",
    "material": {"white_cp_scale": 39, "black_cp_scale": 39, "balance": 0, "scale": "P1 N3 B3 R5 Q9"},
    "in_check": false
  },
  "candidates": [
    {
      "id": "L1",
      "rank": 1,
      "source": "engine",
      "confidence": "engine",
      "depth": 18,
      "eval": {"type": "mate", "moves": 1, "pov": "white", "white_view": "mate_in_1_for_white"},
      "first_move": {"uci": "h5f7", "san": "Qxf7#"},
      "steps": [
        {
          "id": "L1.S1",
          "ply": 1,
          "source": "rules",
          "confidence": "exact",
          "mover": "white",
          "move": {"uci": "h5f7", "san": "Qxf7#", "piece": "queen", "from": "h5", "to": "f7"},
          "captured": {"piece": "pawn", "square": "f7"},
          "gives_check": true,
          "is_checkmate": true,
          "fen_after": "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"
        }
      ]
    },
    {"id": "L2", "rank": 2, "source": "engine", "confidence": "engine", "depth": 18,
     "eval": {"type": "cp", "value": 0, "pov": "white", "note": "ví dụ giả lập"},
     "first_move": {"uci": "d2d3", "san": "d3"}, "steps": []}
  ],
  "best_line_id": "L1",
  "deltas": [
    {
      "id": "D1.S1.material",
      "step_ref": "L1.S1",
      "feature": "material_balance",
      "source": "rules",
      "confidence": "exact",
      "before": 0, "after": 1, "change": "+1 (pawn captured)"
    },
    {
      "id": "D1.S1.king_safety",
      "step_ref": "L1.S1",
      "feature": "enemy_king_escape_squares",
      "source": "rules",
      "confidence": "exact",
      "before": 1, "after": 0,
      "details": "Số ô vua đen có thể đi tới (tay suy luận: trước chỉ có e7; sau Qxf7 thì e7 bị hậu khống chế); cần tính thật bằng code và test"
    }
  ],
  "tactics": [
    {
      "id": "T1",
      "motif": "checkmate",
      "step_ref": "L1.S1",
      "source": "rules",
      "confidence": "exact",
      "verification": "board.is_checkmate() == true sau nước đi",
      "squares": {"attacker": "f7", "target_king": "e8"}
    },
    {
      "id": "T2",
      "motif": "capture_undefended_by_king",
      "step_ref": "L1.S1",
      "source": "rules",
      "confidence": "exact",
      "details": "f7 được Bc4 bảo vệ nên vua đen không bắt lại được quân hậu"
    }
  ],
  "comparisons": [
    {"id": "C1", "source": "engine", "confidence": "engine",
     "best_line": "L1", "alt_line": "L2", "note": "L1 là chiếu hết ép buộc; L2 không"}
  ],
  "limitations": [
    "Không có dữ liệu về biến thể ngoài MultiPV=3.",
    "Motif ghi confidence=heuristic không được trình bày như sự thật chắc chắn."
  ],
  "evidence_index": ["E-ROOT","L1","L1.S1","D1.S1.material","D1.S1.king_safety","T1","T2","C1"]
}
```

**Schema đầu ra của LLM `[PROPOSED]`** (để validate):
```json
{
  "best_move_san": "Qxf7#",
  "summary": "…",
  "claims": [
    {"text": "…", "evidence_ids": ["T1", "L1.S1"]}
  ],
  "caveats": ["…"]
}
```
Câu trả lời cho người dùng được *render* từ output này (ghép `summary` + `claims`); độ dài/văn phong theo Q-02/Q-03.

**Công cụ triển khai:** Pydantic v2 mô hình hóa + xuất JSON Schema để (a) validate package trước khi gửi, (b) làm `output_schema` cho LLM, (c) test snapshot.

---

## 9. Position Delta Analyzer Design

Phiên bản tối thiểu cho MVP `[PROPOSED]`: so sánh `board_before` và `board_after` của **từng nước trong PV chính** (không phân tích mọi PV).

### 9.1 Phân loại đặc điểm
| Đặc điểm | Cách lấy | Phân loại | MVP? |
|---|---|---|---|
| Thay đổi quân số & giá trị quân (bắt quân, phong cấp) | Đếm quân trên bàn, thang 1/3/3/5/9 | **Tính trực tiếp** | **Có** |
| Chiếu / chiếu hết / hết nước | `is_check`, `is_checkmate`, `is_stalemate` | **Tính trực tiếp** | **Có** |
| Quân bị bắt, bắt bằng quân nào | `board.piece_at`, `is_capture`, en passant | **Tính trực tiếp** | **Có** |
| Số nước đi hợp lệ (mobility) của hai bên | `legal_moves.count()` (đổi lượt bằng null move cho bên kia, chỉ khi không bị chiếu) | **Tính trực tiếp** (có lưu ý kỹ thuật) | Có (tùy chọn, ít nhạy) |
| Kiểm soát trung tâm (d4/e4/d5/e5) | Đếm `attackers` mỗi bên lên ô | **Tính trực tiếp** (số liệu), diễn giải = heuristic | Có |
| Vua an toàn hơn? | Số ô thoát vua, số quân tấn công vùng quanh vua, lá chắn tốt, quyền nhập thành | Số liệu: **tính trực tiếp**; kết luận "an toàn hơn": **heuristic** | Mức số liệu thô: Có; không đưa kết luận |
| Quân bị ghim / bị đe dọa / treo (không được bảo vệ) | `is_pinned`, `attackers`/số bảo vệ | **Tính trực tiếp** (ghim tuyệt đối); "treo" = so số tấn công/bảo vệ → **heuristic** (không phải SEE đầy đủ) | Ghim tuyệt đối + quân đang bị tấn công: Có |
| Đường tấn công được mở ra (đường chéo/cột/hàng) | So `attacks` của quân trượt trước/sau | **Cần phân tích chiến thuật** | Một phần (qua discovered attack) |
| Hoạt động quân (piece activity), cột mở, tốt cô lập/chồng/thông | Đếm đặc trưng cấu trúc | **Tính trực tiếp** (từng cái) nhưng *giá trị chiến lược* cần engine | Hoãn Stage 2 |
| Ô yếu, mục tiêu chiến thuật, "thế cờ tốt hơn vì…" | Đòi hỏi đánh giá vị trí | **Cần engine đánh giá** | Hoãn |
| So sánh nhiều biến (M5) | Nhiều PV, so delta | **Cần phân tích chiến thuật + engine** | Hoãn Stage 2 |
| Giải thích kế hoạch dài hạn, tính chất thế cờ trừu tượng | Không có phương pháp tin cậy | **Chưa cần triển khai ở MVP** | Không |

### 9.2 Đầu ra
Danh sách `deltas[]` (xem §8): mỗi bản ghi = `feature`, `before`, `after`, `source`, `confidence`. Delta **không** chứa lời kết luận; LLM chỉ được diễn đạt "con số đổi từ X sang Y".

### 9.3 Cảnh báo
- "Material" ở giữa PV khi có trao đổi quân cần đọc **cả chuỗi** (Qxf7 rồi bị bắt lại?). Delta theo từng ply + tổng cuối PV; không kết luận "thắng quân" chỉ từ một ply.
- Mọi hàm delta cần test bằng thế cờ gán nhãn tay (Stage 1: vài chục; benchmark: Stage 2).

---

## 10. Tactical Detector Design

### 10.1 Phân loại motif
| Motif | Cách nhận diện | Mức | MVP? | Cơ chế kiểm chứng đề xuất |
|---|---|---|---|---|
| Check / Checkmate | `gives_check`, `is_checkmate` | Luật trực tiếp, `exact` | **Có** | Chính là kết quả của thư viện luật; test bằng thế cờ biết trước |
| Capture (bao gồm en passant, phong cấp bắt) | `is_capture`, quân bị bắt | Luật trực tiếp, `exact` | **Có** | Như trên |
| Promotion | `move.promotion` | Luật trực tiếp, `exact` | **Có** | Như trên |
| Mate threat | Sau nước đi, nếu đối thủ "pass" (null move, chỉ khi không bị chiếu), bên đi có mate-in-1 không | Luật trực tiếp (tìm kiếm 1 ply), `exact` nhưng định nghĩa phải chốt | Có, mức mate-in-1 | Test + xác nhận bằng engine ở depth thấp khi đáng ngờ |
| Double attack / Fork (quân vừa đi tấn công ≥2 mục tiêu "đáng giá": quân lớn hơn hoặc không được bảo vệ, hoặc vua) | `board.attacks(sq)` từ ô đến; lọc mục tiêu theo giá trị/bảo vệ | Luật + ngưỡng → `heuristic` | **Có** (phiên bản đơn giản: Mã/Tốt/Hậu fork) | Kiểm tay bằng bộ thế cờ có nhãn; ghi rõ định nghĩa |
| Pin | Ghim tuyệt đối: `is_pinned`/`pin`. Ghim tương đối (quân đứng trước quân giá trị hơn): quét tia | Tuyệt đối: `exact`; tương đối: `heuristic` | **Chỉ ghim tuyệt đối** ở MVP | Test thế cờ ghim kinh điển |
| Skewer | Quét tia từ quân trượt: quân giá trị cao đứng trước, quân khác sau | Cần xử lý tia → `heuristic` | **Hoãn** (Stage 2) | Cần bộ nhãn |
| Discovered attack / discovered check | So tấn công của quân trượt phía sau trước/sau khi quân chắn rời đi | Luật + so sánh → `heuristic` (discovered check: `exact` vì check do luật) | Discovered check: có; discovered attack: hoãn | Test |
| Hanging piece / quân treo | Số tấn công > số bảo vệ (không phải SEE đầy đủ) | `heuristic` | Chỉ ghi "bị tấn công, không có quân bảo vệ" | Test |
| Sacrifice (hy sinh) | Mất vật chất ngắn hạn nhưng engine eval tốt | Cần engine + so sánh | **Hoãn** | Dựa vào eval engine, không tự khẳng định |
| Back-rank mate, smothered mate… | Pattern chiếu hết cụ thể | Luật + pattern | Hoãn | — |
| Deflection, decoy, overloading, zwischenzug, x-ray | Cần phân tích sâu/engine | **Chưa cần triển khai ở MVP** | Không | — |

### 10.2 Nguyên tắc `[PROPOSED]`
1. **Không tuyên bố "nhận diện chính xác" khi chưa có kiểm chứng.** Mỗi detector có: định nghĩa văn bản, test thế cờ dương/âm, và nhãn `confidence`.
2. Detector chỉ chạy trên các step của **PV chính** (và có thể nước đầu của PV #2–#3 cho so sánh) — không quét toàn thế cờ.
3. Detector `heuristic` đưa vào Evidence với `confidence:"heuristic"`; prompt yêu cầu LLM dùng ngôn ngữ thận trọng ("có vẻ", "có thể") cho mức này, hoặc bỏ qua nếu PO muốn chỉ dùng `exact`/`engine` (Q-08).
4. Thiếu motif ≠ khẳng định không có motif: `limitations[]` ghi "danh sách motif được kiểm tra: …", LLM không được nói "không có đòn chiến thuật nào khác".
5. Độ phủ/độ chính xác từng detector đo ở Stage 2 (chưa cam kết con số).

---

## 11. Overall Architecture

### 11.1 Đơn giản hóa so với 6 module `[PROPOSED]`
| Module cũ | Đề xuất | Trạng thái MVP |
|---|---|---|
| M1 Stockfish Output | **EngineAdapter** | Cần ngay |
| M2 Position Reconstructor | Thành phần trong **Evidence Builder** (`reconstructor`) | Cần ngay |
| M3 Position Delta Analyzer | `delta` trong Evidence Builder | Cần ngay (mức §9) |
| M4 Tactical Detector | `tactics` trong Evidence Builder | Cần ngay (mức §10) |
| M5 Variation Analyzer | — | **Hoãn** Stage 2 (MVP chỉ so điểm số MultiPV) |
| M6 Explanation | **Explanation Service** (prompt + provider + grounding validator) | Cần ngay |
| (mới) | **Input Validator**, **Orchestrator/CLI** | Cần ngay |

Lý do gộp M2–M4: cả ba dùng chung chuỗi `Position` (board trước/sau) và cùng viết vào một schema; tách thành tiến trình/service riêng chỉ thêm độ phức tạp. Trong code vẫn là các hàm/module riêng, test độc lập.

### 11.2 Sơ đồ thành phần
```mermaid
flowchart LR
    U([Người dùng / CLI]) -->|FEN| ORCH[Orchestrator]
    ORCH --> VAL[Input Validator<br/>python-chess]
    VAL -->|Board hợp lệ| ENG[EngineAdapter<br/>Stockfish UCI]
    ENG -->|best move, MultiPV, PV, eval| EB
    subgraph EB[Evidence Builder]
        REC[Reconstructor<br/>áp PV lên board]
        DEL[Delta Analyzer]
        TAC[Tactical Detector]
        REC --> DEL
        REC --> TAC
    end
    EB -->|EvidencePackage JSON| EXP
    subgraph EXP[Explanation Service]
        PR[Prompt + Schema]
        LP[LLMProvider<br/>adapter]
        GV[Grounding Validator]
        PR --> LP --> GV
    end
    GV -->|đạt| ORCH
    GV -.->|không đạt: retry 1 lần / fallback mẫu| LP
    ORCH -->|văn bản| U
    LP -. HTTPS .-> LLM[(LLM API)]
    ENG -. process .-> SF[(stockfish binary)]
```

### 11.3 Trách nhiệm & hợp đồng
| Thành phần | Trách nhiệm | Input | Output | Phụ thuộc | Cần ngay? |
|---|---|---|---|---|---|
| Input Validator | Parse + kiểm tra FEN, phát hiện thế cờ kết thúc | `str` FEN | `chess.Board` hoặc `ValidationError` | python-chess | Có |
| EngineAdapter | Quản lý tiến trình, phân tích, chuẩn hóa kết quả | Board, cấu hình | `EngineResult` (candidates, meta) hoặc lỗi | Stockfish, python-chess | Có |
| Reconstructor | Áp từng nước PV, tạo board/FEN từng step, SAN, bắt quân, chiếu | Board gốc + PV | `steps[]` | python-chess | Có |
| Delta Analyzer | Tính delta đặc điểm giữa các board | steps | `deltas[]` | Reconstructor | Có (tối thiểu) |
| Tactical Detector | Phát hiện motif theo bảng §10 | steps | `tactics[]` | Reconstructor | Có (tối thiểu) |
| Evidence Builder | Ghép + gán id + validate schema | Các output trên | `EvidencePackage` | Pydantic | Có |
| Explanation Service | Sinh lời giải thích có dẫn chứng + kiểm tra | `EvidencePackage` | `Explanation` hoặc fallback | LLMProvider | Có |
| Grounding Validator | Kiểm tra tất định đầu ra LLM | Explanation + package | pass/fail + lý do | — | Có (mức tối thiểu) |
| Variation Analyzer (M5) | So sánh nhiều biến | package | `comparisons` mở rộng | — | **Hoãn** |
| Orchestrator/CLI | Điều phối, xử lý lỗi, định dạng văn bản | FEN | Văn bản kết quả | Tất cả | Có |

---

## 12. Data Flow

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant O as Orchestrator
    participant V as Input Validator
    participant E as EngineAdapter
    participant B as Evidence Builder
    participant X as Explanation Service
    participant L as LLM API
    U->>O: FEN
    O->>V: validate(FEN)
    alt FEN sai / thế cờ kết thúc
        V-->>O: lỗi có mã
        O-->>U: thông báo lỗi (văn bản)
    else hợp lệ
        V-->>O: Board
        O->>E: analyse(Board, depth, multipv)
        E-->>O: EngineResult (best, PVs, eval, version)
        O->>B: build(Board, EngineResult)
        B-->>O: EvidencePackage (schema-validated)
        O->>X: explain(package)
        X->>L: prompt + package + output schema
        L-->>X: JSON claims
        X->>X: grounding validate
        alt không đạt
            X->>L: retry 1 lần (kèm lỗi)
            L-->>X: JSON claims
        end
        alt vẫn không đạt / LLM lỗi
            X-->>O: giải thích mẫu từ evidence (đánh dấu fallback)
        else đạt
            X-->>O: Explanation
        end
        O-->>U: Nước đi + giải thích
    end
```

**Xử lý lỗi (mỗi chỗ trả thông báo văn bản `[PROPOSED]`):** FEN không hợp lệ; thế cờ không còn nước đi; engine không khởi động/timeout; package không qua schema (lỗi nội bộ); LLM lỗi mạng/rate limit/vượt hạn mức; output không qua validator → fallback. Nếu LLM không khả dụng, vẫn trả **nước đi + dữ kiện** (graceful degradation) — cần PO đồng ý (Q-13).

---

## 13. Testing Strategy

### 13.1 Stage 1 — kiểm thử chức năng cơ bản `[PROPOSED]`
| Mục | Loại test | Nội dung | Công cụ |
|---|---|---|---|
| Kiểm tra FEN | Unit | FEN hợp lệ (khởi đầu, giữa ván, tàn cuộc, có en passant/nhập thành); FEN sai (thiếu trường, ký tự lạ, 2 vua trắng, tốt ở hàng 8, vua bị chiếu sai lượt, rỗng, quá dài) → mã lỗi đúng | pytest, parametrize |
| Nước đi hợp lệ | Unit | Best move của engine luôn ∈ `legal_moves`; UCI↔SAN khứ hồi | pytest |
| Thế cờ kết thúc | Unit | Chiếu hết / hòa bí → thông báo, **không gọi engine** | pytest |
| Giao tiếp Stockfish | Integration (cần binary) | Khởi động/đóng sạch (không rò process); MultiPV trả đủ N dòng; mate score parse đúng; timeout xử lý; thế mate-in-1 → `mate 1` | pytest marker `integration` |
| Tái dựng vị trí | Unit | Chuỗi PV tay → FEN từng step khớp danh sách FEN **tính độc lập** (viết tay/từ nguồn tham chiếu khác thư viện) | pytest + fixtures |
| Delta/Tactics | Unit | Từng detector: ≥1 thế cờ dương, ≥1 thế cờ âm do người xác nhận (vài chục thế, **chưa phải benchmark**) | pytest |
| Schema | Unit | Package hợp lệ với JSON Schema; trường bắt buộc/`source`/`confidence` luôn có; id duy nhất; mọi `step_ref` trỏ tồn tại | pytest + Pydantic |
| Dữ liệu gửi LLM | Unit | Prompt chứa đủ package; không chứa dữ kiện ngoài package; snapshot test prompt | pytest + snapshot |
| Grounding Validator | Unit | Output giả có nước lạ/ID lạ/eval lệch → bị bắt | pytest + `FakeProvider` |
| Hệ thống trả kết quả | E2E (bán thủ công) | Bộ FEN mẫu nhỏ (PRD §10.3) chạy CLI với LLM thật → có best move + giải thích; kiểm tay | script + review người |
| Tất định | Integration | Chạy 2 lần cùng FEN/cấu hình → Evidence Package giống nhau (trừ `meta.timestamp`) | pytest |

Nguyên tắc: unit test **không** gọi mạng hay Stockfish; LLM luôn mock (`FakeProvider`) trong CI; test LLM thật là thủ công/được đánh dấu riêng (tốn tiền, không tất định).

### 13.2 Stage 2 — *không* làm ở Stage 1
Benchmark engine-vs-ground-truth trên bộ lớn; đo precision/recall từng detector; đo tỷ lệ hallucination với kiểm chứng ngữ nghĩa; đánh giá chất lượng giải thích (người chấm / LLM-as-judge); so sánh provider/model; đo độ trễ & chi phí ở quy mô. Tiêu chí ngưỡng do PO quyết định (Q-14). Stage 1 chỉ trả lời "chạy đúng và không hỏng", không trả lời "giải thích tốt đến đâu".

---

## 14. Deployment Considerations `[PROPOSED]`

| Chủ đề | Đề xuất MVP | Ghi chú |
|---|---|---|
| Chạy ở đâu | Máy dev / container Linux | Không cần server nếu chỉ CLI |
| Đóng gói | Python venv/lockfile; Dockerfile là tùy chọn (Q-05) | Container hóa giúp ghim binary Stockfish |
| Stockfish binary | Tải bản chính thức theo kiến trúc CPU, ghim version + checksum; đường dẫn qua config | Có nhiều bản build (AVX2/BMI2…) — chọn theo CPU máy chạy **[CHƯA XÁC MINH chi tiết SF19]**; bản universal có thể giải quyết |
| Secrets | API key LLM qua biến môi trường; không commit | Không tạo key trong P1-B |
| Mạng | Cần outbound HTTPS tới nhà cung cấp LLM | Nếu môi trường hạn chế, cần allowlist host |
| Quan sát | Log có cấu trúc: depth, thời gian engine, token, thời gian LLM, kết quả validator | Phục vụ chi phí §15 |
| Đồng thời | MVP: 1 request mỗi lần; mỗi request 1 tiến trình engine | Nếu API: giới hạn số tiến trình theo số lõi; pool ở Stage sau |
| Cấp phép | Kiểm tra GPL (Stockfish, python-chess) nếu phân phối | Q-12 |

---

## 15. Cost Considerations

> **Không có đơn giá nào được xác minh** (xem §7). Phần dưới là *mô hình chi phí* và các đòn bẩy; con số đơn giá phải lấy từ trang giá chính thức khi PO chọn provider.

**Công thức mỗi request:**
`Chi phí LLM = (token_vào × giá_vào) + (token_ra × giá_ra)`; nếu retry: nhân thêm `(1 + tỷ_lệ_retry)`.

**Ước lượng độ lớn token `[GIẢ ĐỊNH, cần đo thực tế]`:**
| Thành phần | Ước tính |
|---|---|
| System prompt + schema | ~0.5–1k token |
| Evidence Package (MultiPV=3, PV ≤ 8 ply, vài delta/tactic) | ~1–3k token (nén JSON: bỏ trường rỗng, FEN chỉ ở các step cần thiết) |
| Output (summary + ~3–6 claims) | ~200–600 token |

→ cỡ **vài nghìn token vào, vài trăm token ra / request**: rất nhỏ; ở hạng model "cân bằng" chi phí/request thường ở mức rất thấp so với nhu cầu của người dùng, nhưng không nêu số vì chưa xác minh.

**Đòn bẩy giảm chi phí:**
1. Nén package (chỉ gửi delta/tactic liên quan PV chính).
2. Chọn model theo bậc (nhỏ → cân bằng) dựa trên đo ở Stage 2.
3. Prompt caching của nhà cung cấp cho phần system prompt cố định **[CHƯA XÁC MINH khả dụng/điều kiện mỗi nhà cung cấp]**.
4. Cache theo khóa `(FEN chuẩn hóa, cấu hình engine, phiên bản prompt/model)` — cùng input không gọi lại LLM.
5. Giới hạn `max_output_tokens` và số retry.

**Chi phí khác:**
| Hạng mục | Mức dự kiến |
|---|---|
| Stockfish | 0 phí giấy phép; CPU local; depth 18–20 một vị trí thường vài giây–**[CHƯA XÁC MINH trên phần cứng đích]** |
| Hạ tầng (CLI) | ≈ 0 |
| Hạ tầng (API/web, nếu làm sau) | VM nhỏ/container; đồng thời bị chặn bởi lõi CPU (Stockfish) |
| Công sức dev | Chi phí lớn nhất là Stage 2 (đánh giá), không phải gọi API |
| Test CI | LLM mock → 0; test LLM thật chạy thủ công |

---

## 16. Technology Decision Matrix

Điểm đánh giá định tính 1–5 (5 = tốt nhất) theo tiêu chí liên quan MVP; **là ý kiến của kiến trúc sư, không phải đo đạc**. Kết luận nằm ở cột cuối.

| Hạng mục | Phương án | Tích hợp | Hệ sinh thái cờ | Tốc độ làm MVP | Chi phí | Mở rộng | Rủi ro chính | **Kết luận** |
|---|---|---|---|---|---|---|---|---|
| Ngôn ngữ | **Python** | 5 | 5 | 5 | 5 | 4 | Hiệu năng batch | **Chọn** |
| | TypeScript | 3 | 3 | 4 | 5 | 4 | Phải tự viết nhiều phân tích | Dự phòng nếu PO muốn web JS |
| | Rust | 3 | 4 | 2 | 5 | 5 | Chi phí dev | Không cho MVP |
| Giao diện | **CLI + lõi thư viện** | — | — | 5 | 5 | 4 | Chưa phục vụ người dùng không kỹ thuật | **Chọn** (chờ Q-05) |
| | FastAPI | — | — | 4 | 4 | 5 | Cần host | Bước sau |
| | Web app đầy đủ | — | — | 2 | 3 | 5 | Làm UI khi chưa biết người dùng | Hoãn |
| Engine | **Stockfish binary + UCI** | 5 | — | 4 | 5 | 4 | GPL, cài binary | **Chọn** |
| | Tự viết UCI | 3 | — | 2 | 5 | 3 | Lỗi parse | Không |
| | Wrapper PyPI | 4 | — | 5 | 5 | 2 | Bảo trì, che chi tiết | Không |
| | Cloud eval | 3 | — | 4 | 3 | 2 | Phụ thuộc, không tất định | Không |
| Thư viện cờ | **python-chess** | 5 | 5 | 5 | 5 | 4 | GPL | **Chọn** |
| | Tự viết luật | — | 1 | 1 | 5 | 2 | Lỗi luật | **Không** |
| LLM | Nhóm 1–2 qua adapter | 5 | — | 5 | 4 | 5 | Hallucination, phụ thuộc | **Chọn kiến trúc**; model: PO (Q-06) |
| | Nhóm 3 (mạnh nhất) | 5 | — | 5 | 2 | 5 | Chi phí vô ích | Chỉ khi Stage 2 chứng minh cần |
| | Tự host | 2 | — | 2 | 3 | 3 | Hạ tầng + chất lượng | Hoãn |
| Schema/validate | **Pydantic v2** | 5 | — | 5 | 5 | 5 | Thêm dependency | **Chọn** |
| | dataclass + jsonschema | 4 | — | 3 | 5 | 4 | Nhiều boilerplate | Dự phòng |
| Test | **pytest** | 5 | — | 5 | 5 | 5 | — | **Chọn** |

---

## 17. Recommended Technology Stack `[PROPOSED — chờ PO]`

| Hạng mục | Khuyến nghị | Phiên bản | Trạng thái xác minh |
|---|---|---|---|
| Ngôn ngữ | Python | 3.12+ (xác định lại theo yêu cầu tối thiểu của python-chess) | CHƯA XÁC MINH |
| Chess engine | Stockfish (binary, UCI) | 19 (ghim bản stable) | ĐÃ XÁC MINH (blog chính thức qua tìm kiếm) |
| Thư viện cờ & UCI | python-chess | version mới nhất khi cài (đã thấy docs ≥1.9; chưa xác nhận bản hiện hành) | CHƯA XÁC MINH |
| Schema/validation | Pydantic v2 | — | CHƯA XÁC MINH |
| LLM access | Interface `LLMProvider` + 1 adapter; structured output JSON | provider/model: Q-06 | Tính năng structured outputs của Anthropic: ĐÃ XÁC MINH; model/giá: CHƯA |
| CLI | `argparse` (không dependency) hoặc Typer | — | Chưa quyết |
| Test | pytest | — | CHƯA XÁC MINH |
| Lint/format/type | ruff + mypy (hoặc pyright) | — | Gợi ý; Q-15 |
| Quản lý dependency | `uv` hoặc pip + lockfile | — | Gợi ý; Q-15 |
| Lưu trữ | Không dùng database ở MVP (không có yêu cầu lưu) | — | Gợi ý |

Chi phí dependency mới: khi PO duyệt mới cài (P1-B không cài gì).

---

## 18. Open Questions for PO

| ID | Câu hỏi | Khuyến nghị của kiến trúc sư | Ảnh hưởng nếu trì hoãn |
|---|---|---|---|
| Q-01 | Phê duyệt Python làm ngôn ngữ? | Có | Chặn mọi triển khai |
| Q-02 | Đối tượng người dùng (newbie / lâu năm)? | Chọn 1 để thiết kế prompt | Không chốt được prompt, độ dài, thuật ngữ |
| Q-03 | Ngôn ngữ giải thích (Việt/Anh/khác) và độ dài mong muốn? | Đặt `language` là tham số cấu hình; mặc định theo PO | Prompt & test |
| Q-04 | Phê duyệt kiến trúc đơn giản hóa (Validator → Engine → Evidence Builder[M2+M3+M4] → Explanation; hoãn M5)? | Có | Phase 2+ không bắt đầu được |
| Q-05 | Giao diện MVP: CLI hay API/Web? Có cần container? | CLI + lõi thư viện | Quyết định đóng gói |
| Q-06 | Nhà cung cấp & hạng model LLM; có chấp nhận gửi FEN ra API ngoài? | Bắt đầu hạng cân bằng/nhỏ qua adapter, đo ở Stage 2; PO chọn nhà cung cấp | Không có adapter đầu tiên |
| Q-07 | Phạm vi Tactical Detector MVP: check/capture/promotion/mate-in-1/fork đơn giản/ghim tuyệt đối/discovered check — đồng ý? Hoãn skewer, discovered attack, sacrifice? | Đồng ý | Phạm vi Phase 5 |
| Q-08 | Có cho LLM dùng bằng chứng `heuristic`, hay chỉ `exact`/`engine`? | Cho dùng nhưng bắt buộc ngôn ngữ thận trọng | Prompt + validator |
| Q-09 | Tham số engine: depth (đề xuất 18–20), MultiPV (đề xuất 3), PV tối đa ply, tất định (Threads=1)? | Như đề xuất | Chất lượng vs thời gian |
| Q-10 | Ngưỡng thời gian phản hồi và ngân sách chi phí/request? | PO nêu số | Chọn depth/model |
| Q-11 | Chính sách FEN lỏng (thiếu số nước/halfmove): từ chối hay chuẩn hóa? | Chuẩn hóa nếu 4 trường đầu hợp lệ, ghi cảnh báo | Hành vi validator |
| Q-12 | Kế hoạch phân phối/thương mại hóa? (GPL của Stockfish & python-chess) | Cần xác nhận pháp lý nếu phân phối đóng | Có thể buộc đổi stack |
| Q-13 | Khi LLM lỗi/không đạt kiểm chứng: trả nước đi + dữ kiện (fallback) hay báo lỗi? | Fallback có đánh dấu | UX và validator |
| Q-14 | Tiêu chí chất lượng Stage 2 (ngưỡng hallucination, độ chính xác detector, cách chấm giải thích)? | Chốt trước Phase 5–7 | Không nghiệm thu được |
| Q-15 | Công cụ dev (uv/pip, ruff, mypy, CI)? Nơi chạy CI (có Stockfish binary không)? | Như §17 | Thiết lập repo |
| Q-16 | Có cần lưu/ghi log kết quả (DB, file) không? | Chỉ log file | Thiết kế dữ liệu |

### Rủi ro kỹ thuật chính (để PO nắm)
| ID | Rủi ro | Mức | Giảm nhẹ |
|---|---|---|---|
| R-1 | LLM diễn giải sai nghĩa dù dùng đúng ID/nước (validator tất định không bắt được) | Cao | Prompt chặt, claims có ID, Stage 2 kiểm chứng ngữ nghĩa, mức `heuristic` dùng thận trọng |
| R-2 | Detector heuristic (fork, "treo") báo sai/bỏ sót | Vừa | Định nghĩa rõ, test nhãn tay, gắn `confidence`, hoãn motif phức tạp |
| R-3 | Engine không tất định (đa luồng) | Vừa | Threads=1, depth cố định, test lặp |
| R-4 | Thông tin phiên bản/giá chưa xác minh (python-chess, SF19 binary, giá LLM) | Vừa | Kiểm tra khi chốt; ghi version vào meta |
| R-5 | Giấy phép GPL | Vừa–Cao nếu thương mại hóa | Q-12 |
| R-6 | Engine chỉ nói "nước nào tốt", không nói "vì sao" — chất lượng giải thích bị giới hạn bởi độ phủ của delta/tactics | Cao | Bắt đầu với bằng chứng rõ (mate/bắt quân/chiếu); mở rộng ở Stage 2; chấp nhận giải thích ngắn |
| R-7 | Vị trí tĩnh/chiến lược: không có motif chiến thuật nên giải thích nghèo | Vừa | `limitations[]`; không bịa kế hoạch dài hạn |
| R-8 | Phụ thuộc LLM API (lỗi, đổi model, rate limit) | Vừa | Adapter + fallback + ghim model version |

---

## Phụ lục — Nguồn đã tham khảo trong P1-B
- Stockfish 19 (blog chính thức): https://stockfishchess.org/blog/2026/stockfish-19/ — dùng để xác nhận bản stable hiện hành.
- Tài liệu python-chess, mục UCI/XBoard engine communication: https://python-chess.readthedocs.io/en/v1.3.1/engine.html — xác nhận API `analyse` có `multipv`; không xác nhận được phiên bản mới nhất.
- Tài liệu Anthropic về structured outputs: https://platform.claude.com/docs/en/build-with-claude/structured-outputs — xác nhận có JSON Schema output; không có đơn giá.
- Phần còn lại là kiến thức nền của kiến trúc sư, được đánh dấu **[CHƯA XÁC MINH]** ở chỗ liên quan.
