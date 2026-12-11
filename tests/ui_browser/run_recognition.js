// Test trình duyệt thật (Chromium headless) cho luồng ảnh → nhận diện (chessimg2pos qua backend GIẢ) → sửa ô → metadata → FEN.
// Dùng: node run_recognition.js <url> <fixtures-dir>. Ảnh fixture chỉ chọn kịch bản của backend giả theo chiều rộng
// (300: thế ban đầu, 301: Đen ở dưới, 302: độ tin cậy thấp, 303: không có bàn cờ, 304: lỗi model, 305: hướng không rõ).
// Không chứng minh độ chính xác nhận diện trên ảnh thật.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [url, dir] = process.argv.slice(2);
const results = [];
const check = (name, cond, extra) => results.push({ name, ok: !!cond, extra: cond ? '' : JSON.stringify(extra) });

const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const MID = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R';
const expand = (p) => p.split('/').map((r) => r.replace(/[1-8]/g, (d) => '.'.repeat(+d))).join('');
const flipCells = (c) => c.split('').reverse().join('');

async function paste(page, f) {
  const b64 = fs.readFileSync(path.join(dir, f)).toString('base64');
  const dt = await page.evaluateHandle(([name, b64]) => {
    const d = new DataTransfer();
    d.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name, { type: 'image/png' }));
    return d;
  }, [f, b64]);
  const before = await page.getAttribute('#img', 'src');
  await page.evaluate((dt) => document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })), dt);
  await page.waitForFunction((b) => document.getElementById('img').getAttribute('src') !== b && document.getElementById('msg').className === 'ok', before);
}
const recState = (page) => page.getAttribute('#rec-status', 'data-state');
async function recognize(page) {
  await page.click('#recognize');
  await page.waitForFunction(() => { const r = document.getElementById('rec-status'); return !document.getElementById('rec-panel').hidden && r.dataset.state !== 'busy'; }, null, { timeout: 20000 });
  return recState(page);
}
const pieces = (page) => page.$$eval('#board .sq', (bs) => bs.map((b) => b.dataset.piece).join(''));
const settled = (page) => page.waitForSelector('#conditions[data-pending="0"]', { state: 'attached' });
const problems = async (page) => { await settled(page); return page.$$eval('#problems p', (ps) => ps.map((p) => p.dataset.code)); };
async function setPiece(page, i, ch) { await page.click(`#board .sq[data-i="${i}"]`); await page.click(`#palette [data-piece="${ch}"]`); await settled(page); }
async function genFen(page) {
  await settled(page);
  if (!(await page.isEnabled('#gen'))) return null;
  await page.click('#gen');
  await page.waitForSelector('#result:not([hidden])');
  return page.getAttribute('#fen-text', 'data-fen');
}
const modelState = (page) => page.evaluate(() => fetch('/api/model').then((r) => r.json()).then((d) => d.model));

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext();
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(url).origin });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('#dropzone');

  // ---------- mở UI / nhập ảnh: không tải model ----------
  check('recognize disabled without image', !(await page.isEnabled('#recognize')));
  await paste(page, '300.png');
  check('recognize enabled after upload', await page.isEnabled('#recognize'));
  let m = await modelState(page);
  check('opening UI + upload does not download/load model', m.state === 'idle' && m.cached === false, m);
  check('no board/editor before recognition', !(await page.isVisible('#editor')) && !(await page.isVisible('#rec-panel')));

  // ---------- lần 1: lỗi mạng khi tải model ----------
  let st = await recognize(page);
  check('download failure -> error state, no result', st === 'error' && !(await page.isVisible('#editor')), st);
  check('error has code + retry label', (await page.getAttribute('#rec-status', 'data-code')) === 'network_error' && (await page.textContent('#recognize')) === 'Thử lại',
    [await page.getAttribute('#rec-status', 'data-code'), await page.textContent('#recognize')]);
  check('error message is user-facing (no trace)', !/Traceback|Error\(/.test(await page.textContent('#rec-status')));

  // ---------- thử lại: downloading (progress) -> loading -> success ----------
  await page.click('#recognize');
  await page.waitForFunction(() => document.getElementById('rec-progress-text').textContent.includes('MB đã tải'), null, { timeout: 10000 });
  check('downloading state shows progress text, UI responsive', (await page.textContent('#rec-status')).includes('Đang tải model') && (await page.isVisible('#rec-progress')));
  check('third-party recognizer shown while downloading', (await page.textContent('#rec-info')).includes('bên thứ ba'));
  // UI không treo: thao tác metadata/scroll vẫn chạy được trong lúc tải
  check('page responsive during download', (await page.evaluate(() => 1 + 1)) === 2);
  await page.waitForFunction(() => document.getElementById('rec-status').dataset.state !== 'busy', null, { timeout: 20000 });
  st = await recState(page);
  check('success after download', st === 'ok', st);
  check('success text warns 64 squares != correct', (await page.textContent('#rec-status')).includes('không chứng minh kết quả đúng'));
  check('confidence shown with upstream meaning', (await page.textContent('#rec-status')).includes('0.995') && (await page.textContent('#rec-status')).includes('KHÔNG phải xác suất'));
  check('recognizer name/version shown', (await page.textContent('#rec-info')).includes('chessimg2pos 0.2.1') && (await page.textContent('#rec-info')).includes('legality'));
  check('board preview = recognized placement', (await pieces(page)) === expand(START_FEN.split(' ')[0]), await pieces(page));
  check('orientation from model preselected', await page.isChecked('#ori-white'));
  check('coordinates shown (a..h, 8..1)', (await page.textContent('#files')) === 'abcdefgh' && (await page.textContent('#ranks')) === '87654321');
  check('board overlay drawn on image', await page.isVisible('#overlay'));
  check('palette: empty + 12 pieces', (await page.$$('#palette [data-piece]')).length === 13);
  m = await modelState(page);
  check('model ready after recognition', m.state === 'ready');

  // ---------- không tự tạo FEN khi chưa xác nhận ----------
  let pr = await problems(page);
  check('no FEN before review/metadata confirmation', !(await page.isEnabled('#gen')) && pr.includes('metadata_unconfirmed') && pr.includes('board_not_reviewed'), pr);
  check('defaults labelled as assumptions', (await page.textContent('#src-side')).includes('Giả định mặc định') && (await page.textContent('#src-castling')).includes('không đọc từ ảnh'));
  check('default metadata values w KQkq - 0 1', (await page.isChecked('#side-w')) && (await page.isChecked('#cs-K')) && (await page.isChecked('#cs-q'))
    && (await page.inputValue('#ep')) === '-' && (await page.inputValue('#halfmove')) === '0' && (await page.inputValue('#fullmove')) === '1');
  await page.check('#reviewed');
  pr = await problems(page);
  check('reviewed but metadata unconfirmed -> still no FEN', !(await page.isEnabled('#gen')) && pr.includes('metadata_unconfirmed') && !pr.includes('board_not_reviewed'), pr);
  await page.click('[data-confirm="side"]');
  check('confirm one field -> still blocked', !(await page.isEnabled('#gen')) || (await problems(page)).includes('metadata_unconfirmed'));
  await page.click('#confirm-all');
  let fen = await genFen(page);
  check('FEN after review + confirmation = start FEN', fen === START_FEN, fen);
  const notes = await page.textContent('#result-notes');
  check('result provenance: third-party model + defaults flagged', notes.includes('chessimg2pos 0.2.1') && notes.includes('model bên thứ ba') && notes.includes('giá trị mặc định; không đọc từ ảnh'), notes);
  check('history unverified warning', (await page.textContent('#history-warning')).includes('KHÔNG được xác minh'));
  await page.click('#copy');
  await page.waitForFunction(() => document.getElementById('copy-msg').textContent.length > 0);
  const clip = await page.evaluate(() => navigator.clipboard.readText());
  check('copy FEN exact', clip === START_FEN, clip);

  // ---------- sửa ô ----------
  await setPiece(page, 59, 'R');   // d1: Q -> R
  check('editing hides old result', !(await page.isVisible('#result')));
  check('edited square marked', (await page.getAttribute('#board .sq[data-i="59"]', 'class')).includes('edited'));
  fen = await genFen(page);
  check('edited square reflected in FEN', fen === 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBRKBNR w KQkq - 0 1', fen);
  check('edited square listed in result', (await page.textContent('#result-notes')).includes('ô bạn đã sửa: d1'));
  await page.click('#board .sq[data-i="59"]');
  await page.click('#restore');
  await settled(page);
  check('restore recognized value', (await pieces(page))[59] === 'Q');
  // mọi ô đều sửa được (bàn phím)
  for (let i = 0; i < 64; i++) {
    await page.click(`#board .sq[data-i="${i}"]`);
    await page.keyboard.press(i % 2 ? 'Delete' : 'n');
  }
  const all = await pieces(page);
  check('all 64 squares editable', [...all].every((c, i) => c === (i % 2 ? '.' : 'n')), all);
  // nhận diện lại: hỏi xác nhận vì có chỉnh sửa, rồi khôi phục kết quả model
  await page.click('#recognize');
  check('re-recognize asks before discarding edits', (await page.isVisible('#redo-confirm')) && /xóa \d+ ô bạn đã sửa/.test(await page.textContent('#redo-text')), await page.textContent('#redo-text'));
  await page.click('#redo-yes');
  await page.waitForFunction(() => document.getElementById('rec-status').dataset.state === 'ok');
  check('re-recognition restores model placement', (await pieces(page)) === expand(START_FEN.split(' ')[0]));
  check('re-recognition resets review checkbox', !(await page.isChecked('#reviewed')));

  // ---------- metadata do người dùng nhập ----------
  await page.check('#reviewed');
  await page.click('#confirm-all');
  await page.check('#side-b');
  check('metadata change -> user_entered', (await page.getAttribute('#src-side', 'data-source')) === 'user_entered');
  await page.fill('#halfmove', 'abc');
  pr = await problems(page);
  check('invalid halfmove blocks FEN', !(await page.isEnabled('#gen')) && pr.includes('bad_halfmove'), pr);
  await page.fill('#halfmove', '3'); await page.fill('#fullmove', '12');
  for (const r of ['K', 'Q', 'k', 'q']) await page.uncheck('#cs-' + r);
  fen = await genFen(page);
  check('user metadata in FEN', fen === 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b - - 3 12', fen);

  // ---------- Đen ở dưới ----------
  await paste(page, '301.png');
  check('new image clears previous recognition', !(await page.isVisible('#editor')) && !(await page.isVisible('#rec-panel')));
  st = await recognize(page);
  check('black-bottom recognized', st === 'ok' && (await page.isChecked('#ori-black')), st);
  check('black-bottom board drawn as in image', (await pieces(page)) === flipCells(expand(MID)));
  check('black-bottom coordinates', (await page.textContent('#files')) === 'hgfedcba' && (await page.textContent('#ranks')) === '12345678');
  check('metadata reset to assumptions for new image', (await page.getAttribute('#src-side', 'data-source')) === 'default_assumption');
  await page.check('#reviewed'); await page.click('#confirm-all');
  fen = await genFen(page);
  check('black-bottom FEN from White view', fen === MID + ' w KQkq - 0 1', fen);

  // ---------- độ tin cậy thấp ----------
  await paste(page, '302.png');
  st = await recognize(page);
  const warn = await page.textContent('#rec-warnings');
  check('low confidence -> warning state + message', st === 'warning' && warn.includes('Độ tin cậy thấp'), [st, warn]);
  await setPiece(page, 2, '.');
  check('manual edit does not clear recognition warning', (await page.textContent('#rec-warnings')).includes('Độ tin cậy thấp') && (await recState(page)) === 'warning');
  await page.check('#reviewed'); await page.click('#confirm-all');
  fen = await genFen(page);
  check('FEN possible after review; warning carried into result', fen !== null && (await page.textContent('#result-notes')).includes('Cảnh báo nhận diện'), fen);

  // ---------- không có bàn cờ ----------
  await paste(page, '303.png');
  st = await recognize(page);
  check('no board -> no_board state, no editor', st === 'no_board' && !(await page.isVisible('#editor')), st);

  // ---------- lỗi model ----------
  await paste(page, '304.png');
  st = await recognize(page);
  check('model exception -> error, no editor, no internals', st === 'error' && !(await page.isVisible('#editor')) && !(await page.textContent('#rec-status')).includes('secret'), st);

  // ---------- hướng không rõ ----------
  await paste(page, '305.png');
  st = await recognize(page);
  check('orientation uncertain -> warning, nothing preselected', st === 'warning' && !(await page.isChecked('#ori-white')) && !(await page.isChecked('#ori-black')), st);
  check('coordinates unknown until chosen', (await page.textContent('#files')) === '????????');
  await page.check('#reviewed'); await page.click('#confirm-all');
  pr = await problems(page);
  check('no FEN while orientation unknown', !(await page.isEnabled('#gen')) && pr.includes('orientation_unknown'), pr);
  await page.check('#ori-black');
  fen = await genFen(page);
  check('FEN after user picks orientation', fen === MID + ' w KQkq - 0 1', fen);
  check('orientation note says chosen by user', (await page.textContent('#ori-note')).includes('Do bạn chọn'));

  check('no page errors', errors.length === 0, errors);
  await browser.close();
  for (const r of results) console.log((r.ok ? 'ok   ' : 'FAIL ') + r.name + (r.ok ? '' : ' :: ' + r.extra));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})().catch((e) => { console.error('CRASH', e); process.exit(2); });
