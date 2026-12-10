// Test trình duyệt thật (Chromium headless) cho movetrace-ui. Dùng: node run.js <url> <fixtures-dir>
// Paste/drop được mô phỏng bằng ClipboardEvent/DragEvent có DataTransfer (không đụng clipboard hệ điều hành).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [url, dir] = process.argv.slice(2);
const results = [];
const check = (name, cond, extra) => results.push({ name, ok: !!cond, extra: cond ? '' : String(extra) });

async function mkTransfer(page, files) { // files: [{name,type,path}]
  const arr = files.map((f) => ({ name: f.name, type: f.type, b64: fs.readFileSync(path.join(dir, f.path)).toString('base64') }));
  return page.evaluateHandle((arr) => {
    const dt = new DataTransfer();
    for (const f of arr) {
      const bin = Uint8Array.from(atob(f.b64), (c) => c.charCodeAt(0));
      dt.items.add(new File([bin], f.name, { type: f.type }));
    }
    return dt;
  }, arr);
}
const F = (name, type, p) => ({ name, type, path: p || name });
async function paste(page, files, text) {
  const dt = await mkTransfer(page, files);
  if (text) await dt.evaluate((d, t) => d.setData('text/plain', t), text);
  await page.evaluate((dt) => document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })), dt);
}
async function drop(page, files, sel = '#dropzone') {
  const dt = await mkTransfer(page, files);
  return page.evaluate(([sel, dt]) => {
    const el = document.querySelector(sel);
    const mk = (t) => new DragEvent(t, { dataTransfer: dt, bubbles: true, cancelable: true });
    el.dispatchEvent(mk('dragenter')); el.dispatchEvent(mk('dragover'));
    const ev = mk('drop'); el.dispatchEvent(ev);
    return ev.defaultPrevented;
  }, [sel, dt]);
}
const msg = (page) => page.textContent('#msg');
const previewVisible = (page) => page.isVisible('#preview');
const meta = (page) => page.textContent('#meta');

