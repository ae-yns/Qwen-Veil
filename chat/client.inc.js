/* Qwen Veil client integration:
   - Shared Brave Browser Permission, Auto-save & Strict Tools controls (Normal + Temporary Chat)
   - Embedded Native Temporary Chat (real Qwen Code Normal Chat UI + ACP engine in disposable volatile HOME) */
var localTemporaryClient;
const VEIL_TEMP_FRAME_PARAMS = (typeof location !== 'undefined') ? new URLSearchParams(location.search) : null;
const IS_VEIL_TEMP_FRAME = Boolean(VEIL_TEMP_FRAME_PARAMS && VEIL_TEMP_FRAME_PARAMS.get('veilTempFrame') === '1');
const VEIL_TEMP_PARENT_ORIGIN = (IS_VEIL_TEMP_FRAME && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(VEIL_TEMP_FRAME_PARAMS.get('parentOrigin') || ''))
 ? VEIL_TEMP_FRAME_PARAMS.get('parentOrigin')
 : '';

if (IS_VEIL_TEMP_FRAME && typeof document !== 'undefined' && !document.getElementById('veil-temp-frame-css')) {
 const st = document.createElement('style');
 st.id = 'veil-temp-frame-css';
 st.textContent = '[data-sidebar-shell]{display:none!important;width:0!important;min-width:0!important;flex:0 0 0!important}';
 (document.head || document.documentElement).appendChild(st);
}

var qwenBrowserPermState, qwenBrowserPermListeners, QWEN_BROWSER_PERM_OPTS;
function getQwenBrowserPermState() {
 return qwenBrowserPermState || (qwenBrowserPermState = { mode: 'off', active: false });
}
function getQwenBrowserPermListeners() {
 return qwenBrowserPermListeners || (qwenBrowserPermListeners = new Set());
}
function getQwenBrowserPermOpts() {
 return QWEN_BROWSER_PERM_OPTS || (QWEN_BROWSER_PERM_OPTS = [
  { id: 'off', label: 'Ask Approval (default)', desc: 'Ask before new sites, button clicks, POST forms, downloads, and screenshots' },
  { id: 'session', label: 'Full Permission (this session)', desc: 'Until Brave closes. Downloads use Brave Save As only.' },
  { id: 'downloads', label: 'Full Permission (ask only for downloads)', desc: 'Persistent. Approve each supported file, then choose Save As.', danger: true },
  { id: 'persistent', label: 'Full Permission (persistent)', desc: 'Persistent. Downloads use Brave Save As only.', danger: true },
 ]);
}
function notifyQwenBrowserPerm() {
 const snap = { ...getQwenBrowserPermState() };
 for (const fn of [...getQwenBrowserPermListeners()]) { try { fn(snap); } catch {} }
}
function formatBrowserPermShort(mode) {
 return mode === 'downloads' ? 'Brave: Ask to download' : mode === 'persistent' ? 'Brave: Full' : (mode === 'session' || mode === 'session-next') ? 'Brave: Full (Session)' : 'Brave: Ask';
}
if (!IS_VEIL_TEMP_FRAME && VEIL_BROWSER_ENABLED && typeof window !== 'undefined' && !window.__qBraveReview) {
 window.__qBraveReview = true;
 let current = '', panel, version = 0;
 async function send(body) {
  const c = localTemporaryClient;
  if (!c) throw Error();
  const r = await c._fetch(c.baseUrl + '/local-temporary-chat', {
   method: 'POST', headers: c.headers({ 'Content-Type': 'application/json', 'X-Temporary-Chat': '1' }),
   cache: 'no-store', redirect: 'error', body: JSON.stringify({ braveReview: body }),
  });
  if (!r.ok) throw Error();
  return r.json();
 }
 function show(x) {
  if ((x?.id || '') === current) return;
  panel?.remove(); current = x?.id || '';
  if (!x) return;
  const box = panel = document.createElement('section');
  box.setAttribute('role', 'region'); box.setAttribute('aria-label', 'Brave permission');
  box.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);bottom:24px;z-index:2147483647;width:min(560px,calc(100vw - 32px));max-height:70vh;overflow:auto;box-sizing:border-box;border:1px solid var(--border,#2f313a);background:var(--popover,var(--background,#18181b));color:var(--popover-foreground,var(--foreground,#fafafa));font:13.5px/1.45 var(--font-sans,system-ui,-apple-system,sans-serif);border-radius:12px;padding:16px 18px;box-shadow:0 12px 36px rgba(0,0,0,.42);text-align:left';
  function add(tag, text, css = '', parent = box) {
   const el = document.createElement(tag); el.textContent = text; el.style.cssText = css; parent.append(el); return el;
  }
  const hdr = add('div', '', 'display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px');
  add('span', 'Brave Browser Permission', 'font-size:11.5px;font-weight:600;letter-spacing:.02em;text-transform:uppercase;color:var(--muted-foreground,#a1a1aa)', hdr);
  add('span', 'Shared session', 'font-size:11px;font-weight:500;padding:2px 8px;border-radius:999px;background:var(--secondary,#27272a);color:var(--muted-foreground,#a1a1aa);border:1px solid var(--border,#2f313a)', hdr);
  add('div', x.title, 'font-size:14.5px;font-weight:600;color:var(--foreground,#fafafa);margin:2px 0 8px');
  const pre = add('pre', x.details, 'margin:0 0 10px;max-height:28vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;background:var(--secondary,#202024);border:1px solid var(--border,#2f313a);padding:10px 12px;border-radius:8px;font:12.5px/1.5 var(--font-mono,ui-monospace,Consolas,monospace);color:var(--foreground,#f4f4f5)');
  const hint = add('div', '', 'margin:0 0 12px;font-size:12px;color:var(--muted-foreground,#a1a1aa)');
  const actions = add('div', '', 'display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap');
  function button(label, choice, primary) {
   const css = primary
    ? 'cursor:pointer;height:34px;padding:0 14px;border:1px solid transparent;border-radius:8px;font:500 12.5px var(--font-sans,system-ui,sans-serif);background:var(--primary,#f4f4f5);color:var(--primary-foreground,#18181b)'
    : 'cursor:pointer;height:34px;padding:0 14px;border:1px solid var(--border,#2f313a);border-radius:8px;font:500 12.5px var(--font-sans,system-ui,sans-serif);background:var(--background,transparent);color:var(--foreground,#fafafa)';
   const el = add('button', label, css, actions);
   el.type = 'button';
   el.onclick = async (e) => {
    if (!e.isTrusted || current !== x.id || el.disabled) return;
    ok.disabled = no.disabled = true;
    try { await send({ id: x.id, choice }); } catch {}
    if (current === x.id) { version++; show(null); }
   };
   return el;
  }
  const no = button('Reject', 'deny', false), ok = button(x.session ? 'Approve for session' : 'Approve once', 'allow', true);
  function refresh() {
   if (no.disabled) return;
   ok.disabled = pre.scrollTop + pre.clientHeight < pre.scrollHeight - 2;
   ok.style.opacity = ok.disabled ? '.45' : '1';
   ok.style.cursor = ok.disabled ? 'default' : 'pointer';
   hint.textContent = ok.disabled ? 'Scroll to the end to approve.' : 'Choose here or in the notification. The first decision counts.';
  }
  pre.onscroll = refresh; document.body.append(box); refresh();
 }
 (async function poll() {
  while (true) {
   const v = version;
   try {
    const data = await send({ current });
    if (v === version) show(data.review);
    await new Promise((r) => setTimeout(r, 120));
   } catch { show(null); await new Promise((r) => setTimeout(r, 2500)); }
  }
 })();
}

