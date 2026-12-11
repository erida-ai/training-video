// Slides → video, synchronised by the length of every narration line.
//
//   node render.cjs <video dir> silence            placeholder silence for lines without a wav (drafts only)
//   node render.cjs <video dir> timeline           timeline.json + audio/full.wav from audio/<id>.wav
//   node render.cjs <video dir> stills [ids] [--beats]   build/stills/<slide>.jpg (end of each slide, or after each line)
//   node render.cjs <video dir> render [--chapters s01,s02]   final/<name>.mp4 (frame by frame, loudness -16 LUFS);
//                                                  with --chapters only those chapters' segments, no final video
//   node render.cjs <video dir> all                timeline + render
//
// The video is rendered chapter by chapter into build/seg/<id>-<key>.mp4; the key is a hash of everything the
// chapter's frames depend on, so a stopped render goes on from the last finished chapter and a changed chapter is
// the only one made again. Then the segments are joined (concat, no re-encoding) and the sound is added. Every
// output is written as *.partial.mp4 and renamed when ffmpeg succeeded. build/.render.lock keeps a second render
// of the same folder from writing over the first.
//   node render.cjs --catalog <theme>              every component in that theme → stills, for approving a theme
//
// The video folder: video.json {name, lang, theme}, script.json {chapters: [{id, title, part, layout, header, beats}]},
// slides/<chapter id>.html (the body of each slide; data-b etc. — see deck.js), optional custom.css / custom.js,
// any images next to them (paths relative to the video folder). Theme: <video>/theme/ if present, else
// <plugin>/themes/<theme>/. In slide HTML, {{logo_on_dark}}, {{logo_on_light}}, {{title_image}} become theme files (hidden when the theme has none).
const fs = require('fs'); const path = require('path'); const os = require('os');
const { spawn, spawnSync } = require('child_process');
const crypto = require('crypto');
const { pathToFileURL } = require('url');

const DECK = __dirname;
const SKILL = path.resolve(DECK, '..');
const PLUGIN = path.resolve(SKILL, '../..');
const TV_HOME = process.env.TV_HOME || path.join(os.homedir(), '.training-video');
const W = 1920, H = 1080, FPS = 25, RATE = 24000;
const LEAD0 = 1.2, LEAD = 0.75, GAP = 0.5, TAIL = 1.1, FADE = 0.5;

function playwright() {
  for (const dir of [PLUGIN, TV_HOME]) {
    try { return require(require.resolve('playwright', { paths: [dir] })); } catch (e) { /* next */ }
  }
  throw new Error('Playwright is missing: run `npm ci` in the plugin folder (or npm i playwright@1.63.0 in ' + TV_HOME +
    '), then `npx playwright install chromium`');
}

const readJson = f => JSON.parse(fs.readFileSync(f, 'utf8'));
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');

// ffmpeg with stderr kept to its last lines: a damaged input makes it print thousands of lines, which overflowed
// execFileSync's buffer (ENOBUFS) and hid the real error.
function ffmpeg(args, what, part) {
  const r = spawnSync('ffmpeg', ['-v', 'error', '-y', ...args], { stdio: ['ignore', 'ignore', 'pipe'], maxBuffer: 64 * 1024 * 1024 });
  if (r.error && r.error.code !== 'ENOBUFS') throw new Error(`ffmpeg не тръгна: ${r.error.message}`);
  if (r.status !== 0 || r.error) {
    if (part) fs.rmSync(part, { force: true });
    const tail = String(r.stderr || '').trim().split('\n').slice(-20).join('\n');
    throw new Error(`${what}${tail ? '\n--- последните редове на ffmpeg ---\n' + tail : ''}`);
  }
}

