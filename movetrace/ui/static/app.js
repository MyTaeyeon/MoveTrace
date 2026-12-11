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

  function status(text, cls) { msg.textContent = text; msg.className = cls; renderFlow(); }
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
    recPhase: 'idle',        // idle | model | recognizing | ok | warning | failed
    fenFail: false,          // lần "Tạo FEN" gần nhất bị từ chối
    imageLabel: null,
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
    S.imageLabel = label;
    empty.hidden = true; preview.hidden = false;
    $('recognize').disabled = false;
    dropRecognition(true);
  }

  function clearImage(announce) {
    seq++;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null; currentBlob = null; S.imageLabel = null; img.removeAttribute('src');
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
      status(`Đã nhập ảnh từ ${source === 'clipboard' ? 'Clipboard' : 'file'}. Chưa nhận diện — sang Bước 2 và bấm "Nhận diện bàn cờ".`, 'ok');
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
  function setPhase(p) { S.recPhase = p; renderFlow(); }
  // Tiêu đề dễ hiểu cho mã lỗi của server (thông báo chi tiết của server đã là tiếng Việt, không có stack trace).
  const ERROR_TITLE = {
    network_error: 'Không tải được model (mất mạng hoặc không kết nối được GitHub)',
    download_timeout: 'Tải model quá lâu',
    http_error: 'Máy chủ tải model báo lỗi',
    hash_mismatch: 'File model tải về bị lỗi (sai mã kiểm tra)',
    bad_archive: 'File model tải về bị lỗi',
    download_failed: 'Không tải được model',
    disk_full: 'Không đủ dung lượng ổ đĩa cho model',
    model_load_failed: 'Không nạp được model',
    runtime_missing: 'Thiếu thành phần chạy model',
    recognizer_missing: 'Chưa cài thư viện nhận diện',
    recognizer_version_mismatch: 'Phiên bản thư viện nhận diện không đúng',
    weights_override_invalid: 'Cấu hình model không hợp lệ',
    model_prepare_failed: 'Không chuẩn bị được model',
    model_error: 'Model không xử lý được ảnh này',
    bad_output: 'Kết quả của model không hợp lệ',
    upstream_api_changed: 'Thư viện nhận diện trả dữ liệu không đúng định dạng',
    upstream_contract_violation: 'Thư viện nhận diện tự sửa kết quả nên bị từ chối',
    decode_failed: 'Không đọc được ảnh',
    recognition_failed: 'Nhận diện thất bại',
    server_unreachable: 'Mất kết nối tới máy chủ local',
  };
  const errText = (code, message) => `${ERROR_TITLE[code] || 'Không nhận diện được'}. ${message || ''}`.trim();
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
  const WARN_TITLE = {
    low_confidence: 'Độ tin cậy ô thấp',
    confidence_missing: 'Không có độ tin cậy',
    orientation_uncertain: 'Độ tin cậy hướng bàn thấp',
    orientation_confidence_missing: 'Không có độ tin cậy của hướng bàn',
    king_count: 'Vua không hợp lệ',
    pawn_on_back_rank: 'Tốt nằm ở hàng cuối',
    too_many_pieces: 'Số lượng quân bất thường',
    empty_board: 'Bàn cờ trống',
  };
  function renderWarnings(list) {
    const ul = $('rec-warnings'); ul.textContent = '';
    for (const w of list || []) {
      const e = document.createElement('li'); e.dataset.code = w.code;
      const t = document.createElement('strong'); t.textContent = '⚠ ' + (WARN_TITLE[w.code] || 'Cảnh báo') + ': ';
      e.appendChild(t); e.appendChild(document.createTextNode(w.message));
      ul.appendChild(e);
    }
    $('warn-none').hidden = (list || []).length > 0 || !S.rec;
    $('warnbox').dataset.count = String((list || []).length);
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
    S.rec = null; S.cells = []; S.orig = []; S.orientation = null; S.orientationSource = null; S.fenFail = false;
    S.selected = null; S.chk = null; chkSeq++; clearTimeout(chkTimer);
    recPanel.hidden = true; recBox.dataset.state = 'none'; recBox.textContent = '';
    renderWarnings([]); $('rec-info').textContent = ''; $('rec-progress').hidden = true;
    $('overlay').setAttribute('hidden', '');
    $('editor').hidden = true; $('result').hidden = true;
    $('reviewed').checked = false;
    if (hideConfirm) $('redo-confirm').hidden = true;
    resetMeta();
    $('recognize').textContent = 'Nhận diện bàn cờ';
    setPhase('idle');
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
    recState('busy', 'Đang gửi ảnh để nhận diện…'); $('rec-progress').hidden = true; setPhase('recognizing');
    try {
      for (let attempt = 0; attempt < 3; attempt++) {
        const [res, d] = await postRecognize(blob);
        if (my !== recSeq) return;
        if (res.status === 202 && d && d.ok && d.status === 'model_preparing') {
          recState('busy', MODEL_TEXT[d.model.state] || 'Đang chuẩn bị model…'); setPhase('model');
          recProgress(d.model); $('rec-info').textContent = recognizerText(d.model.recognizer);
          const m = await waitModel(my);
          if (my !== recSeq || !m) return;
          $('rec-progress').hidden = true;
          if (m.state !== 'ready') {
            const e = m.error || {};
            recState('error', errText(e.code, e.message) + ' Chưa có kết quả nhận diện. Bấm "Thử lại" để thử lại.');
            recBox.dataset.code = e.code || '';
            $('recognize').textContent = 'Thử lại'; setPhase('failed');
            return;
          }
          recState('busy', 'Đang nhận diện bàn cờ…'); setPhase('recognizing');
          continue; // model sẵn sàng: gửi lại ảnh (ảnh chỉ nằm trong bộ nhớ trình duyệt)
        }
        if (!res.ok || !d || !d.ok) {
          const code = d && d.error && d.error.code;
          const m = (d && d.error && d.error.message) || `Lỗi máy chủ (${res.status}).`;
          recState('error', errText(code, m) + ' Không có kết quả. Bấm "Thử lại" hoặc đổi ảnh.');
          recBox.dataset.code = code || '';
          $('recognize').textContent = 'Thử lại'; setPhase('failed');
          return;
        }
        applyRecognition(d.recognition, keepMeta);
        return;
      }
      recState('error', 'Model chưa sẵn sàng sau nhiều lần thử. Bấm "Thử lại".'); setPhase('failed');
    } catch (e) {
      if (my === recSeq) { recState('error', errText('server_unreachable', 'Kiểm tra movetrace-ui còn chạy rồi bấm "Thử lại".')); recBox.dataset.code = 'server_unreachable'; $('recognize').textContent = 'Thử lại'; setPhase('failed'); }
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
      recState('no_board', 'Không tìm thấy bàn cờ trong ảnh, không có kết quả để chỉnh sửa. ' + (r.reason || '')
        + ' Hãy dùng ảnh chụp rõ toàn bộ bàn cờ rồi thử lại.');
      $('recognize').textContent = 'Thử lại'; setPhase('failed');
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
      recState('ok', 'Đã nhận diện xong (model bên thứ ba), không có cảnh báo. Đủ 64 ô hay độ tin cậy cao không chứng minh kết quả đúng — hãy đối chiếu từng ô với ảnh gốc ở Bước 3.' + detail);
    } else {
      recState('warning', `Kết quả nhận diện KHÔNG chắc chắn (${r.warnings.length} cảnh báo, xem Bước 3) — bắt buộc kiểm tra kỹ và sửa nếu cần.` + detail);
    }
    S.recPhase = r.status === 'ok' ? 'ok' : 'warning';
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
      const SHORT = { k: 'Vua', q: 'Hậu', r: 'Xe', b: 'Tượng', n: 'Mã', p: 'Tốt' };
      const rowLabel = (t) => { const e = document.createElement('span'); e.className = 'palrow'; e.textContent = t; pal.appendChild(e); };
      for (const ch of ['.', 'K', 'Q', 'R', 'B', 'N', 'P', 'k', 'q', 'r', 'b', 'n', 'p']) {
        if (ch === 'K') rowLabel('Trắng');
        if (ch === 'k') rowLabel('Đen');
        const b = document.createElement('button');
        b.type = 'button'; b.dataset.piece = ch; b.className = 'pal ' + (ch === '.' ? 'emptyp' : ch === ch.toUpperCase() ? 'wp' : 'bp');
        b.title = NAMES[ch]; b.setAttribute('aria-label', NAMES[ch]);
        b.innerHTML = ch === '.' ? '<span class="g">∅</span><span class="l">Ô trống</span>'
          : `<span class="g">${glyph(ch)}</span><span class="l">${SHORT[ch.toLowerCase()]}</span>`;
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
      b.title = `${where(i)}: ${NAMES[ch]}${edited ? ` (model đọc: ${NAMES[S.orig[i]]})` : ''}`;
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

  function renderAll() { renderBoard(); renderOrientation(); renderCellInfo(); renderMeta(); renderFlow(); }

  function selectCell(i) { S.selected = i; renderBoard(); renderCellInfo(); renderFlow(); }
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
  $('reviewed').addEventListener('change', () => { renderFlow(); scheduleCheck(); });

  // ====================== Kiểm tra / tạo FEN ======================
  function hideResult() { $('result').hidden = true; $('copy-msg').textContent = ''; renderFlow(); }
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
    S.fenFail = false;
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
        $('problems').textContent = 'Không kiểm tra được (mất kết nối máy chủ local?): ' + e.message;
        $('gen').disabled = true; renderFlow(); return;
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
    const probs = (S.chk && S.chk.problems) || [];
    renderProblems($('problems'), probs, true);
    renderProblems($('board-problems'), probs.filter((p) => stepOf(p.code) === 3 && p.code !== 'board_not_reviewed'), false);
    renderProblems($('meta-problems'), probs.filter((p) => stepOf(p.code) === 4), false);
    $('gen').disabled = !(S.chk && S.chk.ok) || S.chkPending;
    renderCastlingIssues();
    const note = $('ep-note');
    note.textContent = (S.chk && S.chk.en_passant && S.chk.en_passant.note) || '';
    renderFlow();
  }

  // ---- lý do + hướng xử lý cho từng vấn đề (mã do fen_builder trả về) ----
  const BOARD_CODES = ['orientation_unknown', 'uncertain_cells', 'bad_cells', 'board_not_reviewed'];
  const META_CODES = ['bad_side', 'bad_castling', 'bad_en_passant', 'bad_halfmove', 'bad_fullmove', 'metadata_unconfirmed'];
  const stepOf = (code) => (BOARD_CODES.includes(code) ? 3 : META_CODES.includes(code) ? 4 : 5);
  const FIX = {
    orientation_unknown: 'Chọn “Trắng ở dưới” hoặc “Đen ở dưới” đúng theo ảnh (Bước 3).',
    uncertain_cells: 'Chọn quân hoặc ô trống cho từng ô còn lại (Bước 3).',
    bad_cells: 'Nhận diện lại ảnh (Bước 2).',
    board_not_reviewed: 'Đối chiếu bàn cờ với ảnh rồi tick “Đã đối chiếu…” (Bước 3).',
    bad_side: 'Chọn bên đi tiếp (Bước 4).',
    bad_castling: 'Chọn lại các quyền nhập thành (Bước 4).',
    bad_en_passant: 'Chọn “-” hoặc một ô ở hàng 3/6 (Bước 4).',
    bad_halfmove: 'Nhập số nguyên từ 0 (Bước 4).',
    bad_fullmove: 'Nhập số nguyên từ 1 (Bước 4).',
    metadata_unconfirmed: 'Bấm “Xác nhận” từng trường hoặc “Xác nhận cả 5 giá trị đang hiển thị” (Bước 4).',
    bad_castling_right: 'Bỏ quyền này ở Bước 4 nếu vua/xe đã rời vị trí, hoặc sửa lại ô vua/xe ở Bước 3 nếu model đọc sai.',
    position_invalid: 'Kiểm tra lại quân trên bàn (số vua, tốt ở hàng cuối, bên không đi đang bị chiếu…) ở Bước 3, hoặc bên đi tiếp/en passant ở Bước 4.',
    game_over: 'Thế cờ đã kết thúc (chiếu hết hoặc hòa bí). Kiểm tra lại bàn cờ (Bước 3) và bên đi tiếp (Bước 4).',
    fen_syntax: 'Kiểm tra lại bàn cờ (Bước 3) và metadata (Bước 4).',
    validator: 'Kiểm tra lại bàn cờ (Bước 3) và metadata (Bước 4).',
  };
  function renderProblems(box, probs, withFix) {
    box.textContent = '';
    for (const p of probs) {
      const d = document.createElement('p'); d.dataset.code = p.code; d.dataset.step = String(stepOf(p.code));
      d.appendChild(document.createTextNode('✖ ' + p.message));
      if (withFix && FIX[p.code]) {
        const f = document.createElement('span'); f.className = 'fix'; f.textContent = ' → Cách xử lý: ' + FIX[p.code];
        d.appendChild(f);
      }
      box.appendChild(d);
    }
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
      S.fenFail = !r.ok || !r.fen;
      renderConditions();
      if (S.fenFail) { hideResult(); return; }
      showResult(r);
    } catch (e) { S.fenFail = true; $('problems').textContent = 'Không tạo được FEN (mất kết nối máy chủ local?): ' + e.message; renderFlow(); }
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
    const ep = r.en_passant && r.en_passant.note;
    $('result-ep').hidden = !ep;
    $('result-ep').textContent = ep ? '⚠ En passant đã được chuẩn hóa: ' + ep : '';
    $('result').hidden = false;
    $('copy-msg').textContent = '';
    renderFlow();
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
  $('back-edit').addEventListener('click', () => { hideResult(); $('step3').scrollIntoView({ block: 'start' }); $('board').focus({ preventScroll: true }); });
  $('back-meta').addEventListener('click', () => { hideResult(); $('step4').scrollIntoView({ block: 'start' }); $('side-w').focus({ preventScroll: true }); });

  // ====================== Trạng thái các bước (chỉ hiển thị; không đổi dữ liệu) ======================
  function badge(n, state, text) {
    const b = $('badge-' + n); b.dataset.state = state; b.textContent = text;
    const li = document.querySelector(`#stepper li[data-step="${n}"]`); li.dataset.state = state;
  }
  function renderFlow() {
    const hasImg = !!currentBlob, ph = S.recPhase, board = !!(S.rec && S.cells.length);
    const edits = board ? editedCount() : 0, reviewed = $('reviewed').checked;
    const probs = (S.chk && S.chk.problems) || [], codes = probs.map((p) => p.code);
    const boardIssue = !S.orientation || codes.some((c) => stepOf(c) === 3 && c !== 'board_not_reviewed');
    const metaBad = codes.some((c) => stepOf(c) === 4 && c !== 'metadata_unconfirmed') || (S.chk && S.chk.castling && codes.includes('bad_castling_right'));
    const metaUnconfirmed = Object.values(S.sources).some((v) => v === 'default_assumption');
    const fenBad = S.fenFail || codes.some((c) => stepOf(c) === 5);
    const resultShown = !$('result').hidden;

    badge(1, hasImg ? 'done' : 'todo', hasImg ? `Đã chọn ảnh: ${S.imageLabel || 'ảnh'}` : 'Chưa có ảnh');
    const P2 = { idle: ['todo', 'Chưa nhận diện'], model: ['loading', 'Đang tải/nạp model…'], recognizing: ['loading', 'Đang nhận diện…'],
                 ok: ['done', 'Nhận diện xong'], warning: ['warning', 'Nhận diện xong — có cảnh báo'], failed: ['error', 'Thất bại — có thể thử lại'] };
    if (!hasImg) badge(2, 'locked', 'Cần ảnh trước');
    else badge(2, P2[ph][0], P2[ph][1]);
    $('badge-2').dataset.phase = hasImg ? ph : 'none';

    if (!board) { for (const n of [3, 4, 5]) badge(n, 'locked', 'Chưa tới'); }
    else {
      const editing = edits > 0 || S.selected !== null;
      const ed = editing ? ` · đang chỉnh sửa (${edits} ô đã sửa)` : '';
      if (reviewed && !boardIssue) badge(3, 'done', 'Đã xác nhận đối chiếu' + ed);
      else if (!S.orientation) badge(3, 'warning', 'Chưa rõ hướng bàn — hãy chọn' + ed);
      else badge(3, 'todo', 'Chưa xác nhận đối chiếu' + ed);
      $('badge-3').dataset.editing = editing ? '1' : '0';
      if (metaBad) badge(4, 'error', 'Metadata không hợp lệ — xem lý do');
      else if (metaUnconfirmed) badge(4, 'todo', 'Chưa xác nhận metadata');
      else badge(4, 'done', 'Đã xác nhận cả 5 trường');
      if (S.chkPending) badge(5, 'loading', 'Đang kiểm tra…');
      else if (fenBad) badge(5, 'error', 'FEN không hợp lệ — xem lý do');
      else if (S.chk && S.chk.ok) badge(5, resultShown ? 'done' : 'ready', resultShown ? 'Đã tạo FEN' : 'Đủ điều kiện — bấm “Tạo FEN”');
      else badge(5, 'todo', 'Chờ xác nhận ở Bước 3/4');
    }
    badge(6, resultShown ? 'done' : 'locked', resultShown ? 'FEN hợp lệ — có thể copy' : 'Chưa có FEN');

    let st, t;
    if (!hasImg) [st, t] = ['no_image', 'Bước 1: chọn ảnh từ máy, kéo thả hoặc dán (Ctrl+V) ảnh bàn cờ.'];
    else if (ph === 'idle') [st, t] = ['image_ready', 'Bước 2: bấm “Nhận diện bàn cờ”.'];
    else if (ph === 'model') [st, t] = ['model_loading', 'Đang chuẩn bị model nhận diện (lần đầu có thể mất vài phút). Trang vẫn hoạt động bình thường.'];
    else if (ph === 'recognizing') [st, t] = ['recognizing', 'Đang nhận diện bàn cờ…'];
    else if (ph === 'failed') [st, t] = ['recognition_failed', 'Nhận diện chưa thành công: bấm “Thử lại” hoặc đổi ảnh.'];
    else if (resultShown) [st, t] = ['fen_valid', 'Bước 6: FEN đã qua kiểm tra — bấm “Copy FEN”. Nhớ rằng độ khớp với ảnh dựa trên việc bạn đối chiếu.'];
    else if (!reviewed || boardIssue) [st, t] = ['review_pending', `Bước 3: đối chiếu từng ô${S.orientation ? '' : ', chọn hướng bàn'} với ảnh, sửa nếu cần, rồi tick “Đã đối chiếu…”.`];
    else if (metaBad || metaUnconfirmed) [st, t] = ['metadata_pending', 'Bước 4: kiểm tra 5 trường metadata rồi bấm “Xác nhận” (hoặc “Xác nhận cả 5…”).'];
    else if (S.chkPending) [st, t] = ['checking', 'Đang kiểm tra…'];
    else if (fenBad) [st, t] = ['fen_invalid', 'Bước 5: chưa tạo được FEN hợp lệ — xem lý do và cách xử lý.'];
    else if (S.chk && S.chk.ok) [st, t] = ['ready', 'Bước 5: bấm “Tạo FEN”.'];
    else [st, t] = ['checking', 'Đang kiểm tra…'];
    $('next').dataset.state = st; $('next').textContent = t;
  }

  // ====================== Khởi động ======================
  fetch('/api/config').then((r) => r.json()).then((c) => {
    if (c && c.ok) { cfg = c; $('maxmb').textContent = String(Math.round(c.max_bytes / 1024 / 1024)); }
  }).catch(() => {});
  renderMeta();
  renderFlow();
  zone.focus();
})();