(async () => {
  const browser = await chromium.launch();
  const page = await (await browser.newContext()).newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('#dropzone');
  check('first screen has title, drop hint, no preview', (await page.textContent('h1')) === 'MoveTrace'
    && (await page.textContent('#empty')).includes('Paste screenshot (Ctrl+V) hoặc kéo thả ảnh vào đây') && !(await previewVisible(page)));
  check('experimental/unverified-on-real-images notice visible', (await page.textContent('#note')).includes('experimental') && (await page.textContent('#note')).includes('chưa xác nhận trên ảnh chess.com thật'));

  // --- Clipboard ---
  await paste(page, [F('image.png', 'image/png', 'a.png')]);
  await page.waitForSelector('#preview:not([hidden])');
  check('paste PNG shows preview + Clipboard source', (await meta(page)).startsWith('Clipboard · 400×100 · PNG'), await meta(page));
  await paste(page, [F('image.jpg', 'image/jpeg', 'b.jpg')]);
  await page.waitForFunction(() => document.getElementById('meta').textContent.includes('JPEG'));
  check('paste JPEG replaces previous image', (await meta(page)).startsWith('Clipboard · 100×400 · JPEG'), await meta(page));
  const before = await meta(page);
  await paste(page, [], 'chỉ có chữ');
  check('paste with no image -> clear error, old image kept', (await msg(page)).includes('Clipboard không chứa ảnh') && (await meta(page)) === before, await msg(page));
  await paste(page, [F('x.txt', 'text/plain', 'notimage.txt')]);
  check('paste non-image file -> error', (await msg(page)).includes('không phải ảnh'), await msg(page));
  for (let i = 0; i < 3; i++) { await paste(page, [F('image.png', 'image/png', 'a.png')]); await page.waitForFunction(() => document.getElementById('meta').textContent.includes('PNG')); }
  check('paste several times ok', (await meta(page)).includes('400×100'), await meta(page));

  // --- Preview ratio ---
  const dims = await page.evaluate(() => { const i = document.getElementById('img'); const r = i.getBoundingClientRect(); return [r.width, r.height, i.naturalWidth, i.naturalHeight]; });
  check('preview keeps aspect ratio', Math.abs(dims[0] / dims[1] - dims[2] / dims[3]) < 0.02 && dims[2] === 400, dims);
  await drop(page, [F('tall.png', 'image/png', 'tall.png')]);
  await page.waitForFunction(() => document.getElementById('meta').textContent.includes('tall.png'));
  const d2 = await page.evaluate(() => { const i = document.getElementById('img'); const r = i.getBoundingClientRect(); return [r.width, r.height, i.naturalWidth, i.naturalHeight]; });
  check('tall image ratio kept & fits viewport', Math.abs(d2[0] / d2[1] - d2[2] / d2[3]) < 0.02 && d2[1] <= 600, d2);

  // --- Drag & drop ---
  const prevented = await drop(page, [F('a.png', 'image/png')]);
  await page.waitForFunction(() => document.getElementById('meta').textContent.startsWith('a.png'));
  check('drop PNG replaces earlier image, shows file name', (await meta(page)).startsWith('a.png · 400×100 · PNG'), await meta(page));
  check('drop is defaultPrevented (no navigation)', prevented === true);
  await drop(page, [F('b.jpg', 'image/jpeg')]);
  await page.waitForFunction(() => document.getElementById('meta').textContent.startsWith('b.jpg'));
  check('drop JPEG ok', (await meta(page)).includes('JPEG'));
  const m1 = await meta(page);
  await drop(page, [F('a.png', 'image/png'), F('b.jpg', 'image/jpeg')]);
  check('drop multiple files rejected, old kept', (await msg(page)).includes('Chỉ nhập một ảnh') && (await meta(page)) === m1, await msg(page));
  await drop(page, [F('notimage.txt', 'text/plain')]);
  check('drop non-image rejected', (await msg(page)).includes('không phải ảnh'), await msg(page));
  await drop(page, [F('fake.png', 'image/png', 'notimage.txt')]);
  await page.waitForFunction(() => document.getElementById('msg').className === 'error' && !document.getElementById('msg').textContent.includes('không phải ảnh (text'));
  check('drop fake .png (text content) rejected by server', (await msg(page)).includes('không phải ảnh hợp lệ'), await msg(page));
  await drop(page, [F('corrupt.png', 'image/png')]);
  await page.waitForFunction(() => document.getElementById('msg').textContent.includes('giải mã'));
  check('drop corrupt image -> decode error, UI still usable', (await meta(page)) === m1, await meta(page));
  await drop(page, [F('huge.png', 'image/png')]);
  check('drop oversize file rejected', (await msg(page)).includes('quá lớn'), await msg(page));
  check('UI responsive after errors', (await meta(page)) === m1);

  // --- Drop ngoài vùng: không điều hướng ---
  const startUrl = page.url();
  const prevBody = await drop(page, [F('a.png', 'image/png')], 'body');
  check('drop outside zone prevented, URL unchanged', prevBody === true && page.url() === startUrl);

  // --- Xóa & nhập lại ---
  await page.click('#clear');
  check('clear returns to empty state', !(await previewVisible(page)) && (await page.isVisible('#empty')) && (await page.getAttribute('#img', 'src')) === null);
  check('clear message', (await msg(page)).includes('Đã xóa ảnh'));
  await paste(page, [F('image.png', 'image/png', 'a.png')]);
  await page.waitForSelector('#preview:not([hidden])');
  check('re-import after clear works', (await meta(page)).includes('400×100'));
  // file picker
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#replace')]);
  await chooser.setFiles(path.join(dir, 'b.jpg'));
  await page.waitForFunction(() => document.getElementById('meta').textContent.startsWith('b.jpg'));
  check('replace via file picker', (await meta(page)).includes('JPEG'));
  // lỗi ảnh đầu tiên: không hiện preview
  await page.click('#clear');
  await drop(page, [F('corrupt.png', 'image/png')]);
  await page.waitForFunction(() => document.getElementById('msg').className === 'error');
  check('error on first image: no preview shown', !(await previewVisible(page)));

  // --- Không có chữ tuyên bố đã nhận diện / FEN ---
  const body = await page.innerText('body');   // chỉ phần đang hiển thị
  check('no recognition/FEN claims before recognition runs', !/đã nhận diện|FEN hợp lệ/i.test(body) && !(await page.isVisible('#editor')) && !(await page.isVisible('#result')) && !(await page.isVisible('#rec-status')));
  check('no page errors', errors.length === 0, errors);

  await browser.close();
  for (const r of results) console.log((r.ok ? 'ok   ' : 'FAIL ') + r.name + (r.ok ? '' : ' :: ' + r.extra));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})().catch((e) => { console.error('CRASH', e); process.exit(2); });