// One render per video folder: a second one (an agent that started it again while the first still runs) would write
// over the same files. A lock whose process is gone is stale: said in one line and taken over.
function alive(pid) {
  try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; }
}
function lock(file) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  for (let i = 0; i < 2; i++) {
    try {
      fs.writeFileSync(file, JSON.stringify({ pid: process.pid, started: new Date().toISOString() }), { flag: 'wx' });
      const release = () => { try { if (readJson(file).pid === process.pid) fs.unlinkSync(file); } catch (e) { /* gone */ } };
      process.on('exit', release);
      for (const sig of ['SIGINT', 'SIGTERM']) process.once(sig, () => { release(); process.exit(130); });
      return release;
    } catch (e) {
      if (e.code !== 'EEXIST') throw e;
      let held = {}; try { held = readJson(file); } catch (e2) { /* half written: stale */ }
      if (held.pid && held.pid !== process.pid && alive(held.pid))
        throw new Error(`друг рендер вече върви в тази папка (PID ${held.pid}, от ${held.started}) — изчакайте го да свърши; не пускайте втори`);
      console.log(`остаряло заключване (PID ${held.pid || '?'} вече не работи) — продължавам`);
      fs.rmSync(file, { force: true });
    }
  }
  throw new Error('не можах да заключа ' + file);
}

function load(dir) {
  const cfg = { lang: 'bg', theme: 'neutral', ...readJson(path.join(dir, 'video.json')) };
  if (!cfg.name) throw new Error('video.json: set "name" (the file name of the output)');
  const script = readJson(path.join(dir, 'script.json'));
  const lang = readJson(path.join(SKILL, 'languages', cfg.lang + '.json'));
  const own = path.join(dir, 'theme');
  const themeDir = fs.existsSync(path.join(own, 'theme.json')) ? own : path.join(fs.existsSync(path.join(SKILL, 'themes')) ? SKILL : PLUGIN, 'themes', cfg.theme);
  if (!fs.existsSync(path.join(themeDir, 'theme.json'))) throw new Error(`no theme "${cfg.theme}" (${themeDir})`);
  return { dir, cfg, lang, chapters: script.chapters, theme: readJson(path.join(themeDir, 'theme.json')), themeDir };
}

// theme.json → build/theme/ (theme.css + the files it names)
function buildTheme(v) {
  const out = path.join(v.dir, 'build', 'theme'); fs.mkdirSync(out, { recursive: true });
  const t = v.theme, copy = rel => {
    if (!rel) return null;
    const src = path.join(v.themeDir, rel);
    if (!fs.existsSync(src)) throw new Error(`theme "${t.name}": missing ${rel}`);
    fs.mkdirSync(path.dirname(path.join(out, rel)), { recursive: true }); fs.copyFileSync(src, path.join(out, rel));
    return 'build/theme/' + rel;
  };
  const faces = [], fam = {};
  for (const [role, f] of Object.entries(t.fonts || {})) {
    fam[role] = `'${f.family}'`;
    const rel = copy(f.file);
    faces.push(`@font-face { font-family: '${f.family}'; src: url('${rel.replace('build/theme/', '')}'); font-weight: ${f.range || '100 900'}; }`);
  }
  const c = t.colors;
  const vars = ['dark', 'primary', 'accent', 'background', 'surface', 'ink', 'muted'].map(k => {
    if (!c[k]) throw new Error(`theme "${t.name}": colors.${k} is missing`); return `--tv-${k}: ${c[k]};`; });
  const css = [...new Set(faces)].join('\n') + `\n:root { ${vars.join(' ')}\n  --tv-font-heading: ${fam.heading || 'system-ui'}, system-ui, sans-serif;` +
    ` --tv-font-body: ${fam.body || 'system-ui'}, system-ui, sans-serif; --tv-heading-weight: ${(t.fonts?.heading?.weight) || 700}; }\n`;
  fs.writeFileSync(path.join(out, 'theme.css'), css);
  return { logo_on_light: copy(t.logo?.on_light), logo_on_dark: copy(t.logo?.on_dark), title_image: copy(t.title_image) };
}

