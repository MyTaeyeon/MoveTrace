# Benchmark TỔNG HỢP — test

**Nguồn dữ liệu: SYNTHETIC (sprite tự vẽ, KHÔNG phải chess.com).** THRESHOLDS_VERSION=`m0-0.1`. Ảnh: 198 (gate: 192).

## Chỉ số gate (không gồm nhóm stress)

- **Sai-mà-tự-tin (ô): 0** / 10496 ô đã đọc (mục tiêu 0)
- Ô đúng: 10133 (96.54%); uncertain: 363 (3.46%)
- Ô bị che >=30% mà vẫn trả nhãn đúng-tự-tin (trùng hợp, không có bằng chứng): 1
- Toàn bàn: {'ok_exact': 120, 'uncertain': 48, 'no_grid:no_board': 9, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 145, 'unknown': 23}
- Sai số lưới (px): {'n': 153, 'max': np.float64(4.0), 'mean': np.float64(0.5996732026143791), 'max_frac_cell': np.float64(0.05)}
- Thời gian/ảnh (s): {'median': 0.14186489449991768, 'p95': 0.2506895589999658, 'max': 0.648583895999991}

- Nguyên nhân uncertain: {'extra_ink': 32, 'low_margin': 21, 'low_iou': 80, 'color_ambiguous': 9, 'ring_nonuniform': 110, 'bg_mismatch': 110, 'color_shape_conflict': 1}
- Danh sách sai-mà-tự-tin: []

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn uncertain | ok-SAI | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 48 | 592 | 0 | 10 | 0 | 0 | 10/0/0 |
| blur | 16 | 0 | 24 | 872 | 11 | 3 | 0 | 0 | 11/3/0 |
| blur+manual_box | 2 | 0 | 26 | 102 | 0 | 2 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 24/0/0 |
| drag | 10 | 0 | 18 | 622 | 0 | 10 | 0 | 0 | 10/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 1 | 1023 | 15 | 1 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0/12/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup+manual_box | 6 | 0 | 191 | 193 | 0 | 6 | 0 | 0 | 6/0/0 |
| occlusion_small | 10 | 0 | 47 | 529 | 0 | 9 | 0 | 0 | 9/0/0 |
| occlusion_small+manual_box | 1 | 0 | 6 | 58 | 0 | 1 | 0 | 0 | 1/0/0 |
| scale | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 2 | 382 | 4 | 2 | 0 | 0 | 5/1/0 |
| small_cell+manual_box | 6 | 0 | 0 | 128 | 2 | 4 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 16/0/0 |
| stress_nearcolor_popup (stress, ngoài gate) | 6 | 6 | 3 | 375 | 1 | 3 | 2 | 0 | 6/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 6052 | · | · | · | · | · | · | · | · | · | · | · | · | 180 |
| **wP** | · | 964 | · | · | · | · | · | · | · | · | · | · | · | 59 |
| **wN** | · | · | 252 | · | · | · | · | · | · | · | · | · | · | 10 |
| **wB** | · | · | · | 249 | · | · | · | · | · | · | · | · | · | 15 |
| **wR** | · | · | · | · | 286 | · | · | · | · | · | · | · | · | 7 |
| **wQ** | · | · | · | · | · | 143 | · | · | · | · | · | · | · | 7 |
| **wK** | · | · | · | · | · | · | 157 | · | · | · | · | · | · | 7 |
| **bP** | · | · | · | · | · | · | · | 943 | · | · | · | · | · | 50 |
| **bN** | · | · | · | · | · | · | · | · | 233 | · | · | · | · | 11 |
| **bB** | · | · | · | · | · | · | · | · | · | 249 | · | · | · | 3 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 294 | · | · | 4 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 149 | · | 8 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 162 | 2 |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 6232 | 6052 | 180 | 0 |
| wP | 1023 | 964 | 59 | 0 |
| wN | 262 | 252 | 10 | 0 |
| wB | 264 | 249 | 15 | 0 |
| wR | 293 | 286 | 7 | 0 |
| wQ | 150 | 143 | 7 | 0 |
| wK | 164 | 157 | 7 | 0 |
| bP | 993 | 943 | 50 | 0 |
| bN | 244 | 233 | 11 | 0 |
| bB | 252 | 249 | 3 | 0 |
| bR | 298 | 294 | 4 | 0 |
| bQ | 157 | 149 | 8 | 0 |
| bK | 164 | 162 | 2 | 0 |

## Ô nhỏ (ngưỡng MIN_CELL_PX=24)

| cell px | trạng thái |
|---|---|
| 16 | too_small |
| 16 | too_small |
| 20 | too_small |
| 20 | too_small |
| 24 | too_small |
| 24 | too_small |
| 28 | uncertain |
| 28 | uncertain |
| 32 | ok |
| 32 | ok |
| 40 | ok |
| 40 | ok |

## Stress (ngoài gate): popup màu gần màu ô

- ô sai-mà-tự-tin: **6**, toàn bàn ok-SAI: 2 / 6 ảnh; chi tiết: [('test-stress_nearcolor_popup-0177', 'bB', 'empty', ''), ('test-stress_nearcolor_popup-0178', 'bB', 'empty', ''), ('test-stress_nearcolor_popup-0178', 'bQ', 'empty', 'tinted_bg'), ('test-stress_nearcolor_popup-0179', 'wB', 'empty', ''), ('test-stress_nearcolor_popup-0180', 'bN', 'empty', ''), ('test-stress_nearcolor_popup-0180', 'bB', 'empty', 'tinted_bg')]