var qwenPermChain;
function qwenBrowserPermCall(action = 'status') {
 if (!VEIL_BROWSER_ENABLED) return Promise.resolve({});
 const work = () => qwenPermRun(action);
 return qwenPermChain = (qwenPermChain || Promise.resolve()).then(work, work);
}
async function qwenPermRun(action) {
 const st = getQwenBrowserPermState();
 const c = localTemporaryClient;
 if (!c) return { ...st };
 try {
  const r = await c._fetch(c.baseUrl + '/local-temporary-chat', {
   method: 'POST',
   headers: c.headers({ 'Content-Type': 'application/json', 'X-Temporary-Chat': '1' }),
   cache: 'no-store',
   redirect: 'error',
   body: JSON.stringify({ browserFullAccess: action }),
  });
  if (r.ok) {
   const data = await r.json();
   if (data && data.ok) {
    st.mode = data.mode || 'off';
    st.active = Boolean(data.active); st.autoSave = Boolean(data.autoSave);
    notifyQwenBrowserPerm();
    if (action !== 'status' && IS_VEIL_TEMP_FRAME && VEIL_TEMP_PARENT_ORIGIN) {
     try { window.parent.postMessage({ type: 'qtcVeilFlagsChanged' }, VEIL_TEMP_PARENT_ORIGIN); } catch {}
    }
   }
  }
 } catch {}
 return { ...st };
}
if (typeof window !== 'undefined' && !window.__qwenBrowserPermFocusBound) {
 window.__qwenBrowserPermFocusBound = true;
 window.addEventListener('focus', () => { void qwenBrowserPermCall('status'); });
}

