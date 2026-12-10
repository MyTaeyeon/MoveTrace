(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const zone = $('dropzone'), empty = $('empty'), preview = $('preview'), img = $('img'),
        meta = $('meta'), msg = $('msg'), fileInput = $('file');
  let cfg = { max_bytes: 10 * 1024 * 1024 };
  let seq = 0;          // chỉ kết quả của yêu cầu mới nhất được áp dụng
  let objectUrl = null;
  let currentBlob = null;   // ảnh đã được server xác minh (dùng cho "Nhận diện bàn cờ")

  const FILES = 'abcdefgh';
  const DEFAULTS = { side: 'w', castling: 'KQkq', en_passant: '-', halfmove: '0', fullmove: '1' };
  const SRC_TEXT = {
    default_assumption: 'Giả định mặc định — không đọc từ ảnh',
    user_entered: 'Do người dùng nhập',
    user_confirmed: 'Do người dùng xác nhận',
  };
  const NAMES = { K: 'Vua trắng', Q: 'Hậu trắng', R: 'Xe trắng', B: 'Tượng trắng', N: 'Mã trắng', P: 'Tốt trắng',
                  k: 'Vua đen', q: 'Hậu đen', r: 'Xe đen', b: 'Tượng đen', n: 'Mã đen', p: 'Tốt đen', '.': 'Ô trống', '?': 'Chưa xác định' };
  const GLYPH = { k: '♚', q: '♛', r: '♜', b: '♝', n: '♞', p: '♟' };
  const glyph = (ch) => (ch === '.' ? '' : ch === '?' ? '?' : GLYPH[ch.toLowerCase()] + '︎');
  const REASONS = {
    bg_mismatch: 'nền ô lệch màu (lớp phủ/highlight chưa hiệu chuẩn?)',
    ring_nonuniform: 'viền ô không đồng nhất (vật che/lớp phủ?)',
    extra_ink: 'có nét lạ trong ô (mũi tên, quân đang kéo…)',
    low_iou: 'hình quân không khớp mẫu đã hiệu chuẩn',
    low_margin: 'hai loại quân gần như khớp ngang nhau',
    color_ambiguous: 'không phân biệt được màu quân',
    area_out_of_range: 'kích thước quân bất thường',
    geometry_off: 'vị trí/kích cỡ quân lệch bất thường (quân đang kéo?)',
    color_shape_conflict: 'màu và hình quân mâu thuẫn',
    adjacent_to_overlay: 'kề ô có lớp phủ nên không đủ bằng chứng là ô trống',
  };

  function status(text, cls) { msg.textContent = text; msg.className = cls; }
  const fmtMB = (n) => (n / 1024 / 1024).toFixed(1) + ' MB';

  // ====================== Trạng thái bàn cờ / metadata ======================
  const S = {
    rec: null,               // kết quả nhận diện gần nhất (hoặc null)
    cells: [], orig: [], reasons: {},
    orientation: null, orientationAuto: false,
    meta: { ...DEFAULTS },
    sources: { side: 'default_assumption', castling: 'default_assumption', en_passant: 'default_assumption',
               halfmove: 'default_assumption', fullmove: 'default_assumption' },
    selected: null, chk: null, chkPending: false,
  };
  let recSeq = 0, chkSeq = 0, chkTimer = null, calibKind = 'start', calibBusy = false;

  function resetMeta() {
    S.meta = { ...DEFAULTS };
    for (const k of Object.keys(S.sources)) S.sources[k] = 'default_assumption';
    renderMeta();
  }

  // ---------------- nhập ảnh (giữ nguyên hành vi cũ) ----------------
  function showImage(blob, info, label) {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(blob);
    img.src = objectUrl;
    currentBlob = blob;
    meta.textContent = `${label} · ${info.width}×${info.height} · ${info.format} · ${fmtMB(info.size_bytes)}`;
    empty.hidden = true; preview.hidden = false;
    $('recognize').disabled = false;
    dropRecognition(true);
  }

  function clearImage(announce) {
    seq++;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null; currentBlob = null; img.removeAttribute('src');
    preview.hidden = true; empty.hidden = false; zone.classList.remove('busy');
    $('recognize').disabled = true;
    dropRecognition(true);
    if (announce) status('Đã xóa ảnh. Có thể nhập ảnh khác.', 'info');
  }

  async function submit(blob, name, source) {
    const my = ++seq;
    if (!blob.size) return status('Ảnh rỗng.', 'error');
    if (blob.size > cfg.max_bytes) return status(`Ảnh quá lớn (${fmtMB(blob.size)}; tối đa ${fmtMB(cfg.max_bytes)}).`, 'error');
    if (blob.type && !blob.type.startsWith('image/')) return status(`"${name || 'File'}" không phải ảnh (${blob.type}).`, 'error');
    zone.classList.add('busy'); status('Đang kiểm tra ảnh…', 'busy');
    try {
      const headers = { 'Content-Type': blob.type || 'application/octet-stream', 'X-MoveTrace-Source': source };
      if (name) headers['X-MoveTrace-Filename'] = encodeURIComponent(name);
      // Content-Type không phải image/* sẽ bị server từ chối; ép image/* để server tự đánh giá nội dung thật.
      if (!headers['Content-Type'].startsWith('image/')) headers['Content-Type'] = 'image/unknown';
      const res = await fetch('/api/image', { method: 'POST', headers, body: blob });
      let data = null;
      try { data = await res.json(); } catch (_) { /* không phải JSON */ }
      if (my !== seq) return; // đã có thao tác mới hơn
      if (!res.ok || !data || !data.ok) {
        status((data && data.error && data.error.message) || `Lỗi máy chủ (${res.status}).`, 'error');
        return; // giữ nguyên ảnh cũ nếu ảnh mới lỗi
      }
      const label = source === 'clipboard' ? 'Clipboard' : (name || 'Ảnh');
      showImage(blob, data.image, label);
      status(`Đã nhập ảnh từ ${source === 'clipboard' ? 'Clipboard' : 'file'}. Bấm "Nhận diện bàn cờ" để chạy M0 (experimental).`, 'ok');
    } catch (e) {
      if (my === seq) status('Không kết nối được máy chủ local. Kiểm tra movetrace-ui còn chạy.', 'error');
    } finally {
      if (my === seq) zone.classList.remove('busy');
    }
  }

  function handleFiles(files, source) {
    if (!files || files.length === 0) return status('Không có file nào được nhập.', 'error');
    if (files.length > 1) return status(`Chỉ nhập một ảnh mỗi lần (đã chọn ${files.length} file). Không có ảnh nào được nhập.`, 'error');
    const f = files[0];
    submit(f, f.name, source);
  }

  document.addEventListener('paste', (ev) => {
    ev.preventDefault();
    const items = Array.from((ev.clipboardData && ev.clipboardData.items) || []);
    const imgs = items.filter((i) => i.kind === 'file' && i.type.startsWith('image/'));
    const inCalib = document.activeElement && document.activeElement.closest && document.activeElement.closest('#calib');
    const report = inCalib ? calibMsg : status;
    if (imgs.length === 0) {
      return report(items.some((i) => i.kind === 'file')
        ? 'Clipboard chứa file nhưng không phải ảnh.'
        : 'Clipboard không chứa ảnh. Hãy copy screenshot rồi nhấn Ctrl+V.', 'error');
    }
    const f = imgs[0].getAsFile();
    if (!f) return report('Không đọc được ảnh từ clipboard.', 'error');
    if (inCalib) return calibrate(f, 'start');
    submit(f, null, 'clipboard');
  });

  // Chặn trình duyệt mở file bị thả ngoài vùng drop.
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());
  let depth = 0;
  zone.addEventListener('dragenter', (e) => { e.preventDefault(); depth++; zone.classList.add('over'); });
  zone.addEventListener('dragleave', () => { depth = Math.max(0, depth - 1); if (!depth) zone.classList.remove('over'); });
  zone.addEventListener('dragover', (e) => { e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'; });
  zone.addEventListener('drop', (e) => {
    e.preventDefault(); depth = 0; zone.classList.remove('over');
    handleFiles(e.dataTransfer && e.dataTransfer.files, 'drop');
  });

  $('pick').addEventListener('click', () => fileInput.click());
  $('replace').addEventListener('click', () => fileInput.click());
  $('clear').addEventListener('click', () => clearImage(true));
  fileInput.addEventListener('change', () => { handleFiles(fileInput.files, 'file'); fileInput.value = ''; });

  // ====================== Hiệu chuẩn ======================
  function calibMsg(text, cls) { $('calib-msg').textContent = text; $('calib-msg').className = cls; }
  function renderCalib(p) {
    const el = $('calib-status');
    if (!p || !p.calibrated) {
      el.textContent = 'chưa hiệu chuẩn'; el.dataset.state = 'none';
    } else {
      el.dataset.state = 'ok';
      el.textContent = 'đã hiệu chuẩn' + (p.labels_found ? ' (có nhãn tọa độ → tự phát hiện hướng)' : ' (không thấy nhãn tọa độ → phải tự chọn hướng)')
        + (p.highlights_calibrated ? ' · có highlight' : ' · chưa có highlight');
    }
    $('calib-hl-pick').disabled = !(p && p.calibrated);
    $('calib-reset').disabled = !(p && p.calibrated);
  }
  async function calibrate(blob, kind) {
    if (calibBusy) return calibMsg('Đang hiệu chuẩn, vui lòng đợi.', 'busy');
    if (!blob.size || blob.size > cfg.max_bytes) return calibMsg('Ảnh rỗng hoặc quá lớn.', 'error');
    calibBusy = true; calibMsg('Đang hiệu chuẩn…', 'busy');
    try {
      const res = await fetch('/api/profile', { method: 'POST', body: blob,
        headers: { 'Content-Type': blob.type && blob.type.startsWith('image/') ? blob.type : 'image/unknown', 'X-MoveTrace-Kind': kind } });
      let d = null; try { d = await res.json(); } catch (_) { /* */ }
      if (!res.ok || !d || !d.ok) return calibMsg((d && d.error && d.error.message) || `Lỗi máy chủ (${res.status}).`, 'error');
      renderCalib(d.profile);
      calibMsg(kind === 'start' ? 'Đã hiệu chuẩn từ thế cờ ban đầu.' : 'Đã học màu highlight.', 'ok');
    } catch (e) { calibMsg('Không kết nối được máy chủ local.', 'error'); } finally { calibBusy = false; }
  }
  const calibFile = $('calib-file');
  $('calib-start-pick').addEventListener('click', () => { calibKind = 'start'; calibFile.click(); });
  $('calib-hl-pick').addEventListener('click', () => { calibKind = 'highlight'; calibFile.click(); });
  calibFile.addEventListener('change', () => {
    const f = calibFile.files && calibFile.files[0];
    if (calibFile.files && calibFile.files.length > 1) calibMsg('Chỉ nạp một ảnh mỗi lần.', 'error');
    else if (f) calibrate(f, calibKind);
    calibFile.value = '';
  });
  $('calib-reset').addEventListener('click', async () => {
    try {
      const res = await fetch('/api/profile/reset', { method: 'POST', body: '' });
      const d = await res.json(); renderCalib(d.profile); calibMsg('Đã xóa hiệu chuẩn.', 'info');
    } catch (e) { calibMsg('Không kết nối được máy chủ local.', 'error'); }
  });
  $('calib').addEventListener('dragover', (e) => e.preventDefault());
  $('calib').addEventListener('drop', (e) => {
    e.preventDefault();
    const fs = e.dataTransfer && e.dataTransfer.files;
    if (!fs || fs.length === 0) return calibMsg('Không có file nào được nhập.', 'error');
    if (fs.length > 1) return calibMsg('Chỉ nạp một ảnh mỗi lần.', 'error');
    calibrate(fs[0], 'start');
  });

  // ====================== Nhận diện ======================
  const recBox = $('rec-status');
  function recState(state, text) { recBox.hidden = false; recBox.dataset.state = state; recBox.textContent = text; }

  function dropRecognition(hideConfirm) {
    recSeq++;
    S.rec = null; S.cells = []; S.orig = []; S.reasons = {}; S.orientation = null; S.orientationAuto = false;
    S.selected = null; S.chk = null; chkSeq++; clearTimeout(chkTimer);
    recBox.hidden = true; recBox.dataset.state = 'none'; recBox.textContent = '';
    $('editor').hidden = true; $('result').hidden = true;
    if (hideConfirm) $('redo-confirm').hidden = true;
    resetMeta();
  }

  const editedCount = () => S.cells.reduce((n, c, i) => n + (c !== S.orig[i] ? 1 : 0), 0);

  $('recognize').addEventListener('click', () => {
    if (!currentBlob) return;
    const n = S.rec ? editedCount() : 0;
    if (n > 0) {
      $('redo-text').textContent = `Nhận diện lại sẽ xóa ${n} ô bạn đã sửa trên bàn cờ hiện tại.`;
      $('redo-confirm').hidden = false;
      return;
    }
    runRecognition();
  });
  $('redo-yes').addEventListener('click', () => { $('redo-confirm').hidden = true; runRecognition(); });
  $('redo-no').addEventListener('click', () => { $('redo-confirm').hidden = true; });

  async function runRecognition() {
    const my = ++recSeq;
    const blob = currentBlob;
    const keepMeta = { meta: { ...S.meta }, sources: { ...S.sources } };
    $('recognize').disabled = true;
    recState('busy', 'Đang nhận diện bàn cờ…');
    $('editor').hidden = true; $('result').hidden = true;
    try {
      const res = await fetch('/api/recognize', { method: 'POST', body: blob,
        headers: { 'Content-Type': blob.type && blob.type.startsWith('image/') ? blob.type : 'image/unknown' } });
      let d = null; try { d = await res.json(); } catch (_) { /* */ }
      if (my !== recSeq) return;
      if (!res.ok || !d || !d.ok) {
        const code = d && d.error && d.error.code;
        const m = (d && d.error && d.error.message) || `Lỗi máy chủ (${res.status}).`;
        if (code === 'not_calibrated') recState('not_calibrated', m);
        else if (code === 'recognition_unavailable' || code === 'recognition_failed') recState('error', m);
        else recState('unsupported', 'Ảnh không được hỗ trợ: ' + m);
        return;
      }
      applyRecognition(d.recognition, keepMeta);
    } catch (e) {
      if (my === recSeq) recState('error', 'Không kết nối được máy chủ local. Kiểm tra movetrace-ui còn chạy.');
    } finally {
      if (my === recSeq) $('recognize').disabled = !currentBlob;
    }
  }

  function applyRecognition(r, keep) {
    S.rec = r;
    $('editor').hidden = true; $('result').hidden = true;
    if (!r.board_found) {
      S.cells = []; S.orig = [];
      const msgs = {
        no_board: 'Không tìm được bàn cờ trong ảnh. Không có kết quả để chỉnh sửa. ' + (r.reason ? `(${r.reason})` : ''),
        too_small: 'Bàn cờ trong ảnh quá nhỏ để nhận diện. ' + (r.reason ? `(${r.reason})` : ''),
        rejected: 'Quá nhiều ô không xác định nên toàn bộ ảnh bị từ chối (không xác định được phạm vi che khuất/lỗi). ' + (r.reason ? `(${r.reason})` : ''),
      };
      recState(r.status === 'ok' || r.status === 'uncertain' ? 'no_board' : r.status, msgs[r.status] || 'Không có kết quả nhận diện.');
      return;
    }
    S.cells = r.cells.split(''); S.orig = r.cells.split(''); S.reasons = r.uncertain || {};
    S.orientation = r.orientation === 'unknown' ? null : r.orientation;
    S.orientationAuto = !!S.orientation;
    S.selected = null;
    S.meta = keep.meta; S.sources = keep.sources;
    if (r.status === 'ok') {
      recState('ok', 'Nhận diện thành công (M0 experimental): cả 64 ô đều có kết quả. Điều này chưa chứng minh kết quả đúng — hãy đối chiếu từng ô với ảnh gốc.');
    } else {
      recState('uncertain', `Có ${r.uncertain_count} ô chưa xác định (viền đỏ, dấu ?). Ô chưa xác định KHÔNG được coi là ô trống: bạn phải chọn quân hoặc ô trống cho từng ô trước khi tạo FEN.`);
    }
    $('editor').hidden = false;
    buildBoard(); renderAll(); scheduleCheck();
    $('board').focus({ preventScroll: true });
  }

  // ====================== Bàn cờ ======================
  const boardEl = $('board');
  let ranksEl, filesEl;
  function buildBoard() {
    const wrap = $('boardwrap');
    if (!ranksEl) {
      ranksEl = document.createElement('div'); ranksEl.id = 'ranks';
      filesEl = document.createElement('div'); filesEl.id = 'files';
      const corner = document.createElement('div');
      wrap.insertBefore(ranksEl, boardEl); wrap.appendChild(corner); wrap.appendChild(filesEl);
      for (let i = 0; i < 8; i++) { ranksEl.appendChild(document.createElement('span')); filesEl.appendChild(document.createElement('span')); }
    }
    if (boardEl.children.length === 0) {
      for (let i = 0; i < 64; i++) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'sq ' + (((i >> 3) + (i & 7)) % 2 === 0 ? 'light' : 'dark');
        b.dataset.i = String(i); b.setAttribute('role', 'gridcell');
        b.addEventListener('click', () => selectCell(i));
        boardEl.appendChild(b);
      }
      const pal = $('palette');
      for (const ch of ['.', 'K', 'Q', 'R', 'B', 'N', 'P', 'k', 'q', 'r', 'b', 'n', 'p']) {
        const b = document.createElement('button');
        b.type = 'button'; b.dataset.piece = ch; b.className = 'pal ' + (ch === '.' ? 'emptyp' : ch === ch.toUpperCase() ? 'wp' : 'bp');
        b.title = NAMES[ch]; b.setAttribute('aria-label', NAMES[ch]);
        b.innerHTML = ch === '.' ? '<span class="g">∅</span><span class="l">trống</span>' : `<span class="g">${glyph(ch)}</span><span class="l">${ch}</span>`;
        b.addEventListener('click', () => setCell(ch));
        pal.appendChild(b);
      }
    }
  }

  function sqName(i) {
    if (!S.orientation) return null;
    const r = i >> 3, c = i & 7;
    return S.orientation === 'white_bottom' ? FILES[c] + (8 - r) : FILES[7 - c] + (r + 1);
  }
  const where = (i) => sqName(i) || `hàng ${(i >> 3) + 1}, cột ${(i & 7) + 1} (ảnh)`;

  function renderBoard() {
    const btns = boardEl.children;
    for (let i = 0; i < 64; i++) {
      const ch = S.cells[i], b = btns[i];
      const unc = ch === '?', edited = ch !== S.orig[i];
      b.className = 'sq ' + (((i >> 3) + (i & 7)) % 2 === 0 ? 'light' : 'dark')
        + (unc ? ' unc' : '') + (edited ? ' edited' : '') + (S.selected === i ? ' sel' : '')
        + (ch !== '.' && ch !== '?' ? (ch === ch.toUpperCase() ? ' wpc' : ' bpc') : '');
      b.textContent = glyph(ch);
      b.dataset.piece = ch;
      b.setAttribute('aria-label', `${where(i)}: ${NAMES[ch]}${unc ? ' (chưa xác định — cần chọn)' : ''}${edited ? ' (bạn đã sửa)' : ''}`);
      b.setAttribute('aria-selected', S.selected === i ? 'true' : 'false');
      b.tabIndex = (S.selected === null ? i === 0 : S.selected === i) ? 0 : -1;
    }
    for (let k = 0; k < 8; k++) {
      ranksEl.children[k].textContent = S.orientation ? (S.orientation === 'white_bottom' ? String(8 - k) : String(k + 1)) : '?';
      filesEl.children[k].textContent = S.orientation ? (S.orientation === 'white_bottom' ? FILES[k] : FILES[7 - k]) : '?';
    }
    ranksEl.title = filesEl.title = S.orientation ? '' : 'Chưa xác định hướng bàn cờ — hãy chọn hướng.';
  }

  function renderOrientation() {
    $('ori-white').checked = S.orientation === 'white_bottom';
    $('ori-black').checked = S.orientation === 'black_bottom';
    $('ori-white').disabled = $('ori-black').disabled = S.orientationAuto;
    $('ori-note').textContent = S.orientationAuto
      ? 'Tự phát hiện từ nhãn tọa độ trong ảnh (M0, experimental). Nếu sai, hãy nhận diện lại hoặc dùng ảnh có nhãn rõ hơn; không thể ghi đè hướng tự phát hiện.'
      : (S.orientation ? 'Do bạn chọn.' : 'KHÔNG xác định được hướng bàn cờ từ ảnh (không có/không đọc được nhãn tọa độ). Hãy chọn hướng đúng theo ảnh; chưa chọn thì chưa tạo được FEN.');
    $('orientation').classList.toggle('needs', !S.orientation);
  }

  function renderCellInfo() {
    const i = S.selected, info = $('cellinfo');
    $('restore').disabled = i === null || S.cells[i] === S.orig[i];
    for (const b of $('palette').children) b.classList.toggle('cur', i !== null && b.dataset.piece === S.cells[i]);
    if (i === null) { info.textContent = 'Chọn một ô trên bàn cờ để sửa.'; return; }
    const o = S.orig[i], c = S.cells[i];
    let t = `Ô ${where(i)}: hiện là ${NAMES[c]}.`;
    if (o === '?') t += ` Nhận diện: chưa xác định (${REASONS[S.reasons[i]] || 'không đủ bằng chứng'}).`;
    else t += ` Nhận diện ban đầu: ${NAMES[o]}.`;
    if (c !== o) t += ' Bạn đã sửa ô này.';
    info.textContent = t;
  }

  function renderUncList() {
    const list = $('unc-list');
    const unc = S.cells.map((c, i) => (c === '?' ? i : -1)).filter((i) => i >= 0);
    list.hidden = unc.length === 0;
    list.textContent = unc.length ? `Ô chưa xác định còn lại (${unc.length}): ` + unc.map(where).join(', ') : '';
  }

  function renderAll() { renderBoard(); renderOrientation(); renderCellInfo(); renderUncList(); renderMeta(); }

  function selectCell(i) { S.selected = i; renderBoard(); renderCellInfo(); }
  function setCell(ch) {
    const i = S.selected;
    if (i === null) return;
    S.cells[i] = ch;
    changed();
  }
  function changed() { renderAll(); scheduleCheck(); }

  $('restore').addEventListener('click', () => { if (S.selected !== null) { S.cells[S.selected] = S.orig[S.selected]; changed(); } });
  for (const r of document.querySelectorAll('input[name=ori]')) {
    r.addEventListener('change', () => { if (!S.orientationAuto && r.checked) { S.orientation = r.value; changed(); } });
  }
  boardEl.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const i = S.selected === null ? 0 : S.selected;
    const mv = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -8, ArrowDown: 8 }[e.key];
    if (mv) {
      e.preventDefault();
      const r = i >> 3, c = i & 7;
      if ((e.key === 'ArrowLeft' && c === 0) || (e.key === 'ArrowRight' && c === 7) || (e.key === 'ArrowUp' && r === 0) || (e.key === 'ArrowDown' && r === 7)) return;
      selectCell(i + mv); boardEl.children[i + mv].focus();
    } else if (S.selected !== null && e.key.length === 1 && 'KQRBNPkqrbnp'.includes(e.key)) { e.preventDefault(); setCell(e.key); boardEl.children[S.selected].focus(); }
    else if (S.selected !== null && (e.key === '.' || e.key === '0' || e.key === 'Delete' || e.key === 'Backspace')) { e.preventDefault(); setCell('.'); boardEl.children[S.selected].focus(); }
  });

  // ====================== Metadata ======================
  const castlingString = () => ['K', 'Q', 'k', 'q'].filter((r) => $('cs-' + r).checked).join('') || '-';
  function touch(field) { S.sources[field] = 'user_entered'; }
  function renderMeta() {
    $('side-w').checked = S.meta.side === 'w'; $('side-b').checked = S.meta.side === 'b';
    for (const r of ['K', 'Q', 'k', 'q']) $('cs-' + r).checked = S.meta.castling.includes(r);
    $('halfmove').value = S.meta.halfmove; $('fullmove').value = S.meta.fullmove;
    if ($('ep').value !== S.meta.en_passant) $('ep').value = S.meta.en_passant;
    for (const f of Object.keys(S.sources)) {
      const el = $('src-' + f);
      el.textContent = SRC_TEXT[S.sources[f]]; el.dataset.source = S.sources[f];
    }
  }
  (function initEp() {
    const ep = $('ep');
    const opts = ['-', ...[...FILES].map((f) => f + '3'), ...[...FILES].map((f) => f + '6')];
    for (const o of opts) { const e = document.createElement('option'); e.value = e.textContent = o; ep.appendChild(e); }
    ep.value = '-';
  })();
  for (const r of document.querySelectorAll('input[name=side]')) r.addEventListener('change', () => { S.meta.side = r.value; touch('side'); changed2(); });
  for (const r of ['K', 'Q', 'k', 'q']) $('cs-' + r).addEventListener('change', () => { S.meta.castling = castlingString(); touch('castling'); changed2(); });
  $('ep').addEventListener('change', () => { S.meta.en_passant = $('ep').value; touch('en_passant'); changed2(); });
  $('halfmove').addEventListener('input', () => { S.meta.halfmove = $('halfmove').value; touch('halfmove'); changed2(); });
  $('fullmove').addEventListener('input', () => { S.meta.fullmove = $('fullmove').value; touch('fullmove'); changed2(); });
  for (const b of document.querySelectorAll('[data-confirm]')) b.addEventListener('click', () => { S.sources[b.dataset.confirm] = 'user_confirmed'; renderMeta(); hideResult(); scheduleCheck(); });
  function changed2() { renderMeta(); scheduleCheck(); }

  // ====================== Kiểm tra / tạo FEN ======================
  function hideResult() { $('result').hidden = true; $('copy-msg').textContent = ''; }
  function payload() {
    return {
      cells: S.cells.join(''), orientation: S.orientation, side: S.meta.side, castling: S.meta.castling,
      en_passant: S.meta.en_passant, halfmove: S.meta.halfmove, fullmove: S.meta.fullmove,
      sources: { ...S.sources },
      edited: S.cells.map((c, i) => (c !== S.orig[i] ? i : -1)).filter((i) => i >= 0),
    };
  }
  async function post(url, body) {
    const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error((d && d.error && d.error.message) || `Lỗi máy chủ (${res.status})`);
    return d.result;
  }
  function scheduleCheck() {
    hideResult();
    S.chk = null; S.chkPending = true;
    $('gen').disabled = true;
    renderConditions();
    const my = ++chkSeq;
    clearTimeout(chkTimer);
    chkTimer = setTimeout(async () => {
      try {
        const r = await post('/api/check', payload());
        if (my !== chkSeq) return;
        S.chk = r; S.chkPending = false;
      } catch (e) {
        if (my !== chkSeq) return;
        S.chk = null; S.chkPending = false;
        $('problems').textContent = 'Không kiểm tra được: ' + e.message;
        $('gen').disabled = true; return;
      }
      renderConditions();
    }, 100);
  }

  function li(ok, text) {
    const e = document.createElement('li');
    e.className = ok === true ? 'ok' : ok === false ? 'bad' : 'pending';
    e.textContent = (ok === true ? '✔ ' : ok === false ? '✖ ' : '… ') + text;
    return e;
  }
  function renderConditions() {
    const ul = $('conditions'); ul.textContent = '';
    ul.dataset.pending = S.chkPending ? '1' : '0';
    const c = S.chk && S.chk.checks;
    const flag = (k) => (c ? c[k] : null);
    const items = [
      [c ? flag('cells_complete') && flag('no_uncertain') : null, 'Đủ 64 ô đã xác định, không còn ô chưa xác định (?)'],
      [c ? flag('orientation_known') : null, 'Hướng bàn cờ đã rõ'],
      [c ? flag('metadata_valid') : null, 'Metadata hợp lệ (bên đi, nhập thành, en passant, halfmove, fullmove)'],
      [c ? flag('syntax_valid') : null, 'Cú pháp FEN hợp lệ (mức 1)'],
      [c ? flag('consistent') : null, 'Vị trí quân và metadata nhất quán theo python-chess/validator (mức 2)'],
      [c ? flag('playable') : null, 'Thế cờ chưa kết thúc (validator của pipeline chấp nhận)'],
    ];
    for (const [ok, t] of items) ul.appendChild(li(S.chkPending ? null : (ok === undefined ? null : ok), t));
    const pr = $('problems'); pr.textContent = '';
    const probs = (S.chk && S.chk.problems) || [];
    for (const p of probs) { const d = document.createElement('p'); d.textContent = '✖ ' + p.message; d.dataset.code = p.code; pr.appendChild(d); }
    $('gen').disabled = !(S.chk && S.chk.ok) || S.chkPending;
    renderCastlingIssues();
    const note = $('ep-note');
    note.textContent = (S.chk && S.chk.en_passant && S.chk.en_passant.note) || '';
  }

  function renderCastlingIssues() {
    const box = $('cs-issues'); box.textContent = '';
    const cs = S.chk && S.chk.castling;
    if (!cs) {
      if (S.chk && !S.chkPending) box.textContent = 'Chưa kiểm tra được từng quyền nhập thành vì bàn cờ/hướng chưa đầy đủ.';
      return;
    }
    for (const r of ['K', 'Q', 'k', 'q']) {
      const x = cs[r];
      if (x.set && !x.valid) {
        const d = document.createElement('div');
        d.dataset.right = r;
        d.appendChild(document.createTextNode(`✖ Quyền ${r}: ${x.reason} `));
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'dropright'; b.dataset.right = r; b.textContent = `Bỏ quyền ${r}`;
        b.addEventListener('click', () => { S.meta.castling = S.meta.castling.replace(r, '') || '-'; if (S.meta.castling === '') S.meta.castling = '-'; touch('castling'); renderMeta(); scheduleCheck(); });
        d.appendChild(b);
        box.appendChild(d);
      }
    }
  }

  $('gen').addEventListener('click', async () => {
    $('gen').disabled = true;
    const my = ++chkSeq;
    try {
      const r = await post('/api/fen', payload());
      if (my !== chkSeq) return;
      S.chk = r; S.chkPending = false;
      renderConditions();
      if (!r.ok || !r.fen) { hideResult(); return; }
      showResult(r);
    } catch (e) { $('problems').textContent = 'Không tạo được FEN: ' + e.message; }
  });

  function showResult(r) {
    $('fen-text').textContent = r.fen;
    $('fen-text').dataset.fen = r.fen;
    const ul = $('result-notes'); ul.textContent = '';
    ul.appendChild(li(true, 'Mức 1 — cú pháp FEN: hợp lệ.'));
    ul.appendChild(li(true, 'Mức 2 — vị trí quân và metadata nhất quán (theo python-chess và validator hiện tại).'));
    ul.appendChild(li(false, 'Mức 3 — lịch sử ván cờ: CHƯA được xác minh (không thể xác minh từ một screenshot).'));
    const fields = [['side', 'Bên đi tiếp'], ['castling', 'Quyền nhập thành'], ['en_passant', 'En passant'], ['halfmove', 'Halfmove clock'], ['fullmove', 'Fullmove number']];
    const val = r.fen.split(' ');
    const idx = { side: 1, castling: 2, en_passant: 3, halfmove: 4, fullmove: 5 };
    for (const [k, label] of fields) {
      const e = li(null, `${label}: ${val[idx[k]]} — ${SRC_TEXT[r.metadata_sources[k]] || 'không rõ nguồn'}`);
      e.className = r.metadata_sources[k] === 'default_assumption' ? 'warnli' : 'ok';
      e.firstChild.textContent = (r.metadata_sources[k] === 'default_assumption' ? '⚠ ' : '• ') + e.textContent.replace(/^… /, '');
      ul.appendChild(e);
    }
    const ed = r.edited_squares || [];
    ul.appendChild(li(null, `Vị trí quân: do M0 (experimental, chưa kiểm trên ảnh thật) đọc từ ảnh và/hoặc do bạn sửa/xác nhận; ${ed.length ? 'ô bạn đã sửa: ' + ed.join(', ') : 'bạn không sửa ô nào'}. Không có xác minh độc lập.`));
    for (const n of r.normalizations || []) ul.appendChild(li(false, n));
    $('history-warning').textContent = '⚠ ' + r.history.note
      + (r.assumed_fields.length ? ` Các trường còn là giả định mặc định: ${r.assumed_fields.join(', ')}.` : '');
    $('result').hidden = false;
    $('copy-msg').textContent = '';
    $('copy').focus();
  }

  $('copy').addEventListener('click', async () => {
    const fen = $('fen-text').dataset.fen || '';
    const m = $('copy-msg');
    try {
      await navigator.clipboard.writeText(fen);
      m.textContent = 'Đã copy FEN vào clipboard.'; m.className = 'ok';
    } catch (_) {
      try {
        const t = document.createElement('textarea');
        t.value = fen; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
        document.body.appendChild(t); t.select();
        const ok = document.execCommand('copy'); t.remove();
        if (!ok) throw new Error('execCommand');
        m.textContent = 'Đã copy FEN vào clipboard.'; m.className = 'ok';
      } catch (_2) {
        const sel = window.getSelection(); const rg = document.createRange();
        rg.selectNodeContents($('fen-text')); sel.removeAllRanges(); sel.addRange(rg);
        m.textContent = 'Không copy tự động được. FEN đã được chọn sẵn — nhấn Ctrl+C.'; m.className = 'error';
      }
    }
  });
  $('back-edit').addEventListener('click', () => { hideResult(); $('board').focus(); $('editor').scrollIntoView({ block: 'start' }); });

  // ====================== Khởi động ======================
  fetch('/api/config').then((r) => r.json()).then((c) => {
    if (c && c.ok) { cfg = c; $('maxmb').textContent = String(Math.round(c.max_bytes / 1024 / 1024)); }
  }).catch(() => {});
  fetch('/api/profile').then((r) => r.json()).then((d) => { if (d && d.ok) renderCalib(d.profile); }).catch(() => {});
  renderMeta();
  zone.focus();
})();
