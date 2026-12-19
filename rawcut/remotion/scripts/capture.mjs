// Records a web page frame by frame with the headless Chrome that ships with the Remotion setup.
// stdin: {chrome, url, width, height, scale, fps, steps, profile}. stdout: JPEG frames. stderr: one JSON report line.
// Scrolling, cursor, typing and zoom are stepped per frame. A screenshot takes longer than a frame lasts, so the
// page's own CSS animations are slowed by the same factor. Script-driven animation and video can look faster.
import {spawn} from 'node:child_process';

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const spec = JSON.parse(Buffer.concat(chunks).toString('utf8'));
const {width: W, height: H, scale, fps} = spec;

// Commands travel over private pipes. No debugging port is opened.
const chrome = spawn(spec.chrome, ['--remote-debugging-pipe', `--user-data-dir=${spec.profile}`, '--no-first-run',
  '--disable-extensions', '--disable-background-networking', '--disable-sync', '--mute-audio', '--hide-scrollbars',
  '--force-color-profile=srgb', `--window-size=${W},${H}`, 'about:blank'], {stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe']});
const waiting = new Map();
const listeners = new Set();
let seq = 0, tail = Buffer.alloc(0), session;
chrome.stdio[4].on('data', (d) => {
  tail = Buffer.concat([tail, d]);
  for (let i; (i = tail.indexOf(0)) >= 0; tail = tail.subarray(i + 1)) {
    const m = JSON.parse(tail.subarray(0, i).toString('utf8'));
    if (m.id) {
      const w = waiting.get(m.id);
      waiting.delete(m.id);
      m.error ? w.reject(new Error(m.error.message)) : w.resolve(m.result);
    } else for (const f of listeners) f(m);
  }
});
chrome.on('exit', () => waiting.forEach((w) => w.reject(new Error('Chrome stopped'))));
const send = (method, params = {}, own = true) => new Promise((resolve, reject) => {
  const id = ++seq;
  const timer = setTimeout(() => {      // never hang: a silent browser becomes a readable error
    waiting.delete(id);
    reject(new Error(`the browser did not answer ${method} in 20 seconds`));
  }, 20000);
  const settle = (f) => (v) => { clearTimeout(timer); f(v); };
  waiting.set(id, {resolve: settle(resolve), reject: settle(reject)});
  chrome.stdio[3].write(JSON.stringify({id, method, params, ...(own && session ? {sessionId: session} : {})}) + '\0');
});
const event = (name, ms) => new Promise((resolve) => {
  const done = (v) => { clearTimeout(timer); listeners.delete(on); resolve(v); };
  const on = (m) => m.method === name && m.sessionId === session && done(true);
  const timer = setTimeout(() => done(false), ms);
  listeners.add(on);
});
const run = async (fn, ...args) => {
  const r = await send('Runtime.evaluate', {expression: `(${fn})(...${JSON.stringify(args)})`, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? 'page script failed');
  return r.result.value;
};

const find = (sel) => {
  let el = null;
  try { el = document.querySelector(sel); } catch { /* not a selector: treated as visible text below */ }
  if (!el) {
    const want = sel.trim().toLowerCase();
    el = [...document.querySelectorAll('a,button,[role=button],input,label,summary,h1,h2,h3,h4,p,li,span')]
      .filter((e) => e.getClientRects().length).find((e) => (e.innerText || e.value || '').trim().toLowerCase() === want);
  }
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height, sy: scrollY, max: document.documentElement.scrollHeight - innerHeight};
};
const paint = (x, y, press, show) => {
  let host = document.getElementById('__rawcut_cursor');
  if (!host) {
    host = document.createElement('div');
    host.id = '__rawcut_cursor';
    host.style.cssText = 'position:fixed;left:0;top:0;width:0;height:0;z-index:2147483647;pointer-events:none';
    host.attachShadow({mode: 'open'}).innerHTML =
      '<div id="r" style="position:absolute;width:44px;height:44px;margin:-22px;border-radius:50%;background:#3b82f666;border:2px solid #3b82f6"></div>' +
      '<svg id="c" width="28" height="28" viewBox="0 0 24 24" style="position:absolute;filter:drop-shadow(0 2px 3px #0006)"><path d="M4 2l15 11.5-6.6.9L9 21z" fill="#111" stroke="#fff" stroke-width="1.6"/></svg>';
    document.documentElement.appendChild(host);
  }
  host.style.display = show ? '' : 'none';
  const ring = host.shadowRoot.getElementById('r'), c = host.shadowRoot.getElementById('c');
  c.style.left = x - 4 + 'px';
  c.style.top = y - 2 + 'px';
  ring.style.left = x + 'px';
  ring.style.top = y + 'px';
  ring.style.opacity = press > 0 ? 1 - press : 0;
  ring.style.transform = `scale(${0.4 + press})`;
};

const ease = (u) => (u < 0.5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2);
const state = {x: W * 0.5, y: H * 0.62, press: 0, show: false, zoom: {x: 0, y: 0, k: 1}};
let frames = 0;

const FRAME = 1000 / fps;
let pace = FRAME, rate = 1, last = 0;
const tick = async () => {
  const now = performance.now();
  if (last) pace += (Math.min(now - last, 10 * FRAME) - pace) * 0.2;
  if (now - last < FRAME) await new Promise((r) => setTimeout(r, FRAME - (now - last)));
  last = performance.now();
  const want = Math.min(1, FRAME / Math.max(pace, FRAME));
  if (Math.abs(want - rate) > 0.05 * rate || frames % 30 === 0) {       // repeated: a new page starts at full speed
    rate = want;
    await send('Animation.setPlaybackRate', {playbackRate: rate});
  }
};
const shoot = async () => {
  await run(paint, state.x, state.y, state.press, state.show);
  const {x, y, k} = state.zoom;
  const top = await run(() => scrollY);
  const left = await run(() => scrollX);
  const shot = await send('Page.captureScreenshot', {format: 'jpeg', quality: 95, captureBeyondViewport: false,
    ...(k > 1.001 ? {clip: {x: left + x, y: top + y, width: W / k, height: H / k, scale: k}} : {})});
  if (!process.stdout.write(Buffer.from(shot.data, 'base64'))) await new Promise((r) => process.stdout.once('drain', r));
  frames++;
  await tick();
};
const over = async (seconds, fn) => {
  const n = Math.max(1, Math.round(seconds * fps));
  for (let i = 1; i <= n; i++) {
    if (fn) await fn(i / n);
    await shoot();
  }
};
const locate = async (sel) => {
  const r = await run(find, sel);
  if (!r || !r.w || !r.h) throw new Error(`nothing visible on the page matches ${JSON.stringify(sel)}`);
  return r;
};
const scrollTo = async (to, seconds) => {
  const from = await run(() => scrollY);
  await over(seconds, (u) => run((y) => window.scrollTo({top: y, behavior: 'instant'}), from + (to - from) * ease(u)));
};
const reveal = async (sel) => {
  let r = await locate(sel);
  if (r.y < H * 0.08 || r.y + r.h > H * 0.92) {
    await scrollTo(Math.max(0, Math.min(r.max, r.sy + r.y + r.h / 2 - H / 2)), 0.9);
    r = await locate(sel);
  }
  return r;
};
const press = async (sel) => {
  const r = await reveal(sel);
  const [x0, y0, x1, y1] = [state.x, state.y, r.x + r.w / 2, r.y + r.h / 2];
  state.show = true;
  await over(0.7, async (u) => {
    state.x = x0 + (x1 - x0) * ease(u);
    state.y = y0 + (y1 - y0) * ease(u);
    await send('Input.dispatchMouseEvent', {type: 'mouseMoved', x: state.x, y: state.y});
  });
  const at = {x: x1, y: y1, button: 'left', clickCount: 1};
  await send('Input.dispatchMouseEvent', {type: 'mousePressed', ...at});
  await send('Input.dispatchMouseEvent', {type: 'mouseReleased', ...at});
  await over(0.35, (u) => { state.press = u; });
  state.press = 0;
};

const STEPS = {
  wait: (s) => over(s),
  scroll: async (s) => {
    const r = typeof s.to === 'number' ? null : await locate(s.to);
    const max = await run(() => document.documentElement.scrollHeight - innerHeight);
    await scrollTo(Math.max(0, Math.min(max, r ? r.sy + r.y - H * 0.15 : s.to)), s.duration ?? 1.5);
  },
  click: press,
  type: async (s) => {
    await press(s.into);
    for (const ch of s.text) {
      await send('Input.insertText', {text: ch});
      await over(1 / (s.cps ?? 12));
    }
  },
  zoom: async (s) => {
    const from = {...state.zoom};
    let to = {x: 0, y: 0, k: 1};
    if (s.to) {
      const r = await reveal(s.to);
      const k = Math.max(1, Math.min(s.scale ?? 1.8, (0.94 * W) / r.w, (0.94 * H) / r.h));   // never crop the target
      const clamp = (v, hi) => Math.max(0, Math.min(hi, v));
      to = {k, x: clamp(r.x + r.w / 2 - W / k / 2, W - W / k), y: clamp(r.y + r.h / 2 - H / k / 2, H - H / k)};
    }
    await over(s.duration ?? 0.8, (u) => {
      for (const key of ['x', 'y', 'k']) state.zoom[key] = from[key] + (to[key] - from[key]) * ease(u);
    });
  },
};

let failure = null;
try {
  const {targetId} = await send('Target.createTarget', {url: 'about:blank'}, false);
  ({sessionId: session} = await send('Target.attachToTarget', {targetId, flatten: true}, false));
  await send('Browser.setDownloadBehavior', {behavior: 'deny'}, false);
  await send('Page.enable');
  await send('Animation.enable');
  await send('Emulation.setDeviceMetricsOverride', {width: W, height: H, deviceScaleFactor: scale, mobile: spec.mobile});
  listeners.add((m) => m.method === 'Page.javascriptDialogOpening' && send('Page.handleJavaScriptDialog', {accept: false}).catch(() => {}));
  const loaded = event('Page.loadEventFired', 30000);
  const nav = await send('Page.navigate', {url: spec.url});
  if (nav.errorText) throw new Error(`page did not open: ${nav.errorText}`);
  if (!(await loaded)) throw new Error('page did not finish loading in 30 seconds');
  await new Promise((r) => setTimeout(r, 800));          // late fonts and images
  for (const [i, step] of spec.steps.entries()) {
    const [name, value] = Object.entries(step)[0];
    try {
      await STEPS[name](value);
    } catch (e) {
      throw new Error(`step ${i + 1} (${name}): ${e.message}`);
    }
  }
} catch (e) {
  failure = e.message;
}
chrome.kill();
process.stderr.write(JSON.stringify({frames, pace_ms: Math.round(pace), error: failure}) + '\n');
process.stdout.end(() => process.exit(failure ? 1 : 0));