function slideHtml(v, files) {
  let part = 0;
  return v.chapters.map((ch, i) => {
    const layout = ch.layout || 'content';
    const src = path.join(v.dir, ch.slide || `slides/${ch.id}.html`);
    if (!fs.existsSync(src)) throw new Error(`no slide for chapter ${ch.id}: ${path.relative(v.dir, src)}`);
    let body = fs.readFileSync(src, 'utf8').replace(/\{\{(logo_on_dark|logo_on_light|title_image)\}\}/g, (m, k) => {
      // a theme without that file: an empty image, hidden by base.css (with its frame)
      return files[k] || (k === 'logo_on_dark' && files.logo_on_light) || 'data:,'; });
    let head = '';
    if (layout === 'content' && ch.header !== false) {
      const n = ch.part === false ? null : (ch.part ?? ++part);
      if (typeof ch.part === 'number') part = ch.part;
      const label = (v.theme.part_label || {})[v.cfg.lang] ?? '';
      head = `<div class="hd" data-b="0" data-fx="left">${n != null && label ? `<div class="kick">${esc(label)} ${n}</div>` : ''}<h1>${esc(ch.title || '')}</h1></div>`;
      if (files.logo_on_light) head += `<div class="logo"><img src="${files.logo_on_light}"></div>`;
      if (v.theme.footer) body += `<div class="footer">${esc(v.theme.footer)}</div>`;
    }
    return `<section class="slide ${layout} ${ch.cls || ''}" id="${ch.id}" data-i="${i}">${head}${body}</section>`;
  }).join('\n');
}

function deck(v) {
  const build = path.join(v.dir, 'build'); fs.mkdirSync(build, { recursive: true });
  const files = buildTheme(v);
  fs.copyFileSync(path.join(DECK, 'base.css'), path.join(build, 'base.css'));
  fs.copyFileSync(path.join(DECK, 'deck.js'), path.join(build, 'deck.js'));
  const has = f => fs.existsSync(path.join(v.dir, f));
  const html = `<!doctype html><html lang="${v.cfg.lang}"><head><meta charset="utf-8"><base href="${pathToFileURL(v.dir).href}/">
<link rel="stylesheet" href="build/theme/theme.css"><link rel="stylesheet" href="build/base.css">${has('custom.css') ? '<link rel="stylesheet" href="custom.css">' : ''}
</head><body>
${slideHtml(v, files)}
<script src="build/deck.js"></script>${has('custom.js') ? '<script src="custom.js"></script>' : ''}</body></html>`;
  const out = path.join(build, 'deck.html'); fs.writeFileSync(out, html); return out;
}

function wavPcm(f) {
  const buf = fs.readFileSync(f); let o = 12;
  while (o < buf.length) { const id = buf.toString('ascii', o, o + 4), n = buf.readUInt32LE(o + 4); if (id === 'data') return buf.subarray(o + 8, o + 8 + n); o += 8 + n + (n % 2); }
  throw new Error('no data chunk: ' + f);
}
const wav = (v, id) => path.join(v.dir, 'audio', id + '.wav');

function timeline(v) {
  let t = 0; const out = [];
  v.chapters.forEach((ch, ci) => {
    const start = t; t += ci === 0 ? LEAD0 : LEAD; const beats = [];
    for (const b of ch.beats) {
      if (!fs.existsSync(wav(v, b.id))) throw new Error(`no audio for ${b.id} — narrate.py first (or "silence" for a draft)`);
      const dur = wavPcm(wav(v, b.id)).length / 2 / RATE; beats.push({ id: b.id, start: +t.toFixed(3), dur: +dur.toFixed(3) }); t += dur + GAP;
    }
    t += TAIL - GAP; out.push({ id: ch.id, start: +start.toFixed(3), end: +t.toFixed(3), beats });
  });
  fs.writeFileSync(path.join(v.dir, 'timeline.json'), JSON.stringify(out, null, 1));
  return out;
}

