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
