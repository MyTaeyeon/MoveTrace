// Test trình duyệt thật cho luồng Screenshot → FEN. Dùng: node run_fen.js <url> <fixtures-dir>  (cần manifest.json trong fixtures-dir)
// Paste/drop mô phỏng bằng ClipboardEvent/DragEvent. Ảnh là ảnh TỔNG HỢP; không chứng minh độ chính xác trên ảnh thật.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [url, dir] = process.argv.slice(2);
const M = JSON.parse(fs.readFileSync(path.join(dir, 'manifest.json'), 'utf8'));
const results = [];
const check = (name, cond, extra) => results.push({ name, ok: !!cond, extra: cond ? '' : JSON.stringify(extra) });

async function mkTransfer(page, files) {
  const arr = files.map((f) => ({ name: f, b64: fs.readFileSync(path.join(dir, f)).toString('base64'), type: f.endsWith('.txt') ? 'text/plain' : 'image/png' }));
  return page.evaluateHandle((arr) => {
    const dt = new DataTransfer();
    for (const f of arr) dt.items.add(new File([Uint8Array.from(atob(f.b64), (c) => c.charCodeAt(0))], f.name, { type: f.type }));
    return dt;
  }, arr);
}
async function paste(page, f) {
  const dt = await mkTransfer(page, [f]);
  await page.evaluate((dt) => document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })), dt);
}
const $text = (page, sel) => page.textContent(sel);
const pieces = (page) => page.$$eval('#board .sq', (bs) => bs.map((b) => b.dataset.piece).join(''));
const settled = (page) => page.waitForSelector('#conditions[data-pending="0"]', { state: 'attached' });
const genEnabled = (page) => page.isEnabled('#gen');
async function importImage(page, f) {
  const before = await page.getAttribute('#img', 'src');
  await paste(page, f);
  await page.waitForFunction((b) => document.getElementById('img').getAttribute('src') !== b && document.getElementById('msg').className === 'ok', before);
}
async function recognize(page) {
  await page.click('#recognize');
  await page.waitForFunction(() => { const r = document.getElementById('rec-status'); return !r.hidden && r.dataset.state !== 'busy'; });
  return page.getAttribute('#rec-status', 'data-state');
}
async function selectCell(page, i) { await page.click(`#board .sq[data-i="${i}"]`); }
async function setPiece(page, i, ch) { await selectCell(page, i); await page.click(`#palette [data-piece="${ch}"]`); await settled(page); }
async function genFen(page) {
  await settled(page);
  if (!(await genEnabled(page))) return null;
  await page.click('#gen');
  await page.waitForSelector('#result:not([hidden])');
  return page.getAttribute('#fen-text', 'data-fen');
}
async function setMeta(page, o) {
  if (o.side) await page.check(`#side-${o.side}`);
  if (o.ep !== undefined) await page.selectOption('#ep', o.ep);
  if (o.half !== undefined) await page.fill('#halfmove', o.half);
  if (o.full !== undefined) await page.fill('#fullmove', o.full);
  await settled(page);
}
const problems = (page) => page.$$eval('#problems p', (ps) => ps.map((p) => p.dataset.code + ': ' + p.textContent));

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext();
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(url).origin });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('#dropzone');

  // ---------- chưa hiệu chuẩn ----------
  check('recognize button disabled with no image', !(await page.isEnabled('#recognize')));
  await importImage(page, 'board_a.png');
  check('recognize enabled after import', await page.isEnabled('#recognize'));
  check('calibration status: not calibrated', (await $text(page, '#calib-status')).includes('chưa hiệu chuẩn'));
  check('state not_calibrated before calibration', (await recognize(page)) === 'not_calibrated');
  check('no editor/board when not calibrated', !(await page.isVisible('#editor')));

  // ---------- hiệu chuẩn: ảnh sai bị từ chối, ảnh đúng được nhận ----------
  let [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#calib-start-pick')]);
  await chooser.setFiles(path.join(dir, 'not_start.png'));
  await page.waitForFunction(() => document.getElementById('calib-msg').className === 'error');
  check('calibration with non-start image rejected', (await $text(page, '#calib-msg')).includes('Hiệu chuẩn thất bại') && (await $text(page, '#calib-status')).includes('chưa hiệu chuẩn'), await $text(page, '#calib-msg'));
  [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#calib-start-pick')]);
  await chooser.setFiles(path.join(dir, 'start.png'));
  await page.waitForFunction(() => document.getElementById('calib-status').dataset.state === 'ok');
  check('calibration ok shows labels/orientation capability', (await $text(page, '#calib-status')).includes('nhãn tọa độ'), await $text(page, '#calib-status'));
  [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#calib-hl-pick')]);
  await chooser.setFiles(path.join(dir, 'start_hl.png'));
  await page.waitForFunction(() => document.getElementById('calib-status').textContent.includes('có highlight'));
  check('highlight calibration recorded', true);

  // ---------- nhận diện thành công, bàn cờ, tọa độ, hướng ----------
  check('recognition ok state', (await recognize(page)) === 'ok', await $text(page, '#rec-status'));
  check('ok message says experimental + not proof', /experimental/.test(await $text(page, '#rec-status')) && /chưa chứng minh/.test(await $text(page, '#rec-status')));
  check('board has 64 squares', (await page.$$('#board .sq')).length === 64);
  check('recognized pieces match ground truth (synthetic)', (await pieces(page)) === M.a.cells, await pieces(page));
  check('ranks labels white_bottom 8..1', (await page.$$eval('#ranks span', (s) => s.map((x) => x.textContent).join(''))) === '87654321');
  check('files labels a..h', (await page.$$eval('#files span', (s) => s.map((x) => x.textContent).join(''))) === 'abcdefgh');
  check('orientation auto-detected + locked', (await page.isChecked('#ori-white')) && (await page.isDisabled('#ori-white')) && (await $text(page, '#ori-note')).includes('Tự phát hiện'));
  check('no uncertain cells highlighted', (await page.$$('#board .sq.unc')).length === 0);
  check('pieces have colour classes', (await page.$$('#board .sq.wpc')).length > 0 && (await page.$$('#board .sq.bpc')).length > 0);

  // ---------- metadata mặc định = giả định ----------
  for (const f of ['side', 'castling', 'en_passant', 'halfmove', 'fullmove']) {
    check(`default ${f} labelled as assumption`, (await $text(page, `#src-${f}`)).includes('Giả định mặc định'), await $text(page, `#src-${f}`));
  }
  check('defaults values', (await page.isChecked('#side-w')) && (await page.inputValue('#halfmove')) === '0' && (await page.inputValue('#fullmove')) === '1' && (await page.inputValue('#ep')) === '-');
  for (const r of ['K', 'Q', 'k', 'q']) check(`default castling ${r} checked`, await page.isChecked(`#cs-${r}`));

  // ---------- quyền nhập thành không hợp lệ: báo lý do, KHÔNG tự xóa ----------
  await settled(page);
  check('invalid default castling blocks generation', !(await genEnabled(page)));
  const issues = await page.$$eval('#cs-issues [data-right]', (ds) => ds.filter((d) => d.tagName === 'DIV').map((d) => d.dataset.right + ' ' + d.textContent));
  check('each invalid castling right explained with reason + suggestion', issues.length === 4 && issues.every((t) => /không/i.test(t) && /Bỏ quyền/.test(t)), issues);
  check('castling not auto-removed', (await page.$$eval('#metaform input[data-right]:checked', (x) => x.length)) === 4);
  check('problems list shows castling error', (await problems(page)).some((p) => p.startsWith('bad_castling_right')));
  check('no result shown', !(await page.isVisible('#result')));
  for (const r of ['K', 'Q', 'k', 'q']) await page.click(`#cs-issues button[data-right="${r}"]`);
  await settled(page);
  check('user removal changes source to user-entered', (await $text(page, '#src-castling')).includes('người dùng nhập'), await $text(page, '#src-castling'));
  check('gen enabled once conditions satisfied', await genEnabled(page), await problems(page));
  const fenA = await genFen(page);
  check('FEN equals python-chess reference', fenA === M.a.fen, [fenA, M.a.fen]);
  check('result shows 3 levels incl. history unverified', /CHƯA được xác minh/.test(await $text(page, '#result-notes')) && /Mức 1/.test(await $text(page, '#result-notes')) && /Mức 2/.test(await $text(page, '#result-notes')));
  check('result flags default metadata as assumption', /giả định mặc định/i.test(await $text(page, '#result-notes')) && /không được xác minh/i.test(await $text(page, '#history-warning')));
  check('result states no analysis was run', /chưa được đưa vào Engine/.test(await $text(page, '#result')));

  // ---------- copy ----------
  await page.click('#copy');
  await page.waitForFunction(() => document.getElementById('copy-msg').textContent.length > 0);
  const clip = await page.evaluate(() => navigator.clipboard.readText());
  check('copy FEN exact (clipboard API)', clip === fenA, [clip, fenA]);
  await page.evaluate(() => { Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('no')) }, configurable: true }); });
  await page.evaluate(() => { document.getElementById('copy-msg').textContent = ''; });
  await page.click('#copy');
  await page.waitForFunction(() => document.getElementById('copy-msg').textContent.length > 0);
  const msgFallback = await $text(page, '#copy-msg');
  check('copy fallback reports honestly (copied or selected)', /Đã copy FEN|đã được chọn sẵn/.test(msgFallback), msgFallback);

  // ---------- quay lại chỉnh sửa; sửa làm kết quả cũ mất hiệu lực ----------
  await page.click('#back-edit');
  check('back to edit hides result, keeps board', !(await page.isVisible('#result')) && (await pieces(page)) === M.a.cells);
  await genFen(page);
  await setPiece(page, M.a.piece_idx, 'n');
  check('editing invalidates previous result', !(await page.isVisible('#result')));
  check('edited cell marked', (await page.$$('#board .sq.edited')).length === 1);
  check('manual change piece→piece reflected in FEN', (await genFen(page)) === M.a.fen_piece_to_n, await problems(page));
  await setPiece(page, M.a.piece_idx, '.');
  check('manual change piece→empty reflected in FEN', (await genFen(page)) === M.a.fen_piece_to_empty, await problems(page));
  await setPiece(page, M.a.empty_idx, 'Q');
  check('manual change empty→piece reflected in FEN', (await genFen(page)) === M.a.fen_empty_to_Q, await problems(page));
  check('result lists the edited squares', (await $text(page, '#result-notes')).includes(M.a.edited_sq_names), await $text(page, '#result-notes'));
  // khôi phục
  await selectCell(page, M.a.piece_idx); await page.click('#restore'); await selectCell(page, M.a.empty_idx); await page.click('#restore'); await settled(page);
  check('restore returns recognised values', (await pieces(page)) === M.a.cells && (await page.$$('#board .sq.edited')).length === 0);
  // bàn phím
  await page.focus('#board'); await selectCell(page, M.a.empty_idx);
  await page.keyboard.press('R'); await settled(page);
  check('keyboard sets piece', (await pieces(page))[M.a.empty_idx] === 'R');
  await page.keyboard.press('Delete'); await settled(page);
  check('keyboard clears cell', (await pieces(page))[M.a.empty_idx] === '.');
  // xóa vua đen => lỗi cụ thể, không có FEN
  await setPiece(page, M.a.bk_idx, '.');
  check('removing black king gives specific error, no FEN', !(await genEnabled(page)) && (await problems(page)).some((p) => p.includes('thiếu vua đen')), await problems(page));
  await selectCell(page, M.a.bk_idx); await page.click('#restore'); await settled(page);

  // ---------- metadata không hợp lệ + giá trị người dùng ----------
  await setMeta(page, { half: 'abc' });
  check('invalid halfmove rejected, not fixed', !(await genEnabled(page)) && (await problems(page)).some((p) => p.startsWith('bad_halfmove')) && (await page.inputValue('#halfmove')) === 'abc');
  await setMeta(page, { half: '-3' });
  check('negative halfmove rejected', (await problems(page)).some((p) => p.startsWith('bad_halfmove')));
  await setMeta(page, { half: '12', full: '0' });
  check('fullmove 0 rejected', (await problems(page)).some((p) => p.startsWith('bad_fullmove')));
  await setMeta(page, { full: '', });
  check('empty fullmove rejected', (await problems(page)).some((p) => p.startsWith('bad_fullmove')) && !(await genEnabled(page)));
  await setMeta(page, { full: '37', side: 'b' });
  check('user metadata labelled', (await $text(page, '#src-halfmove')).includes('người dùng nhập') && (await $text(page, '#src-fullmove')).includes('người dùng nhập') && (await $text(page, '#src-side')).includes('người dùng nhập'));
  check('en passant still default-assumed', (await $text(page, '#src-en_passant')).includes('Giả định mặc định'));
  const fenB = await genFen(page);
  check('side/halfmove/fullmove reflected in FEN', fenB === M.a.fen_meta, [fenB, M.a.fen_meta]);
  await page.click('#back-edit');
  await page.click('[data-confirm="en_passant"]'); await settled(page);
  check('confirm button marks metadata as user-confirmed', (await $text(page, '#src-en_passant')).includes('người dùng xác nhận'), await $text(page, '#src-en_passant'));
  await setMeta(page, { ep: 'e3' });    // bên đi tiếp là Đen nhưng không có tốt trắng e4 -> ô en passant không hợp lệ
  check('invalid en passant square rejected with reason', !(await genEnabled(page)) && (await problems(page)).some((p) => /en passant/.test(p)), await problems(page));
  await setMeta(page, { ep: '-', side: 'w', half: '0', full: '1' });

  // ---------- đổi ảnh: kết quả cũ bị xóa; nhận diện lại có xác nhận ----------
  await setPiece(page, M.a.piece_idx, 'n');
  await page.click('#recognize');
  check('re-recognize with edits asks confirmation', await page.isVisible('#redo-confirm') && /1 ô/.test(await $text(page, '#redo-text')));
  await page.click('#redo-no');
  check('keeping edits keeps board', (await page.$$('#board .sq.edited')).length === 1 && !(await page.isVisible('#redo-confirm')));
  await page.click('#recognize'); await page.click('#redo-yes');
  await page.waitForFunction(() => document.getElementById('rec-status').dataset.state === 'ok' && document.querySelectorAll('#board .sq.edited').length === 0);
  check('re-recognize resets edits', (await pieces(page)) === M.a.cells);

  // ---------- ô uncertain ----------
  await importImage(page, 'board_occl.png');
  check('new image clears previous board/result', !(await page.isVisible('#editor')) && !(await page.isVisible('#result')));
  check('metadata back to assumption on new image', (await $text(page, '#src-halfmove')).includes('Giả định mặc định'));
  check('uncertain state', (await recognize(page)) === 'uncertain', await $text(page, '#rec-status'));
  const unc = await page.$$eval('#board .sq.unc', (b) => b.map((x) => +x.dataset.i));
  check('uncertain cells highlighted and equal server result', unc.length >= 1 && unc.includes(M.occl.cell), unc);
  await settled(page);
  check('uncertain cell is "?" not empty', (await pieces(page))[M.occl.cell] === '?');
  check('uncertain cell not editable-by-default: gen disabled', !(await genEnabled(page)));
  check('conditions mention uncertain', (await problems(page)).some((p) => p.startsWith('uncertain_cells')), await problems(page));
  await selectCell(page, M.occl.cell);
  check('cell info explains reason', /chưa xác định/.test(await $text(page, '#cellinfo')) && /Nhận diện: chưa xác định \(/.test(await $text(page, '#cellinfo')), await $text(page, '#cellinfo'));
  for (const i of unc) await setPiece(page, i, M.occl.truth[i]);
  check('after resolving every ? cell, no uncertain remain', (await page.$$('#board .sq.unc')).length === 0 && !(await pieces(page)).includes('?'));
  for (const r of ['K', 'Q', 'k', 'q']) { if (await page.isChecked(`#cs-${r}`)) await page.uncheck(`#cs-${r}`); }
  await settled(page);
  check('FEN after resolving uncertain cells equals reference', (await genFen(page)) === M.occl.fen, [await problems(page), M.occl.fen]);

  // ---------- hướng không xác định ----------
  await importImage(page, 'board_nolabels.png');
  check('no-labels image recognized', (await recognize(page)) === 'ok');
  check('orientation unknown: radios enabled and unchecked', !(await page.isChecked('#ori-white')) && !(await page.isChecked('#ori-black')) && !(await page.isDisabled('#ori-white')));
  check('orientation unknown warning', /KHÔNG xác định được hướng/.test(await $text(page, '#ori-note')));
  check('coordinate labels unknown shown as ?', (await page.$$eval('#ranks span', (s) => s.map((x) => x.textContent).join(''))) === '????????');
  await settled(page);
  check('cannot generate without orientation', !(await genEnabled(page)) && (await problems(page)).some((p) => p.startsWith('orientation_unknown')), await problems(page));
  await page.check('#ori-black'); await settled(page);
  check('choosing orientation updates coordinates', (await page.$$eval('#ranks span', (s) => s.map((x) => x.textContent).join(''))) === '12345678' && (await page.$$eval('#files span', (s) => s.map((x) => x.textContent).join(''))) === 'hgfedcba');
  for (const r of ['K', 'Q', 'k', 'q']) { if (await page.isChecked(`#cs-${r}`)) await page.uncheck(`#cs-${r}`); }
  await settled(page);
  check('FEN with user-chosen orientation (black at bottom) equals reference', (await genFen(page)) === M.nolabels.fen_black_bottom, [await problems(page), M.nolabels.fen_black_bottom]);
  await page.click('#back-edit');
  await page.check('#ori-white'); await settled(page);
  check('other orientation gives different FEN (user choice respected)', (await genFen(page)) !== M.nolabels.fen_black_bottom);

  // ---------- thế khởi đầu: mọi mặc định hợp lệ ----------
  await importImage(page, 'board_start.png');
  check('start position recognized', (await recognize(page)) === 'ok');
  check('start position FEN equals standard FEN with default metadata', (await genFen(page)) === M.start.fen, await problems(page));
  check('start result warns defaults are assumptions', /Giả định|giả định/.test(await $text(page, '#result-notes')));
  await page.click('#back-edit');

  // ---------- en passant: giữ / chuẩn hóa thành "-" được nói rõ ----------
  await importImage(page, 'board_ep.png');
  await recognize(page);
  for (const r of ['K', 'Q', 'k', 'q']) { if (await page.isChecked(`#cs-${r}`)) await page.uncheck(`#cs-${r}`); }
  await setMeta(page, { side: 'b', ep: 'e3' });
  check('ep kept when capture exists', (await genFen(page)) === M.ep.fen_kept, [await problems(page), M.ep.fen_kept]);
  await page.click('#back-edit');
  await setPiece(page, M.ep.pawn_idx, '.');
  check('ep without capturer: note shown before generating', /chuẩn hóa thành '-'/.test(await $text(page, '#ep-note')), await $text(page, '#ep-note'));
  check('ep normalised to "-" and stated in result', (await genFen(page)) === M.ep.fen_norm && /chuẩn hóa thành '-'/.test(await $text(page, '#result-notes')));

  // ---------- popup/che lớn, theme sai, ảnh không hỗ trợ ----------
  await importImage(page, 'board_popup.png');
  const stPopup = await recognize(page);
  check('big popup: not accepted as ok', stPopup !== 'ok', stPopup);
  check('big popup: either no board or uncertain cells block FEN', stPopup === 'no_board' || stPopup === 'rejected' ? !(await page.isVisible('#editor')) : !(await genEnabled(page)), stPopup);
  await importImage(page, 'board_brown.png');
  const stBrown = await recognize(page);
  check('theme mismatch: not accepted as ok', stBrown !== 'ok', stBrown);
  await importImage(page, 'board_drag.png');
  const stDrag = await recognize(page);
  check('dragged piece: not ok; FEN blocked', stDrag !== 'ok' && (!(await page.isVisible('#editor')) || !(await genEnabled(page))), stDrag);
  await importImage(page, 'board_arrow.png');
  const stArrow = await recognize(page);
  check('arrow: not ok; FEN blocked', stArrow !== 'ok' && (!(await page.isVisible('#editor')) || !(await genEnabled(page))), stArrow);
  await importImage(page, 'solid.png');
  check('no board found state', (await recognize(page)) === 'no_board' && !(await page.isVisible('#editor')), await $text(page, '#rec-status'));
  await importImage(page, 'tiny.png');
  check('too small state', (await recognize(page)) === 'too_small', await $text(page, '#rec-status'));
  await page.click('#clear');
  check('recognize disabled after clear; panels hidden', !(await page.isEnabled('#recognize')) && !(await page.isVisible('#editor')) && !(await page.isVisible('#rec-status')));

  // ---------- highlight: sau hiệu chuẩn highlight được đọc đúng ----------
  await importImage(page, 'board_hl.png');
  check('highlighted board read ok after highlight calibration', (await recognize(page)) === 'ok' && (await pieces(page)) === M.hl.cells, await $text(page, '#rec-status'));
  // xóa hiệu chuẩn -> không nhận diện được nữa
  await page.click('#calib-reset');
  await page.waitForFunction(() => document.getElementById('calib-status').dataset.state === 'none');
  check('reset calibration → not_calibrated again', (await recognize(page)) === 'not_calibrated');

  check('no page errors', errors.length === 0, errors);
  await browser.close();
  for (const r of results) console.log((r.ok ? 'ok   ' : 'FAIL ') + r.name + (r.ok ? '' : ' :: ' + r.extra));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})().catch((e) => {
  for (const r of results) console.log((r.ok ? 'ok   ' : 'FAIL ') + r.name + (r.ok ? '' : ' :: ' + r.extra));
  console.error('CRASH', String(e).slice(0, 600)); process.exit(2);
});