function fullAudio(v, tl) {
  const total = Math.ceil(tl.at(-1).end * RATE) * 2; const pcm = Buffer.alloc(total);
  for (const s of tl) for (const b of s.beats) wavPcm(wav(v, b.id)).copy(pcm, Math.round(b.start * RATE) * 2);
  const h = Buffer.alloc(44); h.write('RIFF', 0); h.writeUInt32LE(36 + total, 4); h.write('WAVEfmt ', 8); h.writeUInt32LE(16, 16);
  h.writeUInt16LE(1, 20); h.writeUInt16LE(1, 22); h.writeUInt32LE(RATE, 24); h.writeUInt32LE(RATE * 2, 28); h.writeUInt16LE(2, 32);
  h.writeUInt16LE(16, 34); h.write('data', 36); h.writeUInt32LE(total, 40);
  const out = path.join(v.dir, 'audio', 'full.wav');
  fs.writeFileSync(out + '.partial', Buffer.concat([h, pcm])); fs.renameSync(out + '.partial', out);
}

async function open(v, tl) {
  const { chromium } = playwright();
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H } });
  const errors = [];
  page.on('console', m => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', e => errors.push(String(e)));
  page.on('requestfailed', r => errors.push('missing file: ' + r.url()));
  await page.goto(pathToFileURL(deck(v)).href);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(([tl, f]) => window.setup(tl, f), [tl, FADE]);
  await page.waitForTimeout(300);
  if (errors.length) { await browser.close(); throw new Error('slide errors:\n' + errors.join('\n')); }
  return { browser, page };
}

async function stills(v, tl, only, perBeat) {
  const { browser, page } = await open(v, tl); const out = path.join(v.dir, 'build', 'stills');
  fs.mkdirSync(out, { recursive: true }); const made = [];
  const overflow = [];
  for (const s of tl) {
    if (only.length && !only.includes(s.id)) continue;
    const pts = perBeat ? s.beats.map(b => b.start + Math.min(b.dur, 3) + 0.6) : [s.end - 0.05];
    for (const [k, t] of pts.entries()) {
      await page.evaluate(t => window.T(t), t);
      const f = path.join(out, `${s.id}${pts.length > 1 ? '_' + k : ''}.jpg`);
      await page.screenshot({ path: f, type: 'jpeg', quality: 85 }); made.push(f);
    }
    // the most common layout fault: an element that ends outside the visible slide (checked with everything shown)
    await page.evaluate(t => window.T(t), s.end - 0.05);
    const o = await page.evaluate(id => {
      const sl = document.getElementById(id), r = sl.getBoundingClientRect();
      const name = e => e.tagName.toLowerCase() + (e.classList.length ? '.' + [...e.classList].join('.') : '');
      const els = [...sl.querySelectorAll('*')].filter(e => !e.closest('.bg, .kb, .bob') && e.getClientRects().length);
      const over = [];
      let bottom = r.top;
      for (const e of els) {
        const q = e.getBoundingClientRect(); bottom = Math.max(bottom, q.bottom);
        const by = [['отдолу', q.bottom - r.bottom], ['отдясно', q.right - r.right], ['отляво', r.left - q.left]].filter(x => x[1] > 2);
        if (!by.length) continue;
        const [side, px] = by.sort((x, y) => y[1] - x[1])[0];
        const b = e.closest('[data-b]');
        over.push({ e, side, px, b: b && sl.contains(b) ? +b.dataset.b : null });
      }
      const out = [];
      for (const o of over) {
        // the outermost element that sticks out says it best: skip one inside another that sticks out as far
        if (over.some(x => x !== o && x.e.contains(o.e) && x.side === o.side && x.px >= o.px - 1)) continue;
        // the line it shows up on: the earliest data-b among what sticks out inside it (or on it, or above it)
        const bs = over.filter(x => o.e.contains(x.e) && x.b != null).map(x => x.b);
        out.push({ el: name(o.e), side: o.side, px: Math.round(o.px), b: bs.length ? Math.min(...bs) : null });
      }
      return { items: out.sort((x, y) => y.px - x.px).slice(0, 3), fill: (bottom - r.top) / r.height };
    }, s.id);
    for (const it of o.items) {
      const beat = it.b != null && s.beats[it.b] ? `появява се на реплика ${s.beats[it.b].id}, data-b="${it.b}"` : 'видимо от началото';
      overflow.push(`OVERFLOW ${s.id}: ${it.el} +${it.px}px ${it.side} (${beat})`);
    }
    if (o.items.length && o.fill > 1.2)
      overflow.push(`OVERFLOW ${s.id}: съдържанието е ${Math.round(o.fill * 100)}% от височината — твърде много за един слайд; разделете главата (reference/slides.md)`);
  }
  await browser.close();
  console.log(made.join('\n'));
  if (overflow.length) console.log(overflow.join('\n'));
}

