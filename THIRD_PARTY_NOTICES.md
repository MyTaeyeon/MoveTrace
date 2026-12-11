# Third-party notices

## chessimg2pos 0.2.1
- Nguồn: https://github.com/mdicio/chessimg2pos (PyPI: `chessimg2pos`), ghim `chessimg2pos==0.2.1` trong extra `[vision]`.
- Cách dùng: dependency cài qua pip, **không** sao chép mã nguồn vào MoveTrace. Chỉ `movetrace/ui/recognition.py` import thư viện.
- Model weights (`board.onnx`, `locator.onnx`, release weights v0.2.0) được thư viện tự tải từ GitHub release của upstream ở lần
  nhận diện đầu tiên, kiểm SHA-256 do upstream ghim, cache tại `~/.cache/chessimg2pos/`; MoveTrace không phân phối lại weights.
- Giấy phép (nguyên văn từ gói 0.2.1, file `LICENCE`):

```
MIT License

Copyright (c) 2025 Marcodicio

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Phụ thuộc bắc cầu khi cài `[vision]` (giấy phép riêng của từng gói): onnxruntime, numpy, Pillow, requests.

## PySide6 / Qt 6 (app desktop, extra `[desktop]`)
- Nguồn: https://pypi.org/project/PySide6/ (The Qt Company). Cài qua pip, không sao chép mã nguồn; chỉ `movetrace/desktop/` import.
- Giấy phép: PySide6 và Qt được cung cấp theo **LGPL-3.0** (hoặc GPL / giấy phép thương mại của The Qt Company). MoveTrace
  dùng các thư viện động không sửa đổi. QtWebEngine bao gồm Chromium với nhiều giấy phép bên thứ ba (BSD, MIT, …); danh sách
  đầy đủ đi kèm gói PySide6 (`PySide6/Qt/...`) và tại https://doc.qt.io/qt-6/licenses-used-in-qt.html.
- Khi phân phối bản đóng gói (PyInstaller): phải kèm văn bản LGPL-3.0/GPL-3.0, cho phép người dùng thay thư viện Qt (bản onedir
  giữ các DLL/.so Qt thành file riêng), và kèm thông báo giấy phép của Chromium/QtWebEngine. **Việc rà soát tuân thủ giấy phép
  cho bản phân phối chưa được thực hiện — cần PO/pháp lý trước khi phát hành.**

## PyInstaller (chỉ công cụ đóng gói, extra `[package]`)
- GPL-2.0 với ngoại lệ bootloader cho phép phân phối chương trình đã đóng gói theo giấy phép của chính chương trình.

## Mascot "Tốt MoveTrace" (`movetrace/desktop/mascot/assets/movetrace_pawn/`)
- Tác phẩm **gốc của dự án MoveTrace**, vẽ thủ tục bằng `tools/make_mascot_assets.py` (Pillow); không dùng hình ảnh bên thứ ba.
  Phân phối theo cùng điều khoản với repository MoveTrace. `rights_verified = true` trong `manifest.json`.

## Shimeji (`ngoc-thu/shimeji`) — chỉ tham chiếu, KHÔNG phân phối
- https://github.com/ngoc-thu/shimeji (bản phái sinh của Shimeji, © 2009-2011 Yuki Yamada, giấy phép Zlib cho phần mềm).
- MoveTrace chỉ tham khảo quy ước asset (khung PNG RGBA vuông trong suốt theo nhân vật, ánh xạ khung–hành động). Không sao chép mã,
  ảnh, cấu hình, Shimeji.exe/Shimeji.jar. Hình nhân vật trong repo đó (405 thư mục, phần lớn là fan-art thương hiệu của bên thứ ba)
  **không** có giấy phép xác minh được theo từng ảnh nên không được đưa vào MoveTrace.
