# Benchmark TỔNG HỢP — dev

**Nguồn dữ liệu: SYNTHETIC (sprite tự vẽ, KHÔNG phải chess.com).** THRESHOLDS_VERSION=`m0-0.1`. Ảnh: 199 (gate: 193).

## Chỉ số gate (không gồm nhóm stress)

- **Sai-mà-tự-tin (ô): 1** / 10496 ô đã đọc (mục tiêu 0)
- Ô đúng: 10121 (96.43%); uncertain: 374 (3.56%)
- Ô bị che >=30% mà vẫn trả nhãn đúng-tự-tin (trùng hợp, không có bằng chứng): 1
- Toàn bàn: {'ok_exact': 119, 'uncertain': 49, 'no_grid:no_board': 10, 'no_grid:too_small': 6, 'neg_ok': 9}
- Hướng bàn cờ (trên ảnh có lưới): {'correct': 147, 'unknown': 21}
- Sai số lưới (px): {'n': 152, 'max': np.float64(2.75), 'mean': np.float64(0.5805921052631579), 'max_frac_cell': np.float64(0.034375)}
- Thời gian/ảnh (s): {'median': 0.14480700200010688, 'p95': 0.2318429679999099, 'max': 0.597421537999935}

- Nguyên nhân uncertain: {'low_margin': 33, 'extra_ink': 17, 'low_iou': 94, 'color_ambiguous': 5, 'ring_nonuniform': 110, 'bg_mismatch': 115}
- Danh sách sai-mà-tự-tin: [('dev-drag-0170', 'empty', 'bN', '')]

## Theo nhóm

| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn uncertain | ok-SAI | neg_false_accept | hướng đúng/unknown/SAI |
|---|---|---|---|---|---|---|---|---|---|
| arrow | 10 | 0 | 43 | 469 | 0 | 8 | 0 | 0 | 8/0/0 |
| arrow+manual_box | 2 | 0 | 14 | 114 | 0 | 2 | 0 | 0 | 2/0/0 |
| blur | 16 | 0 | 30 | 866 | 10 | 4 | 0 | 0 | 12/2/0 |
| blur+manual_box | 2 | 0 | 22 | 106 | 0 | 2 | 0 | 0 | 0/2/0 |
| clean | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 24/0/0 |
| drag | 10 | 1 | 14 | 625 | 0 | 10 | 0 | 0 | 10/0/0 |
| highlight | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 12/0/0 |
| jpeg | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 16/0/0 |
| labels_off | 12 | 0 | 0 | 768 | 12 | 0 | 0 | 0 | 0/12/0 |
| neg_nobar | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0/0 |
| occlusion_popup+manual_box | 6 | 0 | 190 | 194 | 0 | 6 | 0 | 0 | 6/0/0 |
| occlusion_small | 10 | 0 | 57 | 583 | 0 | 10 | 0 | 0 | 10/0/0 |
| scale | 24 | 0 | 0 | 1536 | 24 | 0 | 0 | 0 | 24/0/0 |
| small_cell | 12 | 0 | 3 | 381 | 4 | 2 | 0 | 0 | 6/0/0 |
| small_cell+manual_box | 6 | 0 | 1 | 127 | 1 | 5 | 0 | 0 | 1/5/0 |
| special | 16 | 0 | 0 | 1024 | 16 | 0 | 0 | 0 | 16/0/0 |
| stress_nearcolor_popup (stress, ngoài gate) | 6 | 4 | 3 | 377 | 0 | 3 | 3 | 0 | 6/0/0 |

## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)

| GT \ pred | empty | wP | wN | wB | wR | wQ | wK | bP | bN | bB | bR | bQ | bK | uncertain |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **empty** | 6066 | · | · | · | · | · | · | · | 1 | · | · | · | · | 196 |
| **wP** | · | 933 | · | · | · | · | · | · | · | · | · | · | · | 52 |
| **wN** | · | · | 240 | · | · | · | · | · | · | · | · | · | · | 14 |
| **wB** | · | · | · | 247 | · | · | · | · | · | · | · | · | · | 13 |
| **wR** | · | · | · | · | 284 | · | · | · | · | · | · | · | · | 7 |
| **wQ** | · | · | · | · | · | 137 | · | · | · | · | · | · | · | 11 |
| **wK** | · | · | · | · | · | · | 156 | · | · | · | · | · | · | 8 |
| **bP** | · | · | · | · | · | · | · | 944 | · | · | · | · | · | 51 |
| **bN** | · | · | · | · | · | · | · | · | 254 | · | · | · | · | 8 |
| **bB** | · | · | · | · | · | · | · | · | · | 262 | · | · | · | 7 |
| **bR** | · | · | · | · | · | · | · | · | · | · | 292 | · | · | 3 |
| **bQ** | · | · | · | · | · | · | · | · | · | · | · | 144 | · | 4 |
| **bK** | · | · | · | · | · | · | · | · | · | · | · | · | 162 | · |

## Theo loại quân

| GT | n | đúng | uncertain | sai-mà-tự-tin |
|---|---|---|---|---|
| empty | 6263 | 6066 | 196 | 1 |
| wP | 985 | 933 | 52 | 0 |
| wN | 254 | 240 | 14 | 0 |
| wB | 260 | 247 | 13 | 0 |
| wR | 291 | 284 | 7 | 0 |
| wQ | 148 | 137 | 11 | 0 |
| wK | 164 | 156 | 8 | 0 |
| bP | 995 | 944 | 51 | 0 |
| bN | 262 | 254 | 8 | 0 |
| bB | 269 | 262 | 7 | 0 |
| bR | 295 | 292 | 3 | 0 |
| bQ | 148 | 144 | 4 | 0 |
| bK | 162 | 162 | 0 | 0 |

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

- ô sai-mà-tự-tin: **4**, toàn bàn ok-SAI: 3 / 6 ảnh; chi tiết: [('dev-stress_nearcolor_popup-0178', 'wB', 'empty', ''), ('dev-stress_nearcolor_popup-0178', 'wP', 'empty', 'tinted_bg'), ('dev-stress_nearcolor_popup-0180', 'wP', 'empty', 'tinted_bg'), ('dev-stress_nearcolor_popup-0182', 'bR', 'empty', '')]