// Frames [from, to) of chapter i: the chapter boundaries rounded to frames, so the segments add up to the whole.
function frames(tl, i) {
  const at = k => k === 0 ? 0 : k === tl.length ? Math.ceil(tl.at(-1).end * FPS) : Math.round(tl[k].start * FPS);
  return [at(i), at(i + 1)];
}

// What the frames of chapter i depend on: its slide, the slide it fades in over, their timings relative to the
// chapter (an earlier chapter that got longer shifts it, but does not change it), the theme and the shared files.
function segKey(v, tl, i, shared) {
  const [from, to] = frames(tl, i);
  const rel = k => tl[k] && { start: +(tl[k].start - from / FPS).toFixed(3), end: +(tl[k].end - from / FPS).toFixed(3),
    beats: tl[k].beats.map(b => [+(b.start - from / FPS).toFixed(3), b.dur]) };
  const slide = k => { const ch = v.chapters[k]; if (!ch) return null;
    const src = path.join(v.dir, ch.slide || `slides/${ch.id}.html`);
    return [ch.id, ch.layout, ch.title, ch.part, ch.header, ch.cls, fs.existsSync(src) ? fs.readFileSync(src, 'utf8') : ''];
  };
  return crypto.createHash('sha1').update(JSON.stringify({ FPS, W, H, frames: to - from, i, cur: [slide(i), rel(i)],
    prev: i ? [slide(i - 1), rel(i - 1)] : null, shared })).digest('hex').slice(0, 12);
}

function sharedKey(v) {
  // every file a slide may use: the theme (copied to build/theme), base.css, deck.js, custom.*, images of the video
  const h = crypto.createHash('sha1');
  const add = f => { if (fs.existsSync(f) && fs.statSync(f).isFile()) h.update(f + '\0').update(fs.readFileSync(f)); };
  const walk = d => { if (!fs.existsSync(d)) return;
    for (const e of fs.readdirSync(d, { withFileTypes: true }).sort((a, b) => a.name < b.name ? -1 : 1)) {
      const f = path.join(d, e.name);
      if (e.isDirectory()) { if (!['build', 'final', 'audio', 'raw', 'sources', 'subs', 'node_modules'].includes(e.name) || d !== v.dir) walk(f); }
      // slides/*.html are in each chapter's own key: one changed slide must not make every chapter again
      else if (!/\.(mp4|wav|log|txt|srt|json|md|pdf|docx?|pptx?|html)$/i.test(e.name) || e.name === 'theme.json') add(f);
    } };
  for (const f of ['base.css', 'deck.js']) add(path.join(DECK, f));
  walk(v.themeDir); walk(v.dir);
  h.update(JSON.stringify([v.cfg.lang, v.cfg.theme]));
  return h.digest('hex');
}

async function segment(page, tl, i, out) {
  const [from, to] = frames(tl, i); const part = out.replace(/\.mp4$/, '.partial.mp4');
  const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', String(FPS), part], { stdio: ['pipe', 'ignore', 'pipe'] });
  let err = ''; ff.stderr.on('data', d => { err = (err + d).slice(-4000); });
  const closed = new Promise(r => ff.on('close', r));
  let prevKey = null, prev = null, shots = 0;
  for (let f = from; f < to; f++) {
    const key = await page.evaluate(t => window.T(t), f / FPS);
    if (key === 'dyn' || key !== prevKey || !prev) { prev = await page.screenshot({ type: 'jpeg', quality: 93 }); shots++; }
    prevKey = key;
    if (!ff.stdin.write(prev)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end();
  const code = await closed;
  if (code) throw new Error(`ffmpeg не записа главата ${tl[i].id} (код ${code})\n${err.trim().split('\n').slice(-20).join('\n')}`);
  fs.renameSync(part, out);
  return { frames: to - from, shots };
}

function probe(f) {
  const r = spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f], { encoding: 'utf8' });
  return parseFloat(r.stdout) || 0;
}