function LocalBrowserPermControl({ btnClass }) {
 if (!VEIL_BROWSER_ENABLED && !VEIL_STRICT_ENABLED) return null;
 const [st, setSt] = VEIL_REACT.useState(() => ({ ...getQwenBrowserPermState() }));
 const [strictSt, setStrictSt] = VEIL_REACT.useState(() => ({ ...getQwenStrictToolsState() }));
 const [open, setOpen] = VEIL_REACT.useState(false);
 const [pos, setPos] = VEIL_REACT.useState({ left: 12, top: 12 });
 const btnRef = VEIL_REACT.useRef(null);
 const popRef = VEIL_REACT.useRef(null);

 VEIL_REACT.useEffect(() => {
  const onUpdate = (next) => setSt(next);
  const onStrict = (next) => setStrictSt(next);
  const listeners = getQwenBrowserPermListeners();
  const sListeners = getQwenStrictToolsListeners();
  if (VEIL_BROWSER_ENABLED) listeners.add(onUpdate);
  if (VEIL_STRICT_ENABLED) sListeners.add(onStrict);
  let cancelled = false;
  (async () => {
   for (let k = 0; !localTemporaryClient && k < 40 && !cancelled; k++) await new Promise((r) => setTimeout(r, 150));
   if (!cancelled && localTemporaryClient) {
    if (VEIL_BROWSER_ENABLED) await qwenBrowserPermCall('status');
    if (VEIL_STRICT_ENABLED) await qwenStrictToolsCall('status');
   }
  })();
  return () => {
   cancelled = true;
   if (VEIL_BROWSER_ENABLED) listeners.delete(onUpdate);
   if (VEIL_STRICT_ENABLED) sListeners.delete(onStrict);
  };
 }, []);

 VEIL_REACT.useEffect(() => {
  if (!open) return;
  const onDown = (ev) => {
   if (popRef.current?.contains(ev.target) || btnRef.current?.contains(ev.target)) return;
   setOpen(false);
  };
  const onKey = (ev) => {
   if (ev.key === 'Escape') { ev.stopPropagation(); setOpen(false); btnRef.current?.focus(); }
  };
  document.addEventListener('mousedown', onDown, true);
  document.addEventListener('keydown', onKey, true);
  return () => {
   document.removeEventListener('mousedown', onDown, true);
   document.removeEventListener('keydown', onKey, true);
  };
 }, [open]);

 const toggleMenu = (ev) => {
  ev.stopPropagation();
  if (open) { setOpen(false); return; }
  const rect = btnRef.current?.getBoundingClientRect();
  if (rect) {
   const pw = 330, ph = Math.min(450, window.innerHeight - 16);
   const left = Math.max(8, Math.min(rect.left, window.innerWidth - pw - 8));
   const top = rect.top - ph - 8 >= 8 ? rect.top - ph - 8 : Math.min(window.innerHeight - ph - 8, rect.bottom + 8);
   setPos({ left, top });
  }
  setOpen(true);
  void qwenBrowserPermCall('status');
 };

 const selectMode = async (id) => {
  setOpen(false);
  await qwenBrowserPermCall(id);
 };

 const curKey = st.mode === 'session-next' ? 'session' : st.mode;
 const isFull = st.mode !== 'off';
 const tint = ['persistent', 'downloads'].includes(st.mode) ? 'var(--destructive,#ef4444)' : (curKey === 'session' ? '#b4aaff' : void 0);

 const globeIcon = VEIL_JSX.jsxs('svg', {
  width: 14, height: 14, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7,
  style: { flexShrink: 0 }, 'aria-hidden': 'true',
  children: [
   VEIL_JSX.jsx('circle', { cx: 12, cy: 12, r: 9 }),
   VEIL_JSX.jsx('path', { d: 'M3.6 9h16.8M3.6 15h16.8M12 3c2.5 2.7 3.8 5.8 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.8-3.8-9s1.3-6.3 3.8-9Z' }),
  ],
 });
 const chevIcon = VEIL_JSX.jsx('svg', {
  width: 12, height: 12, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round',
  style: { flexShrink: 0, opacity: 0.75 }, 'aria-hidden': 'true',
  children: VEIL_JSX.jsx('path', { d: 'M6 9l6 6 6-6' }),
 });

 const popover = open && typeof document !== 'undefined' ? VEIL_DOM.createPortal(
  VEIL_JSX.jsxs('div', {
   ref: popRef,
   role: 'menu',
   'data-qwen-browser-perm-popover': 'true',
   style: {
    position: 'fixed', left: pos.left + 'px', top: pos.top + 'px', zIndex: 99999,
    width: '330px', maxHeight: 'min(450px,calc(100vh - 16px))', overflowY: 'auto', padding: '6px', borderRadius: '12px',
    border: '1px solid var(--border, #2f313a)', background: 'var(--popover, #1e1f26)',
    color: 'var(--popover-foreground, #f4f4f8)', boxShadow: '0 14px 36px rgba(0,0,0,.48)',
    fontFamily: 'var(--font-sans, system-ui, sans-serif)',
   },
   children: [
    VEIL_JSX.jsxs('div', {
     style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '6px 10px 4px', fontSize: '11px', fontWeight: 600, letterSpacing: '.03em', textTransform: 'uppercase', color: 'var(--muted-foreground, #9aa0b4)' },
     children: [
      VEIL_JSX.jsx('span', { children: 'Brave Browser Permission' }),
      VEIL_JSX.jsx('span', { style: { fontWeight: 500, textTransform: 'none', letterSpacing: 0 }, children: st.active ? 'Brave open · Live' : 'Brave closed' }),
     ],
    }),
    ...getQwenBrowserPermOpts().map((opt) => {
     const selected = curKey === opt.id;
     return VEIL_JSX.jsxs('button', {
      type: 'button',
      role: 'menuitemradio',
      'aria-checked': selected,
      onClick: () => void selectMode(opt.id),
      style: {
       display: 'flex', alignItems: 'flex-start', gap: '10px', width: '100%', padding: '8px 10px',
       border: 'none', borderRadius: '8px', cursor: 'pointer', textAlign: 'left',
       background: selected ? 'var(--accent, #2b2d38)' : 'transparent',
       color: opt.danger ? 'var(--destructive, #ef4444)' : 'inherit',
      },
      children: [
       VEIL_JSX.jsxs('div', {
        style: { flex: 1, minWidth: 0 },
        children: [
         VEIL_JSX.jsx('div', { style: { fontSize: '13px', fontWeight: 600, lineHeight: 1.3 }, children: opt.label }),
         VEIL_JSX.jsx('div', { style: { fontSize: '12px', lineHeight: 1.35, marginTop: '2px', color: opt.danger ? 'color-mix(in srgb, var(--destructive,#ef4444) 82%, transparent)' : 'var(--muted-foreground, #9aa0b4)' }, children: opt.desc }),
        ],
       }),
       selected ? VEIL_JSX.jsx('span', { style: { fontSize: '13px', fontWeight: 700, marginTop: '2px' }, children: '✓' }) : null,
      ],
     }, opt.id);
    }),
    VEIL_JSX.jsx('div', {
     style: { padding: '6px 10px 4px', fontSize: '11.5px', color: 'var(--muted-foreground, #9aa0b4)', borderTop: '1px solid var(--border, #2f313a)', marginTop: '4px' },
     children: 'Auto-save overrides download prompts. Browser settings stay locked.',
    }),
   ],
  }),
  document.body
 ) : null;

 return VEIL_JSX.jsxs(VEIL_JSX.Fragment, {
  children: [
   VEIL_BROWSER_ENABLED ? VEIL_JSX.jsxs('button', {
    ref: btnRef,
    type: 'button',
    className: btnClass || '',
    'data-qwen-browser-perm-btn': 'true',
    'data-mode': st.mode,
    'aria-haspopup': 'menu',
    'aria-expanded': open,
    title: 'Brave Browser Permission (' + formatBrowserPermShort(st.mode) + ' · browser settings always locked)',
    style: {
     display: 'inline-flex', alignItems: 'center', gap: '5px',
     ...(tint ? { color: tint } : {}),
     ...(isFull ? { fontWeight: 500 } : {}),
    },
    onMouseDown: (ev) => ev.preventDefault(),
    onClick: toggleMenu,
    children: [globeIcon, VEIL_JSX.jsx('span', { children: formatBrowserPermShort(st.mode) }), chevIcon],
   }) : null,
   VEIL_BROWSER_ENABLED ? VEIL_JSX.jsx('button', {
    type: 'button', className: btnClass || '', role: 'switch', 'aria-checked': !!st.autoSave,
    title: 'Auto-save supported downloads without asking. Defaults to Downloads. The model may choose any writable local directory.',
    style: { whiteSpace: 'nowrap', color: st.autoSave ? 'var(--destructive,#ef4444)' : undefined },
    onMouseDown: (e) => e.preventDefault(), onClick: () => void changeAutoSave(),
    children: st.autoSave ? 'Auto-save ON' : 'Auto-save OFF',
   }) : null,
   VEIL_STRICT_ENABLED ? VEIL_JSX.jsx('button', {
    type: 'button', className: btnClass || '', role: 'switch', 'aria-checked': !!strictSt.enabled,
    'data-qwen-strict-tools-btn': 'true',
    title: 'Strict tool mode (anyOf): always toggleable, including mid-run. Takes effect on the next model call.',
    style: { whiteSpace: 'nowrap', color: strictSt.enabled ? '#86efac' : undefined, fontWeight: strictSt.enabled ? 500 : undefined },
    onMouseDown: (e) => e.preventDefault(), onClick: () => void changeStrictTools(),
    children: strictSt.enabled ? 'Strict: ON' : 'Strict: OFF',
   }) : null,
   VEIL_BROWSER_ENABLED ? popover : null,
  ],
 });
}
async function changeAutoSave() {
 const next = !getQwenBrowserPermState().autoSave;
 const result = await qwenBrowserPermCall(next ? 'auto-on' : 'auto-off');
 if (result.autoSave !== next) window.alert('Auto-save change could not be confirmed. Check Brave status.');
}
var qwenStrictToolsState, qwenStrictToolsListeners, qwenStrictToolsChain;
function getQwenStrictToolsState() {
 return qwenStrictToolsState || (qwenStrictToolsState = { enabled: true });
}
function getQwenStrictToolsListeners() {
 return qwenStrictToolsListeners || (qwenStrictToolsListeners = new Set());
}
function notifyQwenStrictTools() {
 const snap = { ...getQwenStrictToolsState() };
 for (const fn of [...getQwenStrictToolsListeners()]) { try { fn(snap); } catch {} }
}
function qwenStrictToolsCall(action = 'status') {
 if (!VEIL_STRICT_ENABLED) return Promise.resolve({ enabled: false });
 const work = () => qwenStrictToolsRun(action);
 return qwenStrictToolsChain = (qwenStrictToolsChain || Promise.resolve()).then(work, work);
}
async function qwenStrictToolsRun(action) {
 const st = getQwenStrictToolsState();
 const c = localTemporaryClient;
 if (!c) return { ...st };
 try {
  const r = await c._fetch(c.baseUrl + '/local-temporary-chat', {
   method: 'POST',
   headers: c.headers({ 'Content-Type': 'application/json', 'X-Temporary-Chat': '1' }),
   cache: 'no-store',
   redirect: 'error',
   body: JSON.stringify({ strictTools: action }),
  });
  if (r.ok) {
   const data = await r.json();
   if (data && data.ok) {
    st.enabled = Boolean(data.enabled);
    notifyQwenStrictTools();
    if (action !== 'status' && IS_VEIL_TEMP_FRAME && VEIL_TEMP_PARENT_ORIGIN) {
     try { window.parent.postMessage({ type: 'qtcVeilFlagsChanged' }, VEIL_TEMP_PARENT_ORIGIN); } catch {}
    }
   }
  }
 } catch {}
 return { ...st };
}
async function changeStrictTools() {
 const st = getQwenStrictToolsState();
 const next = !st.enabled;
 // Optimistic UI toggle so clicking mid-run feels instant; never disabled during generation.
 st.enabled = next;
 notifyQwenStrictTools();
 const res = await qwenStrictToolsCall(next ? 'on' : 'off');
 if (res.enabled !== next) {
  st.enabled = Boolean(res.enabled);
  notifyQwenStrictTools();
 }
}
if (VEIL_STRICT_ENABLED && typeof window !== 'undefined' && !window.__qwenStrictToolsFocusBound) {
 window.__qwenStrictToolsFocusBound = true;
 window.addEventListener('focus', () => { void qwenStrictToolsCall('status'); });
}

