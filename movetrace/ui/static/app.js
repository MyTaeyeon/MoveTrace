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
                  k: 'Vua đen', q: 'Hậu đen', r: 'Xe đen', b: 'Tượng đen', n: 'Mã đen', p: 'Tốt đen', '.': 'Ô trống' };
  const GLYPH = { k: '♚', q: '♛', r: '♜', b: '♝', n: '♞', p: '♟' };
  const glyph = (ch) => (ch === '.' ? '' : GLYPH[ch.toLowerCase()] + '︎');

  function status(text, cls) { msg.textContent = text; msg.className = cls; }
  const fmtMB = (n) => (n / 1024 / 1024).toFixed(1) + ' MB';

  // ====================== Trạng thái bàn cờ / metadata ======================
  const S = {
    rec: null,               // kết quả nhận diện gần nhất (đã chuẩn hóa bởi server) hoặc null
    cells: [], orig: [],
    orientation: null, orientationSource: null,   // 'model' | 'user' | null
    meta: { ...DEFAULTS },
    sources: { side: 'default_assumption', castling: 'default_assumption', en_passant: 'default_assumption',
               halfmove: 'default_assumption', fullmove: 'default_assumption' },
    selected: null, chk: null, chkPending: false,
  };
  let recSeq = 0, chkSeq = 0, chkTimer = null, pollTimer = null;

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
      status(`Đã nhập ảnh từ ${source === 'clipboard' ? 'Clipboard' : 'file'}. Bấm "Nhận diện bàn cờ" để nhận diện (model bên thứ ba).`, 'ok');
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
    const report = status;
    if (imgs.length === 0) {
      return report(items.some((i) => i.kind === 'file')
        ? 'Clipboard chứa file nhưng không phải ảnh.'
        : 'Clipboard không chứa ảnh. Hãy copy screenshot rồi nhấn Ctrl+V.', 'error');
    }
    const f = imgs[0].getAsFile();
    if (!f) return report('Không đọc được ảnh từ clipboard.', 'error');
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
  // ====================== Nhận diện (chessimg2pos, bên thứ ba) ======================
  const recPanel = $('rec-panel'), recBox = $('rec-status');
  const MODEL_TEXT = {
    preparing: 'Đang chuẩn bị model nhận diện…',
    downloading: 'Đang tải model nhận diện (lần đầu, khoảng 170 MB; được kiểm SHA-256)…',
    loading: 'Đang nạp model nhận diện…',
  };
  function recState(state, text) { recPanel.hidden = false; recBox.dataset.state = state; recBox.textContent = text; }
  function recProgress(model) {
    const box = $('rec-progress'), bar = $('rec-bar'), t = $('rec-progress-text');
    if (!model) { box.hidden = true; return; }
    box.hidden = false;
    const got = model.downloaded_bytes, total = model.approx_total_bytes;
    if (model.state === 'downloading' && got) {
      bar.max = total; bar.value = Math.min(got, total);
      t.textContent = `${fmtMB(got)} đã tải (tổng khoảng ${fmtMB(total)}) · ${model.elapsed_s} s`;
    } else {
      bar.removeAttribute('value');
      t.textContent = `${model.elapsed_s} s`;
    }
  }
  function renderWarnings(list) {
    const ul = $('rec-warnings'); ul.textContent = '';
    for (const w of list || []) { const e = document.createElement('li'); e.textContent = '⚠ ' + w.message; e.dataset.code = w.code; ul.appendChild(e); }
  }
  function recognizerText(rz) {
    if (!rz) return '';
    return `Nhận diện bằng model bên thứ ba ${rz.name} ${rz.version || '?'} (${rz.license}, ONNX Runtime, weights ${rz.weights_version || '?'}), `
      + 'không dùng bước legality (placement giữ nguyên như model trả). Không phải thuật toán của MoveTrace; độ chính xác trên ảnh thật chưa được MoveTrace xác nhận.';
  }

  function showOverlay(r) {
    const svg = $('overlay');
    if (!r || !r.board_corners || !r.image_size) { svg.setAttribute('hidden', ''); return; }
    svg.setAttribute('viewBox', `0 0 ${r.image_size[0]} ${r.image_size[1]}`);
    svg.setAttribute('preserveAspectRatio', 'none');
    $('overlay-poly').setAttribute('points', r.board_corners.map((p) => p.join(',')).join(' '));
    svg.removeAttribute('hidden');
  }

  function dropRecognition(hideConfirm) {
    recSeq++; clearTimeout(pollTimer);
    S.rec = null; S.cells = []; S.orig = []; S.orientation = null; S.orientationSource = null;
    S.selected = null; S.chk = null; chkSeq++; clearTimeout(chkTimer);
    recPanel.hidden = true; recBox.dataset.state = 'none'; recBox.textContent = '';
    renderWarnings([]); $('rec-info').textContent = ''; $('rec-progress').hidden = true;
    $('overlay').setAttribute('hidden', '');
    $('editor').hidden = true; $('result').hidden = true;
    $('reviewed').checked = false;
    if (hideConfirm) $('redo-confirm').hidden = true;
    resetMeta();
    $('recognize').textContent = 'Nhận diện bàn cờ';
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

  async function postRecognize(blob) {
    const res = await fetch('/api/recognize', { method: 'POST', body: blob,
      headers: { 'Content-Type': blob.type && blob.type.startsWith('image/') ? blob.type : 'image/unknown' } });
    let d = null; try { d = await res.json(); } catch (_) { /* */ }
    return [res, d];
  }

  // Hỏi trạng thái model cho tới khi ready/error; không chặn UI (setTimeout, có thể bị hủy bởi thao tác mới).
  function waitModel(my) {
    return new Promise((resolve) => {
      const tick = async () => {
        if (my !== recSeq) return resolve(null);
        let m = null;
        try { const r = await fetch('/api/model'); const d = await r.json(); m = d && d.model; } catch (_) { /* */ }
        if (my !== recSeq) return resolve(null);
        if (!m) return resolve({ state: 'error', error: { code: 'server_unreachable', message: 'Không kết nối được máy chủ local.' } });
        if (m.state === 'ready' || m.state === 'error' || m.state === 'idle') return resolve(m);
        recState('busy', MODEL_TEXT[m.state] || 'Đang chuẩn bị model…');
        recProgress(m);
        $('rec-info').textContent = recognizerText(m.recognizer);
        pollTimer = setTimeout(tick, 400);
      };
      tick();
    });
  }

  async function runRecognition() {
    const my = ++recSeq;
    clearTimeout(pollTimer);
    const blob = currentBlob;
    const keepMeta = { meta: { ...S.meta }, sources: { ...S.sources } };
    $('recognize').disabled = true;
    $('editor').hidden = true; $('result').hidden = true; $('overlay').setAttribute('hidden', ''); renderWarnings([]);
    recState('busy', 'Đang gửi ảnh để nhận diện…'); $('rec-progress').hidden = true;
    try {
      for (let attempt = 0; attempt < 3; attempt++) {
        const [res, d] = await postRecognize(blob);
        if (my !== recSeq) return;
        if (res.status === 202 && d && d.ok && d.status === 'model_preparing') {
          recState('busy', MODEL_TEXT[d.model.state] || 'Đang chuẩn bị model…');
          recProgress(d.model); $('rec-info').textContent = recognizerText(d.model.recognizer);
          const m = await waitModel(my);
          if (my !== recSeq || !m) return;
          $('rec-progress').hidden = true;
          if (m.state !== 'ready') {
            const e = m.error || {};
            recState('error', `Model chưa sẵn sàng nên không có kết quả nhận diện. ${e.message || ''} Bấm "Thử lại" để thử lại.`);
            recBox.dataset.code = e.code || '';
            $('recognize').textContent = 'Thử lại';
            return;
          }
          recState('busy', 'Đang nhận diện bàn cờ…');
          continue; // model sẵn sàng: gửi lại ảnh (ảnh chỉ nằm trong bộ nhớ trình duyệt)
        }
        if (!res.ok || !d || !d.ok) {
          const code = d && d.error && d.error.code;
          const m = (d && d.error && d.error.message) || `Lỗi máy chủ (${res.status}).`;
          recState('error', 'Nhận diện thất bại, không có kết quả: ' + m);
          recBox.dataset.code = code || '';
          $('recognize').textContent = 'Thử lại';
          return;
        }
        applyRecognition(d.recognition, keepMeta);
        return;
      }
      recState('error', 'Model chưa sẵn sàng sau nhiều lần thử. Bấm "Thử lại".');
    } catch (e) {
      if (my === recSeq) recState('error', 'Không kết nối được máy chủ local. Kiểm tra movetrace-ui còn chạy.');
    } finally {
      if (my === recSeq) $('recognize').disabled = !currentBlob;
    }
  }

  function applyRecognition(r, keep) {
    S.rec = r;
    recBox.dataset.code = '';
    $('rec-progress').hidden = true;
    $('rec-info').textContent = recognizerText(r.recognizer);
    $('recognize').textContent = 'Nhận diện lại';
    showOverlay(r);
    if (r.status === 'no_board') {
      S.cells = []; S.orig = [];
      recState('no_board', 'Không tìm thấy bàn cờ trong ảnh, không có kết quả để chỉnh sửa. ' + (r.reason || ''));
      return;
    }
    S.cells = r.cells.split(''); S.orig = r.cells.split('');
    S.orientation = r.orientation_certain ? r.orientation : null;
    S.orientationSource = S.orientation ? 'model' : null;
    S.selected = null;
    S.meta = keep.meta; S.sources = keep.sources;
    $('reviewed').checked = false;
    const conf = r.confidence == null ? 'không có' : r.confidence.toFixed(3);
    const detail = ` Độ tin cậy theo chessimg2pos: ${conf} (xác suất model gán cho ô kém chắc nhất; KHÔNG phải xác suất bàn cờ đúng).`;
    if (r.status === 'ok') {
      recState('ok', 'Đã nhận diện xong (model bên thứ ba). Đủ 64 ô không chứng minh kết quả đúng — hãy đối chiếu từng ô với ảnh gốc.' + detail);
    } else {
      recState('warning', `Kết quả nhận diện KHÔNG chắc chắn (${r.warnings.length} cảnh báo) — bắt buộc kiểm tra kỹ và sửa nếu cần.` + detail);
    }
    renderWarnings(r.warnings);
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
      const edited = ch !== S.orig[i];
      b.className = 'sq ' + (((i >> 3) + (i & 7)) % 2 === 0 ? 'light' : 'dark')
        + (edited ? ' edited' : '') + (S.selected === i ? ' sel' : '')
        + (ch !== '.' ? (ch === ch.toUpperCase() ? ' wpc' : ' bpc') : '');
      b.textContent = glyph(ch);
      b.dataset.piece = ch;
      b.setAttribute('aria-label', `${where(i)}: ${NAMES[ch]}${edited ? ' (bạn đã sửa)' : ''}`);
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
    const r = S.rec, model = r && r.orientation === 'white_bottom' ? 'Trắng ở dưới' : 'Đen ở dưới';
    const oc = r && r.orientation_confidence != null ? r.orientation_confidence.toFixed(3) : 'không có';
    let t;
    if (S.orientationSource === 'model') t = `Theo model: ${model} (độ tin cậy hướng ${oc}). Nếu ảnh cho thấy khác, hãy chọn lại.`;
    else if (S.orientationSource === 'user') t = `Do bạn chọn (model đề xuất: ${model}, độ tin cậy hướng ${oc}).`;
    else t = `Hướng bàn cờ KHÔNG rõ (model nghiêng về ${model}, độ tin cậy hướng ${oc}). Hãy chọn hướng đúng theo ảnh; chưa chọn thì chưa tạo được FEN.`;
    $('ori-note').textContent = t;
    $('orientation').classList.toggle('needs', !S.orientation);
  }

  function renderCellInfo() {
    const i = S.selected, info = $('cellinfo');
    $('restore').disabled = i === null || S.cells[i] === S.orig[i];
    for (const b of $('palette').children) b.classList.toggle('cur', i !== null && b.dataset.piece === S.cells[i]);
    if (i === null) { info.textContent = 'Chọn một ô trên bàn cờ để sửa.'; return; }
    const o = S.orig[i], c = S.cells[i];
    let t = `Ô ${where(i)}: hiện là ${NAMES[c]}. Model đọc: ${NAMES[o]}.`;
    if (c !== o) t += ' Bạn đã sửa ô này.';
    info.textContent = t;
  }

  function renderAll() { renderBoard(); renderOrientation(); renderCellInfo(); renderMeta(); }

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
    r.addEventListener('change', () => { if (r.checked) { S.orientation = r.value; S.orientationSource = 'user'; changed(); } });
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
  $('confirm-all').addEventListener('click', () => {
    for (const k of Object.keys(S.sources)) if (S.sources[k] === 'default_assumption') S.sources[k] = 'user_confirmed';
    renderMeta(); scheduleCheck();
  });
  $('reviewed').addEventListener('change', () => scheduleCheck());

  // ====================== Kiểm tra / tạo FEN ======================
  function hideResult() { $('result').hidden = true; $('copy-msg').textContent = ''; }
  function payload() {
    return {
      cells: S.cells.join(''), orientation: S.orientation, side: S.meta.side, castling: S.meta.castling,
      en_passant: S.meta.en_passant, halfmove: S.meta.halfmove, fullmove: S.meta.fullmove,
      sources: { ...S.sources }, board_reviewed: $('reviewed').checked,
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
      [c ? flag('cells_complete') && flag('no_uncertain') : null, 'Đủ 64 ô (quân hoặc ô trống)'],
      [c ? flag('orientation_known') : null, 'Hướng bàn cờ đã rõ'],
      [c ? flag('metadata_valid') : null, 'Metadata hợp lệ (bên đi, nhập thành, en passant, halfmove, fullmove)'],
      [c ? flag('syntax_valid') : null, 'Cú pháp FEN hợp lệ (mức 1)'],
      [c ? flag('consistent') : null, 'Vị trí quân và metadata nhất quán theo python-chess/validator (mức 2)'],
      [c ? flag('playable') : null, 'Thế cờ chưa kết thúc (validator của pipeline chấp nhận)'],
      [c ? flag('board_reviewed') : null, 'Bạn đã xác nhận đối chiếu bàn cờ với ảnh gốc'],
      [c ? flag('metadata_confirmed') : null, 'Cả 5 trường metadata do bạn nhập/xác nhận (không còn giả định mặc định)'],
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
      const isDef = r.metadata && r.metadata[k] && r.metadata[k].is_default;
      const e = li(null, `${label}: ${val[idx[k]]} — ${SRC_TEXT[r.metadata_sources[k]] || 'không rõ nguồn'}${isDef ? ' (giá trị mặc định; không đọc từ ảnh)' : ''}`);
      e.className = r.metadata_sources[k] === 'default_assumption' ? 'warnli' : 'ok';
      e.firstChild.textContent = (r.metadata_sources[k] === 'default_assumption' ? '⚠ ' : '• ') + e.textContent.replace(/^… /, '');
      ul.appendChild(e);
    }
    const ed = r.edited_squares || [];
    const rz = S.rec && S.rec.recognizer;
    ul.appendChild(li(null, `Vị trí quân: do ${rz ? rz.name + ' ' + rz.version : 'model'} (model bên thứ ba, legality=False) đọc từ ảnh và do bạn kiểm tra/sửa; ${ed.length ? 'ô bạn đã sửa: ' + ed.join(', ') : 'bạn không sửa ô nào'}. Không có xác minh độc lập.`));
    const ws = (S.rec && S.rec.warnings) || [];
    for (const w of ws) { const e = li(false, 'Cảnh báo nhận diện (vẫn giữ nguyên dù đã sửa tay): ' + w.message); e.className = 'warnli'; e.dataset.code = w.code; ul.appendChild(e); }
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
  renderMeta();
  zone.focus();
})();