// The whole video, or only some chapters (--chapters): each chapter into its own segment, skipped when it is there.
async function render(v, tl, only) {
  const build = path.join(v.dir, 'build'), segs = path.join(build, 'seg');
  fs.mkdirSync(segs, { recursive: true });
  for (const d of [build, segs, path.join(v.dir, 'final')])
    if (fs.existsSync(d)) for (const f of fs.readdirSync(d)) if (f.endsWith('.partial.mp4')) fs.rmSync(path.join(d, f));
  const ids = tl.map(s => s.id);
  if (only) { const bad = only.filter(x => !ids.includes(x)); if (bad.length) throw new Error(`няма глава ${bad.join(', ')} (има: ${ids.join(', ')})`); }
  const shared = sharedKey(v);
  const files = tl.map((s, i) => path.join(segs, `${s.id}-${segKey(v, tl, i, shared)}.mp4`));
  // a segment is done when it is there and as long as its frames: a damaged one (cut short, unreadable) is made again
  const whole = i => { if (!fs.existsSync(files[i])) return false;
    const [from, to] = frames(tl, i), d = probe(files[i]);
    if (Math.abs(d - (to - from) / FPS) <= 1.5 / FPS) return true;
    console.log(`глава ${tl[i].id}: сегментът е повреден (${d.toFixed(2)} s вместо ${((to - from) / FPS).toFixed(2)} s) — правя го наново`);
    fs.rmSync(files[i], { force: true }); return false; };
  const todo = tl.map((s, i) => i).filter(i => (!only || only.includes(tl[i].id)) && !whole(i));
  const reused = tl.filter((s, i) => (!only || only.includes(s.id)) && !todo.includes(i)).length;
  if (reused) console.log(`готови глави от преди: ${reused} (пропускам ги)`);
  if (todo.length) {
    const { browser, page } = await open(v, tl); const t0 = Date.now(); let n = 0, shots = 0;
    try {
      for (const i of todo) {
        for (const f of fs.readdirSync(segs)) if (f.startsWith(tl[i].id + '-') && f.endsWith('.mp4')) fs.rmSync(path.join(segs, f));
        const r = await segment(page, tl, i, files[i]); n += r.frames; shots += r.shots;
        console.log(`глава ${tl[i].id}: ${r.frames} кадъра (${((Date.now() - t0) / 1000).toFixed(0)}s)`);
      }
    } finally { await browser.close(); }
    console.log(`${todo.length} глави, ${n} кадъра, ${shots} снимки, ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  if (only) { console.log(`главите ${only.join(', ')} са готови; за видеото: render.cjs <папка> render`); return; }

  // join: the concat demuxer, no re-encoding — every segment has the same codec, size and frame rate
  const list = path.join(segs, 'list.txt');
  fs.writeFileSync(list, files.map(f => `file '${f.replace(/\\/g, '/').replace(/'/g, "'\\''")}'`).join('\n') + '\n');
  const silent = path.join(build, 'video-silent.mp4'), silentPart = path.join(build, 'video-silent.partial.mp4');
  ffmpeg(['-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', silentPart], 'ffmpeg не можа да слепи главите — пуснете "render.cjs <папка> all" отново', silentPart);
  fs.renameSync(silentPart, silent);
  const want = tl.at(-1).end, got = probe(silent);
  if (Math.abs(got - want) > 0.1 + 1 / FPS) throw new Error(`слепеното видео е ${got.toFixed(2)} s, а timeline.json казва ${want.toFixed(2)} s — пуснете "render.cjs <папка> all" отново (повредените глави се правят наново сами)`);
  mux(v, silent);
  const keep = new Set(files.map(f => path.basename(f)));   // segments of removed or changed chapters
  for (const f of fs.readdirSync(segs)) if (f.endsWith('.mp4') && !keep.has(f)) fs.rmSync(path.join(segs, f));
  console.log(`done: ${path.join(v.dir, 'final', v.cfg.name + '.mp4')} — ${(want / 60).toFixed(1)} min`);
}