/* Embedded Temporary Chat frame bridge: runs inside the isolated temporary qwen serve iframe. */
if (IS_VEIL_TEMP_FRAME && typeof window !== 'undefined' && !window.__qtcFrameBridgeBound) {
 window.__qtcFrameBridgeBound = true;
 const postParent = (msg) => {
  if (!VEIL_TEMP_PARENT_ORIGIN) return;
  try { window.parent.postMessage(msg, VEIL_TEMP_PARENT_ORIGIN); } catch {}
 };
 const applyParentTheme = (data) => {
  try {
   if (typeof data?.theme === 'string') localStorage.setItem('qwen-code-web-shell-theme', data.theme);
   if (typeof data?.presets === 'string') localStorage.setItem('qwen-code-web-shell-presets', data.presets);
   if (typeof data?.careMode === 'string') localStorage.setItem('qwen-code-web-shell-care-mode', data.careMode);
   const isDark = data?.isDark === true;
   const root = document.documentElement;
   root.classList.toggle('theme-dark', isDark);
   root.classList.toggle('dark', isDark);
   root.classList.toggle('theme-light', !isDark);
   if (typeof data?.bg === 'string' && data.bg) {
    root.style.setProperty('--web-shell-canvas', data.bg);
    root.style.backgroundColor = data.bg;
   }
   if (typeof data?.fg === 'string' && data.fg) {
    root.style.setProperty('--web-shell-text', data.fg);
   }
  } catch {}
 };
 const getComposerEl = () => document.querySelector('[contenteditable="true"], textarea');
 const getComposerText = (el) => el ? (el.tagName === 'TEXTAREA' ? (el.value || '') : (el.innerText || el.textContent || '')) : '';
 window.addEventListener('message', (ev) => {
  if (ev.origin !== VEIL_TEMP_PARENT_ORIGIN) return;
  const msg = ev.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'qtcSyncTheme') applyParentTheme(msg);
  else if (msg.type === 'qtcRefreshVeilFlags') {
   if (VEIL_BROWSER_ENABLED) void qwenBrowserPermCall('status');
   if (VEIL_STRICT_ENABLED) void qwenStrictToolsCall('status');
  } else if (msg.type === 'qtcFocusComposer') {
   const ce = getComposerEl();
   if (ce) try { ce.focus(); } catch {}
  }
 });

 // Block /remember in Temporary Chat composer so memories are never mutated
 const showFrameToast = (text) => {
  const prev = document.getElementById('qtc-frame-toast');
  if (prev) prev.remove();
  const n = document.createElement('div');
  n.id = 'qtc-frame-toast';
  n.textContent = text;
  n.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);z-index:2147483646;padding:10px 16px;border-radius:10px;border:1px solid var(--border,#333);background:var(--popover,#1e1f26);color:var(--foreground,#fafafa);font:13px var(--font-sans,system-ui,sans-serif);box-shadow:0 8px 24px rgba(0,0,0,.4)';
  document.body.appendChild(n);
  setTimeout(() => n.remove(), 3200);
 };
 document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
   const ce = ev.target?.closest?.('[contenteditable="true"], textarea');
   if (ce && /^\s*\/remember\b/i.test(getComposerText(ce))) {
    ev.preventDefault();
    ev.stopImmediatePropagation();
    showFrameToast('Saving memories with /remember is disabled in Temporary chat. Use a normal chat to save memories.');
   }
  }
 }, true);
 document.addEventListener('click', (ev) => {
  const btn = ev.target?.closest?.('button[aria-label*="Send"],button[title*="Send"]');
  if (!btn) return;
  const ce = getComposerEl();
  if (ce && /^\s*\/remember\b/i.test(getComposerText(ce))) {
   ev.preventDefault();
   ev.stopImmediatePropagation();
   showFrameToast('Saving memories with /remember is disabled in Temporary chat. Use a normal chat to save memories.');
  }
 }, true);

 // Notify parent the exact millisecond Normal Chat composer mounts & track active chat sessionId
 let lastReady = false, lastChatId = '';
 let mountObs = null;
 const emitFrameState = () => {
  const ready = Boolean(getComposerEl());
  const m = location.pathname.match(/\/session\/([^/?#]+)/);
  const chatSessionId = m ? decodeURIComponent(m[1]) : '';
  if (ready && mountObs) { mountObs.disconnect(); mountObs = null; }
  if (ready !== lastReady || chatSessionId !== lastChatId) {
   lastReady = ready;
   lastChatId = chatSessionId;
   postParent({ type: 'qtcFrameState', ready, chatSessionId });
  }
 };
 if (typeof MutationObserver !== 'undefined') {
  mountObs = new MutationObserver(emitFrameState);
  mountObs.observe(document.documentElement, { childList: true, subtree: true });
 }
 emitFrameState();
 window.addEventListener('DOMContentLoaded', emitFrameState);
 setInterval(emitFrameState, 800);
 window.addEventListener('popstate', emitFrameState);
}

/* Host Temporary Chat pane in the main Qwen Code Desktop window:
   embeds the real Normal Chat UI (from an isolated volatile qwen serve sub-daemon)
   under a slim Temporary Chat header bar with Unpersonalized/Personalized,
   Workspace/Temp folder, Skills/No tools, Save to normal chat, Clear, and End & clear. */
function showLocalTemporaryChat() {
 if (IS_VEIL_TEMP_FRAME) return;
 if (document.getElementById('qtc-window')) return;
 const side = document.querySelector('[data-sidebar-shell]');
 const normal = side?.nextElementSibling;
 if (!normal) return;

 const d = document.createElement('div');
 d.className = normal.className;
 d.id = 'qtc-window';
 d.setAttribute('aria-label', 'Temporary chat');

 const sheet = new CSSStyleSheet();
 sheet.replaceSync(`
#qtc-window{box-sizing:border-box;position:relative;display:flex;flex-direction:column;flex:1 1 0;min-width:0;min-height:0;color:var(--foreground);background:var(--background);font-family:var(--font-sans,system-ui,-apple-system,sans-serif);font-size:14px;overflow:hidden}
#qtc-window+*{display:none!important}
#qtc-window *{box-sizing:border-box}
#qtc-window .qtc-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 12px;min-height:44px;flex-shrink:0;border-bottom:1px solid var(--border);background:var(--background);flex-wrap:wrap}
#qtc-window .qtc-head-left{display:flex;align-items:center;gap:6px;min-width:0;flex-wrap:wrap}
#qtc-window .qtc-head-title{font-size:13px;font-weight:600;color:var(--foreground);white-space:nowrap}
#qtc-window .qtc-head-actions{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
#qtc-window .qtc-head-actions button[hidden],#qtc-window .qtc-note[hidden]{display:none}
#qtc-window .qtc-head-actions button:disabled{opacity:.45;cursor:default}
#qtc-window .qtc-seg{display:inline-flex;align-items:center;padding:2px;border-radius:8px;border:1px solid var(--border);background:color-mix(in srgb,var(--secondary,#27272a) 70%,transparent);gap:2px}
#qtc-window .qtc-seg button{height:23px;padding:0 8px;border:none;border-radius:6px;background:transparent;color:var(--muted-foreground);font:500 11.5px var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;transition:background .12s,color .12s}
#qtc-window .qtc-seg button:hover{color:var(--foreground)}
#qtc-window .qtc-seg button[data-active="true"]{background:var(--background);color:var(--foreground);box-shadow:0 1px 2px rgba(0,0,0,.22)}
#qtc-window .qtc-seg button[data-active="true"][data-personalized="true"]{color:var(--agent-purple-300,#c4b5fd)}
#qtc-window .qtc-ctrl-btn{display:inline-flex;align-items:center;gap:5px;height:27px;padding:0 8px;border-radius:7px;border:1px solid var(--border);background:transparent;color:var(--muted-foreground);font:500 11.5px var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;transition:background .12s,color .12s,border-color .12s}
#qtc-window .qtc-ctrl-btn:hover,#qtc-window .qtc-ctrl-btn[data-open="true"]{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-ctrl-btn[data-active="true"]{color:var(--foreground);border-color:color-mix(in srgb,var(--primary,#a78bfa) 42%,var(--border))}
#qtc-window .qtc-ghost-btn{display:inline-flex;align-items:center;gap:5px;height:27px;padding:0 9px;border-radius:7px;border:1px solid var(--border);background:transparent;color:var(--muted-foreground);font:500 11.5px var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;transition:background .12s,color .12s,border-color .12s}
#qtc-window .qtc-ghost-btn:hover{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-note{font-size:11.5px;color:var(--muted-foreground);white-space:nowrap;padding:0 4px}
@media (max-width: 1220px){#qtc-window .qtc-note{display:none}}
#qtc-window .qtc-frame-wrap{position:relative;flex:1 1 0;min-height:0;min-width:0;display:flex;flex-direction:column;background:var(--web-shell-canvas,var(--background))}
#qtc-window .qtc-iframe{flex:1 1 0;width:100%;height:100%;border:0;background:transparent;display:block}
#qtc-window .qtc-loading{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;background:var(--web-shell-canvas,var(--background));color:var(--muted-foreground);font-size:13.5px;z-index:10;transition:opacity .15s ease}
#qtc-window .qtc-loading[hidden]{display:none}
#qtc-window .qtc-spinner{width:22px;height:22px;border-radius:50%;border:2px solid var(--border);border-top-color:var(--foreground);animation:qtc-spin .75s linear infinite}
@keyframes qtc-spin{to{transform:rotate(360deg)}}
#qtc-window .qtc-popover{position:fixed;z-index:100000;min-width:250px;max-width:360px;max-height:min(420px,calc(100vh - 20px));overflow-y:auto;padding:6px;border-radius:12px;border:1px solid var(--border,#2f313a);background:var(--popover,#1e1f26);color:var(--popover-foreground,#f4f4f8);box-shadow:0 14px 36px rgba(0,0,0,.48)}
#qtc-window .qtc-pop-section{padding:6px 10px 4px;font-size:11px;font-weight:600;letter-spacing:.03em;text-transform:uppercase;color:var(--muted-foreground)}
#qtc-window .qtc-pop-item{display:flex;align-items:flex-start;gap:8px;width:100%;padding:7px 10px;border:none;border-radius:8px;background:transparent;color:inherit;cursor:pointer;text-align:left;font:500 12.5px/1.35 var(--font-sans,system-ui,sans-serif)}
#qtc-window .qtc-pop-item:hover,#qtc-window .qtc-pop-item[data-selected="true"]{background:var(--accent,#2b2d38)}
#qtc-window .qtc-pop-desc{font-size:11.5px;font-weight:400;color:var(--muted-foreground);margin-top:2px;overflow-wrap:anywhere}
#qtc-window .qtc-pop-check{margin-left:auto;font-weight:700;font-size:12.5px}
#qtc-window .qtc-pop-input-row{display:flex;gap:6px;padding:6px 8px 4px}
#qtc-window .qtc-pop-input{flex:1;min-width:0;height:30px;padding:0 8px;border-radius:7px;border:1px solid var(--border);background:var(--background);color:var(--foreground);font:12px var(--font-mono,ui-monospace,Consolas,monospace)}
#qtc-window .qtc-toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);z-index:2147483646;padding:10px 16px;border-radius:10px;border:1px solid var(--border);background:var(--popover,#1e1f26);color:var(--foreground,#fafafa);font:13px var(--font-sans,system-ui,sans-serif);box-shadow:0 10px 28px rgba(0,0,0,.45)}
 `);
 document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];

 const svgEl = (w, h, paths) => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('width', w); s.setAttribute('height', h); s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor');
  s.setAttribute('stroke-width', '1.7'); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round');
  s.style.flexShrink = '0';
  for (const p of paths) {
   const node = document.createElementNS('http://www.w3.org/2000/svg', 'path');
   node.setAttribute('d', p);
   s.appendChild(node);
  }
  return s;
 };
 const el = (tag, parent, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  if (parent) parent.appendChild(n);
  return n;
 };

 const makeSessionId = () => (typeof crypto !== 'undefined' && crypto.randomUUID)
  ? crypto.randomUUID()
  : ('qtc-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10));

 const state = {
  sessionId: makeSessionId(),
  chatSessionId: '',
  frameOrigin: '',
  personalized: false,
  notesCount: 0,
  workspaceCwd: '',
  workspaceName: '',
  skill: '',
  skills: [],
  workspaces: [],
  hasMessages: false,
  turns: 0,
  saving: false,
  bootSeq: 0,
 };

 const apiPost = async (body, opts = {}) => {
  const c = localTemporaryClient;
  if (!c) throw Error('Desktop connection is not ready.');
  return c._fetch(c.baseUrl + '/local-temporary-chat', {
   method: 'POST',
   headers: c.headers({ 'Content-Type': 'application/json', 'X-Temporary-Chat': '1' }),
   cache: 'no-store',
   redirect: 'error',
   body: JSON.stringify(body),
   ...opts,
  });
 };

 let activePopover = null;
 const closePopover = () => {
  if (!activePopover) return;
  activePopover.el.remove();
  activePopover.trigger?.removeAttribute('data-open');
  document.removeEventListener('mousedown', activePopover.onDocDown, true);
  document.removeEventListener('keydown', activePopover.onKey, true);
  activePopover = null;
 };
 const openPopover = (trigger, buildFn) => {
  if (activePopover && activePopover.trigger === trigger) { closePopover(); return; }
  closePopover();
  const pop = el('div', d, 'qtc-popover');
  buildFn(pop);
  trigger.setAttribute('data-open', 'true');
  const rect = trigger.getBoundingClientRect();
  pop.style.visibility = 'hidden';
  const pw = pop.offsetWidth, ph = pop.offsetHeight;
  const left = Math.max(8, Math.min(rect.left, window.innerWidth - pw - 8));
  const top = Math.min(window.innerHeight - ph - 8, rect.bottom + 6);
  pop.style.left = left + 'px';
  pop.style.top = Math.max(8, top) + 'px';
  pop.style.visibility = 'visible';
  const onDocDown = (ev) => { if (!pop.contains(ev.target) && !trigger.contains(ev.target)) closePopover(); };
  const onKey = (ev) => { if (ev.key === 'Escape') { ev.stopPropagation(); closePopover(); trigger.focus(); } };
  document.addEventListener('mousedown', onDocDown, true);
  document.addEventListener('keydown', onKey, true);
  activePopover = { el: pop, trigger, onDocDown, onKey };
 };

 let toastTimer = null;
 const showToast = (msg) => {
  const prev = d.querySelector('.qtc-toast');
  if (prev) prev.remove();
  if (toastTimer) clearTimeout(toastTimer);
  const t = el('div', d, 'qtc-toast', msg);
  toastTimer = setTimeout(() => t.remove(), 3000);
 };

 // Header Bar (slim native-styled Temporary Chat controls above the real Normal Chat UI)
 const head = el('div', d, 'qtc-head');
 const headLeft = el('div', head, 'qtc-head-left');
 headLeft.append(svgEl(15, 15, ['M4 7a9 9 0 0 1 5-4 M13 3a9 9 0 0 1 6 3 M21 10a9 9 0 0 1-1 6 M17 19a9 9 0 0 1-9 1L3 21l1-5 M3 13v-2 M12 8v4l3 2']));
 el('span', headLeft, 'qtc-head-title', 'Temporary chat');

 // Unpersonalized | Personalized segmented toggle
 const memSeg = el('div', headLeft, 'qtc-seg');
 memSeg.setAttribute('role', 'group');
 memSeg.setAttribute('aria-label', 'Memory isolation mode');
 const btnUnp = el('button', memSeg, '', 'Unpersonalized');
 btnUnp.type = 'button';
 btnUnp.title = 'Uses only this temporary chat. Saved memories stay strictly out (even in YOLO mode).';
 const btnPer = el('button', memSeg, '', 'Personalized');
 btnPer.type = 'button';
 btnPer.dataset.personalized = 'true';
 btnPer.title = 'Mirrors saved user memories read-only into this temporary chat. Never writes new memories.';

 // Temp folder / Workspace button
 const wsBtn = el('button', headLeft, 'qtc-ctrl-btn');
 wsBtn.type = 'button';
 wsBtn.title = 'Temporary empty folder or choose a workspace folder';

 // All tools / Skills / No tools button
 const skillBtn = el('button', headLeft, 'qtc-ctrl-btn');
 skillBtn.type = 'button';
 skillBtn.title = 'Skills & Tools (All tools, No tools, or prioritize a skill)';

 const headRight = el('div', head, 'qtc-head-actions');
 const metaNote = el('span', headRight, 'qtc-note', 'No history or memory writes');

 const saveBtn = el('button', headRight, 'qtc-ghost-btn', 'Save to normal chat');
 saveBtn.type = 'button';
 saveBtn.hidden = true;
 saveBtn.style.color = 'var(--foreground)';
 saveBtn.title = 'Choose a title and workspace before saving full history to normal chat';

 const newBtn = el('button', headRight, 'qtc-ghost-btn', 'Clear');
 newBtn.type = 'button';
 newBtn.hidden = true;
 newBtn.title = 'Wipe this temporary chat and start a clean temporary session';

 const endBtn = el('button', headRight, 'qtc-ghost-btn', 'End & clear');
 endBtn.type = 'button';
 endBtn.title = 'Destroy this temporary chat, wipe all temporary files, and return to normal chat';

 // Main embedded Normal Chat frame area
 const frameWrap = el('div', d, 'qtc-frame-wrap');
 const loading = el('div', frameWrap, 'qtc-loading');
 const spinEl = el('div', loading, 'qtc-spinner');
 const loadText = el('div', loading, '', 'Starting temporary chat…');
 const retryBtn = el('button', loading, 'qtc-ghost-btn', 'Retry');
 retryBtn.type = 'button';
 retryBtn.hidden = true;
 const iframe = el('iframe', frameWrap, 'qtc-iframe');
 iframe.id = 'qtc-native-frame';
 iframe.title = 'Temporary chat';
 iframe.setAttribute('allow', 'clipboard-read; clipboard-write; microphone');

 const readThemePayload = () => {
  const root = document.documentElement;
  const isDark = root.classList.contains('dark') || root.classList.contains('theme-dark');
  const cs = getComputedStyle(root);
  return {
   type: 'qtcSyncTheme',
   isDark,
   theme: (() => { try { return localStorage.getItem('qwen-code-web-shell-theme') || (isDark ? 'dark' : 'light'); } catch { return isDark ? 'dark' : 'light'; } })(),
   presets: (() => { try { return localStorage.getItem('qwen-code-web-shell-presets') || ''; } catch { return ''; } })(),
   careMode: (() => { try { return localStorage.getItem('qwen-code-web-shell-care-mode') || ''; } catch { return ''; } })(),
   bg: cs.getPropertyValue('--web-shell-canvas').trim() || cs.backgroundColor || '',
   fg: cs.getPropertyValue('--web-shell-text').trim() || cs.color || '',
  };
 };

 const postToFrame = (msg) => {
  if (!state.frameOrigin || !iframe.contentWindow) return;
  try { iframe.contentWindow.postMessage(msg, state.frameOrigin); } catch {}
 };

 const renderMemoryState = () => {
  btnUnp.dataset.active = String(!state.personalized);
  btnPer.dataset.active = String(state.personalized);
  btnPer.textContent = state.personalized && state.notesCount > 0 ? `Personalized (${state.notesCount})` : 'Personalized';
 };

 const renderWsBtn = () => {
  const isTemp = !state.workspaceCwd;
  wsBtn.dataset.active = String(!isTemp);
  wsBtn.replaceChildren(
   svgEl(13, 13, ['M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z']),
   el('span', null, '', isTemp ? 'Temp folder' : (state.workspaceName || state.workspaceCwd)),
   svgEl(11, 11, ['M6 9l6 6 6-6']),
  );
 };

 const renderSkillBtn = () => {
  const label = state.skill === '_none' ? 'No tools' : (state.skill ? state.skill : 'All tools');
  skillBtn.dataset.active = String(Boolean(state.skill));
  skillBtn.replaceChildren(
   svgEl(13, 13, ['M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3z']),
   el('span', null, '', label),
   svgEl(11, 11, ['M6 9l6 6 6-6']),
  );
 };

 const syncActionButtons = () => {
  metaNote.hidden = state.hasMessages;
  saveBtn.hidden = !state.hasMessages;
  saveBtn.disabled = state.saving;
  newBtn.hidden = !state.hasMessages;
  newBtn.disabled = state.saving;
 };

 const endRemoteDaemon = (keepalive = false) => {
  const sid = state.sessionId;
  if (!sid || !localTemporaryClient) return;
  try {
   void apiPost({ tempDaemon: 'end', sessionId: sid }, keepalive ? { keepalive: true } : {});
  } catch {}
 };

 const startTempDaemon = async ({ forceNew = false } = {}) => {
  const seq = ++state.bootSeq;
  loading.hidden = false;
  spinEl.hidden = false;
  retryBtn.hidden = true;
  loadText.textContent = 'Starting temporary chat…';
  state.hasMessages = false;
  state.turns = 0;
  state.chatSessionId = '';
  syncActionButtons();
  try {
   const r = await apiPost({
    tempDaemon: 'start',
    sessionId: state.sessionId,
    personalized: state.personalized,
    workspaceCwd: state.workspaceCwd,
    skill: state.skill,
    forceNew,
   });
   const info = await r.json().catch(() => ({}));
   if (seq !== state.bootSeq || !d.isConnected) return;
   if (!r.ok || !info.ok || !info.url) {
    throw Error(info.error || 'Could not start Temporary chat.');
   }
   state.notesCount = Number(info.notesCount || 0);
   state.frameOrigin = `http://127.0.0.1:${info.port}`;
   renderMemoryState();
   renderWsBtn();
   renderSkillBtn();
   const tp = readThemePayload();
   const sep = info.url.includes('#') ? info.url.indexOf('#') : info.url.length;
   const headUrl = info.url.slice(0, sep);
   const hashPart = info.url.slice(sep);
   const themeQs = `&theme=${encodeURIComponent(tp.isDark ? 'dark' : 'light')}`;
   iframe.src = headUrl + themeQs + hashPart;
  } catch (err) {
   if (seq !== state.bootSeq || !d.isConnected) return;
   spinEl.hidden = true;
   retryBtn.hidden = false;
   loadText.textContent = err?.message || 'Failed to start Temporary chat.';
  }
 };
 retryBtn.onclick = () => void startTempDaemon({ forceNew: true });

 let loadFallbackTimer = null;
 iframe.addEventListener('load', () => {
  postToFrame(readThemePayload());
  if (loadFallbackTimer) clearTimeout(loadFallbackTimer);
  loadFallbackTimer = setTimeout(() => {
   if (d.isConnected && !loading.hidden) {
    loading.hidden = true;
    postToFrame(readThemePayload());
    postToFrame({ type: 'qtcFocusComposer' });
   }
  }, 1200);
 });

 const switchDaemonSetting = async (changeFn, confirmLabel) => {
  if (state.hasMessages) {
   if (!window.confirm(`${confirmLabel} starts a fresh temporary chat and clears the current one. Continue?`)) return;
  }
  endRemoteDaemon(false);
  changeFn();
  state.sessionId = makeSessionId();
  renderMemoryState();
  renderWsBtn();
  await startTempDaemon({ forceNew: true });
 };

 btnUnp.onclick = () => {
  if (!state.personalized) return;
  void switchDaemonSetting(() => { state.personalized = false; state.notesCount = 0; }, 'Switching to Unpersonalized');
 };
 btnPer.onclick = () => {
  if (state.personalized) return;
  void switchDaemonSetting(() => { state.personalized = true; }, 'Switching to Personalized');
 };

 wsBtn.onclick = () => {
  openPopover(wsBtn, (pop) => {
   el('div', pop, 'qtc-pop-section', 'Temporary Chat Workspace');
   const addWsOpt = (cwd, label, desc) => {
    const it = el('button', pop, 'qtc-pop-item');
    it.type = 'button';
    const sel = (state.workspaceCwd || '').toLowerCase() === (cwd || '').toLowerCase();
    if (sel) it.dataset.selected = 'true';
    const box = el('div', it);
    el('div', box, '', label);
    if (desc) el('div', box, 'qtc-pop-desc', desc);
    if (sel) el('span', it, 'qtc-pop-check', '✓');
    it.onclick = () => {
     closePopover();
     if (sel) return;
     void switchDaemonSetting(() => {
      state.workspaceCwd = cwd;
      state.workspaceName = cwd ? label : '';
     }, 'Changing workspace');
    };
   };
   addWsOpt('', 'Temp folder (isolated)', 'Disposable empty folder — deleted automatically on End & clear');
   if (state.workspaces.length) {
    el('div', pop, 'qtc-pop-section', 'Normal Chat Workspaces');
    for (const w of state.workspaces) addWsOpt(w.cwd, w.name || w.cwd, w.cwd);
   }
   el('div', pop, 'qtc-pop-section', 'Other Folder');
   const browseBtn = el('button', pop, 'qtc-pop-item');
   browseBtn.type = 'button';
   el('div', browseBtn, '', 'Browse folder…');
   browseBtn.onclick = async () => {
    closePopover();
    try {
     const r = await apiPost({ pickWorkspace: true, currentCwd: state.workspaceCwd });
     const info = await r.json().catch(() => ({}));
     if (r.ok && info.ok && info.cwd) {
      void switchDaemonSetting(() => {
       state.workspaceCwd = info.cwd;
       state.workspaceName = info.name || info.cwd;
      }, 'Changing workspace');
     }
    } catch { showToast('Could not open folder picker.'); }
   };
   const row = el('div', pop, 'qtc-pop-input-row');
   const inp = el('input', row, 'qtc-pop-input');
   inp.placeholder = 'Paste folder path…';
   inp.value = state.workspaceCwd || '';
   const go = el('button', row, 'qtc-ghost-btn', 'Use');
   go.type = 'button';
   const applyTyped = async () => {
    const raw = inp.value.trim();
    try {
     const r = await apiPost({ validateWorkspace: raw });
     const info = await r.json().catch(() => ({}));
     if (!r.ok || !info.ok) { showToast(info.error || 'Folder not found.'); return; }
     closePopover();
     if ((state.workspaceCwd || '').toLowerCase() === (info.cwd || '').toLowerCase()) return;
     void switchDaemonSetting(() => {
      state.workspaceCwd = info.cwd || '';
      state.workspaceName = info.name || '';
     }, 'Changing workspace');
    } catch { showToast('Could not validate folder.'); }
   };
   go.onclick = () => void applyTyped();
   inp.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); void applyTyped(); } });
  });
 };

 skillBtn.onclick = () => {
  openPopover(skillBtn, (pop) => {
   el('div', pop, 'qtc-pop-section', 'Tools & Skills');
   const addOpt = (id, label, desc) => {
    const it = el('button', pop, 'qtc-pop-item');
    it.type = 'button';
    const sel = state.skill === id;
    if (sel) it.dataset.selected = 'true';
    const box = el('div', it);
    el('div', box, '', label);
    if (desc) el('div', box, 'qtc-pop-desc', desc);
    if (sel) el('span', it, 'qtc-pop-check', '✓');
    it.onclick = async () => {
     closePopover();
     state.skill = id;
     renderSkillBtn();
     try {
      await apiPost({ tempDaemon: 'updateMode', sessionId: state.sessionId, skill: id });
      showToast(id === '_none' ? 'Tools disabled for next turn.' : id ? `Skill "${id}" prioritized.` : 'All tools & skills enabled.');
     } catch {}
    };
   };
   addOpt('', 'All tools (default)', 'Full Qwen Code tools & installed skills (same as normal chat)');
   addOpt('_none', 'No tools', 'Direct chat only — strips tools on the next turn without restarting');
   const userSkills = state.skills.filter((s) => s.source === 'User');
   const bundledSkills = state.skills.filter((s) => s.source !== 'User');
   if (userSkills.length) {
    el('div', pop, 'qtc-pop-section', 'User Skills');
    for (const s of userSkills) addOpt(s.name, s.name, s.description || 'User skill');
   }
   if (bundledSkills.length) {
    el('div', pop, 'qtc-pop-section', 'Bundled Skills');
    for (const s of bundledSkills) addOpt(s.name, s.name, s.description || 'Bundled skill');
   }
  });
 };

 saveBtn.onclick = async (ev) => {
  if (!ev.isTrusted || state.saving || !state.hasMessages) return;
  state.saving = true;
  syncActionButtons();
  const overlay = el('dialog', d, '');
  overlay.style.cssText = 'border:1px solid #45454b;color:#fff;background:#212124;border-radius:14px;padding:22px;font:14px system-ui';
  overlay.textContent = 'Waiting for your Windows save confirmation…';
  overlay.oncancel = (e) => e.preventDefault();
  try {
   overlay.showModal();
   const r = await apiPost({ tempDaemon: 'save', sessionId: state.sessionId, chatSessionId: state.chatSessionId });
   const info = await r.json().catch(() => ({}));
   if (!r.ok) throw Error(info.error || 'Could not save this chat.');
   if (info.cancelled) return;
   if (!info.saved) throw Error('Save not confirmed.');
   overlay.close();
   close(false);
   try {
    if (info.workspaceCwd && window.__qtcOpenSaved) {
     await window.__qtcOpenSaved(info.id, info.workspaceCwd, info.noProject);
     return;
    }
   } catch {}
   const note = el('div', document.body, '', 'Saved to normal chat. Open it from the sidebar.');
   note.setAttribute('role', 'status');
   note.style.cssText = 'position:fixed;bottom:30px;left:50%;transform:translateX(-50%);z-index:2147483646;border-radius:14px;background:#29292e;color:white;padding:13px 20px;box-shadow:0 4px 24px #0005;font:14px system-ui';
   setTimeout(() => note.remove(), 5500);
  } catch (e) {
   showToast(e?.message || 'Save failed. Your temporary chat remains open.');
  } finally {
   overlay.remove();
   state.saving = false;
   if (d.isConnected) syncActionButtons();
  }
 };

 const resetChat = async () => {
  closePopover();
  endRemoteDaemon(false);
  state.sessionId = makeSessionId();
  state.workspaceCwd = '';
  state.workspaceName = '';
  state.hasMessages = false;
  state.turns = 0;
  state.chatSessionId = '';
  renderWsBtn();
  syncActionButtons();
  await startTempDaemon({ forceNew: true });
 };

 const onFrameMessage = (ev) => {
  if (!state.frameOrigin || ev.origin !== state.frameOrigin) return;
  const msg = ev.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'qtcFrameState') {
   if (msg.ready) {
    if (loadFallbackTimer) { clearTimeout(loadFallbackTimer); loadFallbackTimer = null; }
    if (!loading.hidden) {
     loading.hidden = true;
     postToFrame(readThemePayload());
     postToFrame({ type: 'qtcFocusComposer' });
    }
   }
   if (typeof msg.chatSessionId === 'string') state.chatSessionId = msg.chatSessionId;
  } else if (msg.type === 'qtcVeilFlagsChanged') {
   if (VEIL_BROWSER_ENABLED) void qwenBrowserPermCall('status');
   if (VEIL_STRICT_ENABLED) void qwenStrictToolsCall('status');
  }
 };
 window.addEventListener('message', onFrameMessage);

 const themeObs = new MutationObserver(() => postToFrame(readThemePayload()));
 themeObs.observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'style'] });

 const onFlagSyncToFrame = () => postToFrame({ type: 'qtcRefreshVeilFlags' });
 if (VEIL_BROWSER_ENABLED) getQwenBrowserPermListeners().add(onFlagSyncToFrame);
 if (VEIL_STRICT_ENABLED) getQwenStrictToolsListeners().add(onFlagSyncToFrame);

 // Lightweight status poll so Save to normal chat & Clear appear immediately after the first message
 const statusTimer = setInterval(async () => {
  if (!d.isConnected || state.saving || !state.frameOrigin) return;
  try {
   const r = await apiPost({ tempDaemon: 'status', sessionId: state.sessionId, chatSessionId: state.chatSessionId });
   if (!r.ok || !d.isConnected) return;
   const info = await r.json();
   if (info && info.ok) {
    const nextHas = Boolean(info.hasMessages);
    state.turns = Number(info.turns || 0);
    if (info.activeChatId) state.chatSessionId = info.activeChatId;
    if (nextHas !== state.hasMessages) {
     state.hasMessages = nextHas;
     syncActionButtons();
    }
   }
  } catch {}
 }, 2000);

 const close = (destroyRemote = true) => {
  if (!d.isConnected) return;
  closePopover();
  if (loadFallbackTimer) { clearTimeout(loadFallbackTimer); loadFallbackTimer = null; }
  clearInterval(statusTimer);
  themeObs.disconnect();
  window.removeEventListener('message', onFrameMessage);
  window.removeEventListener('pagehide', onPageHide);
  side.removeEventListener('click', leave, true);
  if (VEIL_BROWSER_ENABLED) getQwenBrowserPermListeners().delete(onFlagSyncToFrame);
  if (VEIL_STRICT_ENABLED) getQwenStrictToolsListeners().delete(onFlagSyncToFrame);
  iframe.src = 'about:blank';
  if (destroyRemote) endRemoteDaemon(true);
  d.remove();
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== sheet);
  if (VEIL_BROWSER_ENABLED) void qwenBrowserPermCall('status');
  if (VEIL_STRICT_ENABLED) void qwenStrictToolsCall('status');
 };
 const onPageHide = () => endRemoteDaemon(true);
 const leave = (ev) => {
  if (state.saving) { ev.preventDefault(); ev.stopPropagation(); return; }
  if (ev.target.closest('button[aria-label="Temporary chat"],[data-web-shell-sidebar-collapse]')) return;
  if (ev.target.closest('button,a,[role=button]')) close(true);
 };
 side.addEventListener('click', leave, true);
 newBtn.onclick = () => void resetChat();
 endBtn.onclick = () => close(true);
 window.addEventListener('pagehide', onPageHide);

 const loadCatalog = async () => {
  try {
   const r = await apiPost({ catalog: true });
   if (!r.ok || !d.isConnected) return;
   const info = await r.json();
   if (Array.isArray(info.skills)) state.skills = info.skills;
   if (Array.isArray(info.workspaces)) state.workspaces = info.workspaces;
  } catch {}
 };

 renderMemoryState();
 renderWsBtn();
 renderSkillBtn();
 syncActionButtons();
 normal.before(d);
 void loadCatalog();
 void startTempDaemon({ forceNew: false });
}
