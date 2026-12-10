(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const zone = $('dropzone'), empty = $('empty'), preview = $('preview'), img = $('img'),
        meta = $('meta'), msg = $('msg'), fileInput = $('file');
  let cfg = { max_bytes: 10 * 1024 * 1024 };
  let seq = 0;          // chỉ kết quả của yêu cầu mới nhất được áp dụng
  let objectUrl = null;

  function status(text, cls) { msg.textContent = text; msg.className = cls; }
  const fmtMB = (n) => (n / 1024 / 1024).toFixed(1) + ' MB';

  function showImage(blob, info, label) {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(blob);
    img.src = objectUrl;
    meta.textContent = `${label} · ${info.width}×${info.height} · ${info.format} · ${fmtMB(info.size_bytes)}`;
    empty.hidden = true; preview.hidden = false;
  }

  function clearImage(announce) {
    seq++;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null; img.removeAttribute('src');
    preview.hidden = true; empty.hidden = false; zone.classList.remove('busy');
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
      status(`Đã nhập ảnh từ ${source === 'clipboard' ? 'Clipboard' : 'file'}. Chưa nhận diện bàn cờ, chưa có FEN.`, 'ok');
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
    if (imgs.length === 0) {
      return status(items.some((i) => i.kind === 'file')
        ? 'Clipboard chứa file nhưng không phải ảnh.'
        : 'Clipboard không chứa ảnh. Hãy copy screenshot rồi nhấn Ctrl+V.', 'error');
    }
    const f = imgs[0].getAsFile();
    if (!f) return status('Không đọc được ảnh từ clipboard.', 'error');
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

  fetch('/api/config').then((r) => r.json()).then((c) => {
    if (c && c.ok) { cfg = c; $('maxmb').textContent = String(Math.round(c.max_bytes / 1024 / 1024)); }
  }).catch(() => {});
  zone.focus();
})();