// The silent video + audio/full.wav → final/<name>.mp4 (loudness -16 LUFS), written as .partial first.
function mux(v, silent) {
  fs.mkdirSync(path.join(v.dir, 'final'), { recursive: true });
  const out = path.join(v.dir, 'final', v.cfg.name + '.mp4'), part = out.replace(/\.mp4$/, '.partial.mp4');
  ffmpeg(['-i', silent, '-i', path.join(v.dir, 'audio', 'full.wav'), '-c:v', 'copy',
    '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', part],
    `ffmpeg не можа да сглоби видеото — вероятно ${path.relative(v.dir, silent)} е непълен; пуснете "render.cjs <папка> all" отново`, part);
  fs.renameSync(part, out);
  return out;
}

function silence(v) {
  fs.mkdirSync(path.join(v.dir, 'audio'), { recursive: true });
  for (const ch of v.chapters) for (const b of ch.beats) {
    if (fs.existsSync(wav(v, b.id))) continue;
    const secs = Math.max(1.5, (b.say || b.text).length * v.lang.pace).toFixed(2);
    ffmpeg(['-f', 'lavfi', '-i', `anullsrc=r=${RATE}:cl=mono`, '-t', secs, '-c:a', 'pcm_s16le', wav(v, b.id)], `ffmpeg не направи тишина за ${b.id}`);
  }
}

async function catalog(theme) {
  const dir = path.join(TV_HOME, 'catalog', theme);
  fs.rmSync(dir, { recursive: true, force: true });
  fs.cpSync(path.join(DECK, 'catalog'), dir, { recursive: true });
  const cfg = readJson(path.join(dir, 'video.json')); cfg.theme = theme;
  fs.writeFileSync(path.join(dir, 'video.json'), JSON.stringify(cfg, null, 1));
  const v = load(dir); silence(v); await stills(v, timeline(v), [], false);
}

module.exports = { playwright, load, buildTheme, timeline, readJson, esc, ffmpeg, lock, mux, TV_HOME, SKILL, PLUGIN };

if (require.main === module) (async () => {
  const [a, cmd, ...rest] = process.argv.slice(2);
  if (a === '--catalog') return catalog(cmd || 'neutral');
  if (!a || !cmd) { console.error(fs.readFileSync(__filename, 'utf8').split('\n').slice(0, 11).join('\n')); process.exit(2); }
  const v = load(path.resolve(a));
  if (cmd === 'silence') return silence(v);
  // before the timeline: a second render would write timeline.json and audio/full.wav under the first one
  if (cmd === 'render' || cmd === 'all') lock(path.join(v.dir, 'build', '.render.lock'));
  const tl = timeline(v);
  console.log(`timeline: ${tl.length} slides, ${(tl.at(-1).end / 60).toFixed(1)} min`);
  const ci = rest.indexOf('--chapters'), only = ci >= 0 ? (rest[ci + 1] || '').split(',').filter(Boolean) : null;
  if (ci >= 0 && !only.length) throw new Error('--chapters: дайте id на главите, напр. --chapters s01,s02a');
  if (cmd === 'timeline' || ((cmd === 'all' || cmd === 'render') && !only)) fullAudio(v, tl);
  if (cmd === 'stills') return stills(v, tl, rest.filter(x => !x.startsWith('--')), rest.includes('--beats'));
  if (cmd === 'render' || cmd === 'all') return render(v, tl, only);
})().catch(e => { console.error(e.message || e); process.exit(1); });
