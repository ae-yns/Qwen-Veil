/* Temporary chat v5: Qwen Code-matched UI, live approval mode switching,
   picture & file attachments, live streaming Markdown, thinking & tool cards. */
var localTemporaryClient;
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
if(VEIL_BROWSER_ENABLED&&typeof window!=='undefined'&&!window.__qBraveReview){
 window.__qBraveReview=true;
 let current='',panel,version=0;
 async function send(body){
  const c=localTemporaryClient;
  if(!c)throw Error();
  const r=await c._fetch(c.baseUrl+'/local-temporary-chat',{
   method:'POST',headers:c.headers({'Content-Type':'application/json','X-Temporary-Chat':'1'}),
   cache:'no-store',redirect:'error',body:JSON.stringify({braveReview:body})
  });
  if(!r.ok)throw Error();
  return r.json();
 }
 function show(x){
  if((x?.id||'')===current)return;
  panel?.remove();current=x?.id||'';
  if(!x)return;
  const box=panel=document.createElement('section');
  box.setAttribute('role','region');box.setAttribute('aria-label','Brave permission');
  box.style.cssText='position:fixed;left:50%;transform:translateX(-50%);bottom:24px;z-index:2147483647;width:min(560px,calc(100vw - 32px));max-height:70vh;overflow:auto;box-sizing:border-box;border:1px solid var(--border,#2f313a);background:var(--popover,var(--background,#18181b));color:var(--popover-foreground,var(--foreground,#fafafa));font:13.5px/1.45 var(--font-sans,system-ui,-apple-system,sans-serif);border-radius:12px;padding:16px 18px;box-shadow:0 12px 36px rgba(0,0,0,.42);text-align:left';
  function add(tag,text,css='',parent=box){
   const el=document.createElement(tag);el.textContent=text;el.style.cssText=css;parent.append(el);return el;
  }
  const hdr=add('div','','display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px');
  add('span','Brave Browser Permission','font-size:11.5px;font-weight:600;letter-spacing:.02em;text-transform:uppercase;color:var(--muted-foreground,#a1a1aa)',hdr);
  add('span','Shared session','font-size:11px;font-weight:500;padding:2px 8px;border-radius:999px;background:var(--secondary,#27272a);color:var(--muted-foreground,#a1a1aa);border:1px solid var(--border,#2f313a)',hdr);
  add('div',x.title,'font-size:14.5px;font-weight:600;color:var(--foreground,#fafafa);margin:2px 0 8px');
  const pre=add('pre',x.details,'margin:0 0 10px;max-height:28vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;background:var(--secondary,#202024);border:1px solid var(--border,#2f313a);padding:10px 12px;border-radius:8px;font:12.5px/1.5 var(--font-mono,ui-monospace,Consolas,monospace);color:var(--foreground,#f4f4f5)');
  const hint=add('div','','margin:0 0 12px;font-size:12px;color:var(--muted-foreground,#a1a1aa)');
  const actions=add('div','','display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap');
  function button(label,choice,primary){
   const css=primary
    ?'cursor:pointer;height:34px;padding:0 14px;border:1px solid transparent;border-radius:8px;font:500 12.5px var(--font-sans,system-ui,sans-serif);background:var(--primary,#f4f4f5);color:var(--primary-foreground,#18181b)'
    :'cursor:pointer;height:34px;padding:0 14px;border:1px solid var(--border,#2f313a);border-radius:8px;font:500 12.5px var(--font-sans,system-ui,sans-serif);background:var(--background,transparent);color:var(--foreground,#fafafa)';
   const el=add('button',label,css,actions);
   el.type='button';
   el.onclick=async e=>{
    if(!e.isTrusted||current!==x.id||el.disabled)return;
    ok.disabled=no.disabled=true;
    try{await send({id:x.id,choice})}catch{}
    if(current===x.id){version++;show(null)}
   };
   return el;
  }
  const no=button('Reject','deny',false),ok=button(x.session?'Approve for session':'Approve once','allow',true);
  function refresh(){
   if(no.disabled)return;
   ok.disabled=pre.scrollTop+pre.clientHeight<pre.scrollHeight-2;
   ok.style.opacity=ok.disabled?'.45':'1';
   ok.style.cursor=ok.disabled?'default':'pointer';
   hint.textContent=ok.disabled?'Scroll to the end to approve.':'Choose here or in the notification. The first decision counts.';
  }
  pre.onscroll=refresh;document.body.append(box);refresh();
 }
 (async function poll(){
  while(true){
   const v=version;
   try{
    const data=await send({current});
    if(v===version)show(data.review);
    await new Promise(r=>setTimeout(r,120));
   }catch{show(null);await new Promise(r=>setTimeout(r,2500))}
  }
 })();
}

var qwenPermChain;
function qwenBrowserPermCall(action='status'){
 if(!VEIL_BROWSER_ENABLED)return Promise.resolve({});
 const work=()=>qwenPermRun(action);
 return qwenPermChain=(qwenPermChain||Promise.resolve()).then(work,work);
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
    st.active = Boolean(data.active); st.autoSave=Boolean(data.autoSave);
    notifyQwenBrowserPerm();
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
   const pw = 330, ph = Math.min(450,window.innerHeight-16);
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
 const tint = ['persistent','downloads'].includes(st.mode) ? 'var(--destructive,#ef4444)' : (curKey === 'session' ? '#b4aaff' : void 0);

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
    width: '330px', maxHeight:'min(450px,calc(100vh - 16px))', overflowY:'auto', padding: '6px', borderRadius: '12px',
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
   VEIL_BROWSER_ENABLED ? VEIL_JSX.jsx('button',{type:'button',className:btnClass||'',role:'switch','aria-checked':!!st.autoSave,
    title:'Auto-save supported downloads without asking. Defaults to Downloads. The model may choose any writable local directory.',
    style:{whiteSpace:'nowrap',color:st.autoSave?'var(--destructive,#ef4444)':undefined},
    onMouseDown:e=>e.preventDefault(),onClick:()=>void changeAutoSave(),
    children:st.autoSave?'Auto-save ON':'Auto-save OFF'}) : null,
   VEIL_STRICT_ENABLED ? VEIL_JSX.jsx('button',{type:'button',className:btnClass||'',role:'switch','aria-checked':!!strictSt.enabled,
    'data-qwen-strict-tools-btn':'true',
    title:'Strict tool mode (anyOf): always toggleable, including mid-run. Takes effect on the next model call.',
    style:{whiteSpace:'nowrap',color:strictSt.enabled?'#86efac':undefined,fontWeight:strictSt.enabled?500:undefined},
    onMouseDown:e=>e.preventDefault(),onClick:()=>void changeStrictTools(),
    children:strictSt.enabled?'Strict: ON':'Strict: OFF'}) : null,
   VEIL_BROWSER_ENABLED ? popover : null,
  ],
 });
}
async function changeAutoSave(){
 const next=!getQwenBrowserPermState().autoSave;
 const result=await qwenBrowserPermCall(next?'auto-on':'auto-off');
 if(result.autoSave!==next)window.alert('Auto-save change could not be confirmed. Check Brave status.');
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
function showLocalTemporaryChat() {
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
#qtc-window .qtc-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 20px 8px 16px;min-height:53px;flex-shrink:0;border-bottom:1px solid var(--border);background:var(--background)}
#qtc-window .qtc-head-left{display:flex;align-items:center;gap:8px;min-width:0}
#qtc-window .qtc-head-title{font-size:14px;font-weight:550;color:var(--foreground);white-space:nowrap}
#qtc-window .qtc-pill{display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:500;color:var(--muted-foreground);background:color-mix(in srgb,var(--muted) 75%,transparent);border:1px solid var(--border);white-space:nowrap}
#qtc-window .qtc-pill[data-personalized="true"]{color:var(--agent-purple-300,#c4b5fd);border-color:color-mix(in srgb,var(--agent-purple-600,#7c3aed) 45%,transparent);background:color-mix(in srgb,var(--agent-purple-600,#7c3aed) 14%,transparent)}
#qtc-window .qtc-head-actions button[hidden]{display:none}
#qtc-window .qtc-head-actions button:disabled{opacity:.45;cursor:default}
#qtc-window .qtc-head{flex-wrap:wrap}
#qtc-window .qtc-head-actions{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
#qtc-window .qtc-ghost-btn{display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 10px;border-radius:8px;border:1px solid var(--border);background:transparent;color:var(--muted-foreground);font:500 12.5px var(--font-sans,system-ui,sans-serif);cursor:pointer;transition:background .12s,color .12s,border-color .12s}
#qtc-window .qtc-ghost-btn:hover{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-main{position:relative;container-type:inline-size;display:flex;flex-direction:column;flex:1 1 0;min-height:0;overflow:hidden}
#qtc-window:not(.qtc-has-msgs) .qtc-main{justify-content:center;overflow-y:auto}
#qtc-window .qtc-scroll{flex:1 1 0;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:12px 20px 28px}
#qtc-window:not(.qtc-has-msgs) .qtc-scroll{flex:0 0 auto;overflow:visible;padding:12px 20px 8px}
#qtc-window .qtc-thread{width:min(100%,var(--chat-responsive-content-width,var(--chat-content-width,1000px)));margin:0 auto;display:flex;flex-direction:column;gap:18px;transition:width .32s ease}
#qtc-window .qtc-welcome{display:flex;flex-direction:column;align-items:center;gap:10px;padding:24px 0 20px;text-align:center}
#qtc-window .qtc-welcome-row{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:.35em;font-size:32px;font-weight:600;line-height:40px;letter-spacing:-.02em;color:var(--foreground)}
#qtc-window .qtc-welcome-brand{background:var(--agent-logo-gradient,linear-gradient(90deg,#5b8def 0%,#6d44e8 55%,#a78bfa 100%));-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;color:var(--primary)}
#qtc-window .qtc-welcome-sub{color:color-mix(in srgb,var(--muted-foreground) 85%,transparent);font-size:15px;font-weight:400;line-height:22px}

#qtc-window .qtc-footer{position:relative;width:min(100%,var(--chat-shell-width,1040px));margin:0 auto;padding:0 20px;flex-shrink:0;transition:width .32s ease}
#qtc-window .qtc-approval-dock{margin-bottom:10px}
#qtc-window .qtc-approval-dock:empty{display:none}
#qtc-window .qtc-approval-card{width:100%;padding:14px 16px;border:1.5px solid var(--border);border-radius:12px;background:var(--background);color:var(--foreground);box-shadow:0 4px 16px rgba(0,0,0,.32)}
#qtc-window .qtc-approval-head{display:flex;align-items:center;gap:8px;font-size:13.5px;font-weight:600;margin-bottom:6px}
#qtc-window .qtc-approval-badge{margin-left:auto;font-size:11px;font-weight:500;padding:2px 7px;border-radius:999px;background:var(--secondary);color:var(--muted-foreground)}
#qtc-window .qtc-approval-code{margin:8px 0 10px;padding:10px 12px;border-radius:8px;background:var(--secondary);font-family:var(--font-mono,ui-monospace,Consolas,monospace);font-size:12.5px;line-height:1.5;max-height:22vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;color:var(--foreground)}
#qtc-window .qtc-approval-q{font-size:12.5px;color:var(--muted-foreground);margin-bottom:10px}
#qtc-window .qtc-approval-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#qtc-window .qtc-btn-primary{display:inline-flex;align-items:center;gap:6px;height:34px;padding:0 14px;border-radius:7px;border:1px solid transparent;background:var(--primary);color:var(--primary-foreground);font:500 12.5px var(--font-sans,system-ui,sans-serif);cursor:pointer}
#qtc-window .qtc-btn-primary:hover{opacity:.92}
#qtc-window .qtc-btn-secondary{display:inline-flex;align-items:center;gap:6px;height:34px;padding:0 13px;border-radius:7px;border:1px solid var(--border);background:var(--background);color:var(--foreground);font:500 12.5px var(--font-sans,system-ui,sans-serif);cursor:pointer}
#qtc-window .qtc-btn-secondary:hover{background:var(--accent)}
#qtc-window .qtc-kbd{font-size:11px;opacity:.65;padding:0 4px;border-radius:4px;border:1px solid currentColor}
#qtc-window .qtc-q-block{margin:8px 0 12px}
#qtc-window .qtc-q-top-right{margin-left:auto;display:inline-flex;align-items:center;gap:8px}
#qtc-window .qtc-q-tabs{display:inline-flex;align-items:center;gap:4px}
#qtc-window .qtc-q-tab{width:18px;height:4px;padding:0;border:none;border-radius:999px;background:var(--secondary);cursor:pointer;transition:background .15s,width .15s}
#qtc-window .qtc-q-tab[data-answered="true"]{background:color-mix(in srgb,var(--chat-editor-accent-color,#4a9eff) 48%,var(--secondary))}
#qtc-window .qtc-q-tab[data-active="true"]{width:24px;background:var(--chat-editor-accent-color,#4a9eff)}
#qtc-window .qtc-q-collapse{display:inline-flex;align-items:center;gap:4px;height:24px;padding:0 6px;border:none;border-radius:6px;background:transparent;color:var(--muted-foreground);font:500 11.5px var(--font-sans,system-ui,sans-serif);cursor:pointer}
#qtc-window .qtc-q-collapse:hover{color:var(--foreground);background:var(--accent)}
#qtc-window .qtc-q-hdr{display:inline-block;font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:color-mix(in srgb,var(--chat-editor-accent-color,#4a9eff) 16%,transparent);color:var(--agent-blue-300,#93c5fd);margin-bottom:6px}
#qtc-window .qtc-q-text{font-size:14px;font-weight:550;color:var(--foreground);margin-bottom:4px;line-height:1.45}
#qtc-window .qtc-q-sub{font-size:12px;color:var(--muted-foreground);margin-bottom:10px}
#qtc-window .qtc-q-opts{display:flex;flex-direction:column;gap:5px}
#qtc-window .qtc-q-opt{display:flex;align-items:flex-start;gap:10px;width:100%;text-align:left;padding:8px 11px;border-radius:9px;border:1px solid var(--border);background:var(--secondary);color:var(--foreground);cursor:pointer;font:400 13px/1.38 var(--font-sans,system-ui,sans-serif);transition:border-color .12s,background .12s}
#qtc-window .qtc-q-opt:hover{background:color-mix(in oklab,var(--accent),var(--foreground) 4%)}
#qtc-window .qtc-q-opt[data-selected="true"]{border-color:var(--chat-editor-accent-color,#4a9eff);background:color-mix(in srgb,var(--chat-editor-accent-color,#4a9eff) 14%,var(--secondary))}
#qtc-window .qtc-q-num{width:20px;height:20px;margin-top:1px;flex-shrink:0;border-radius:999px;background:color-mix(in srgb,var(--foreground) 10%,transparent);color:var(--muted-foreground);font-size:11.5px;font-weight:600;display:inline-flex;align-items:center;justify-content:center}
#qtc-window .qtc-q-opt[data-multi="true"] .qtc-q-num{border-radius:5px}
#qtc-window .qtc-q-opt[data-selected="true"] .qtc-q-num{background:var(--chat-editor-accent-color,#4a9eff);color:#fff}
#qtc-window .qtc-q-label-row{display:inline-flex;align-items:center;flex-wrap:wrap;gap:6px}
#qtc-window .qtc-q-rec{font-size:11px;font-weight:550;padding:1px 6px;border-radius:999px;background:color-mix(in srgb,var(--chat-editor-accent-color,#4a9eff) 18%,transparent);color:var(--agent-blue-300,#93c5fd)}
#qtc-window .qtc-q-other{width:100%;margin-top:7px;height:35px;padding:0 11px;border-radius:8px;border:1px solid var(--border);background:var(--secondary);color:var(--foreground);font:400 13px var(--font-sans,system-ui,sans-serif);outline:none}
#qtc-window .qtc-q-other:focus{border-color:var(--chat-editor-accent-color,#4a9eff)}
#qtc-window .qtc-q-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:10px}
#qtc-window .qtc-q-hints{font-size:11.5px;color:var(--muted-foreground)}
#qtc-window .qtc-btn-primary:disabled,#qtc-window .qtc-btn-secondary:disabled{opacity:.45;cursor:not-allowed}

#qtc-window .qtc-editor-shell{position:relative;width:100%;margin:0 0 14px}
#qtc-window .qtc-composer{position:relative;z-index:2;display:flex;flex-direction:column;min-height:var(--chat-editor-min-height,116px);padding:12px;border:1.5px solid var(--agent-gray-200,var(--border));border-radius:12px;background:var(--chat-editor-bg-primary,#262629);transition:border-color .15s ease,box-shadow .15s ease}
#qtc-window .qtc-composer:focus-within{border-color:var(--chat-editor-accent-color,#4a9eff)}
#qtc-window .qtc-composer.qtc-drag{border-color:var(--chat-editor-accent-color,#4a9eff);border-style:dashed;box-shadow:0 0 0 3px color-mix(in srgb,var(--chat-editor-accent-color,#4a9eff) 20%,transparent)}

#qtc-window .qtc-attach-row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
#qtc-window .qtc-attach-row:empty{display:none}
#qtc-window .qtc-att-img{position:relative;width:58px;height:58px;border-radius:8px;overflow:hidden;border:1px solid var(--border);background:var(--secondary);flex-shrink:0}
#qtc-window .qtc-att-img img{width:100%;height:100%;object-fit:cover;display:block;cursor:pointer}
#qtc-window .qtc-att-file{position:relative;display:inline-flex;align-items:center;gap:6px;max-width:220px;height:32px;padding:0 26px 0 9px;border-radius:8px;border:1px solid var(--border);background:var(--secondary);color:var(--foreground);font-size:12px}
#qtc-window .qtc-att-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#qtc-window .qtc-att-rm{position:absolute;top:2px;right:2px;width:18px;height:18px;border:none;border-radius:999px;background:rgba(0,0,0,.72);color:#fff;font-size:12px;line-height:1;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
#qtc-window .qtc-att-file .qtc-att-rm{top:50%;right:5px;transform:translateY(-50%);background:transparent;color:var(--muted-foreground)}
#qtc-window .qtc-att-file .qtc-att-rm:hover{color:var(--foreground);background:var(--accent)}

#qtc-window .qtc-input{width:100%;min-height:44px;max-height:240px;border:none;outline:none;resize:none;background:transparent;color:var(--chat-editor-text-primary,var(--foreground));font:400 14px/1.6 var(--font-sans,system-ui,sans-serif);padding:4px 2px}
#qtc-window .qtc-input::placeholder{color:var(--chat-editor-text-dimmed,var(--muted-foreground))}

#qtc-window .qtc-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-top:4px;min-width:0}
#qtc-window .qtc-toolbar-left{display:flex;align-items:center;gap:4px;margin-inline-start:-5px;min-width:0;flex-wrap:wrap;overflow:visible}
#qtc-window .qtc-tool-btn{position:relative;display:inline-flex;align-items:center;gap:5px;height:28px;padding:0 8px;border:none;border-radius:6px;background:transparent;color:var(--agent-gray-500,var(--muted-foreground));font:400 13px/1 var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;max-width:100%;flex-shrink:0;transition:background .12s,color .12s}
#qtc-window .qtc-model-btn{flex:0 1 auto;min-width:0}
#qtc-window .qtc-tool-btn:hover:not(:disabled){background:var(--chat-editor-bg-tertiary,var(--accent));color:var(--chat-editor-text-primary,var(--foreground))}
#qtc-window .qtc-tool-btn:disabled{opacity:.48;cursor:not-allowed}
#qtc-window .qtc-tool-btn[data-open="true"]{background:var(--chat-editor-bg-tertiary,var(--accent));color:var(--chat-editor-text-primary,var(--foreground))}
#qtc-window .qtc-tool-btn[data-danger="true"]{color:var(--destructive)}
#qtc-window .qtc-tool-btn .qtc-trunc{min-width:0;overflow:hidden;text-overflow:ellipsis;max-width:340px}
#qtc-window .qtc-mode-icon{display:block;width:16px;height:16px;flex:0 0 auto;background:currentColor;-webkit-mask-position:center;-webkit-mask-size:contain;-webkit-mask-repeat:no-repeat;mask-position:center;mask-size:contain;mask-repeat:no-repeat}
#qtc-window .qtc-mode-btn{width:28px;padding:0;justify-content:center}
#qtc-window .qtc-mode-btn .qtc-mode-icon{width:15px;height:15px}
#qtc-window .qtc-plan-chip{background:color-mix(in srgb,var(--foreground) 10%,transparent);color:var(--foreground);padding:0 8px;gap:5px}
#qtc-window .qtc-plan-chip[hidden]{display:none}
#qtc-window .qtc-plan-chip:hover{background:color-mix(in srgb,var(--foreground) 16%,transparent);color:var(--foreground)}
#qtc-window .qtc-plan-chip .qtc-plan-x{display:none;font-size:13px;line-height:1}
#qtc-window .qtc-plan-chip:hover .qtc-plan-ic{display:none}
#qtc-window .qtc-plan-chip:hover .qtc-plan-x{display:inline-flex}

#qtc-window .qtc-send-wrap{display:inline-flex;align-items:center;gap:6px;flex-shrink:0}
#qtc-window .qtc-send{flex-shrink:0;width:28px;height:28px;border-radius:8px;border:none;display:inline-flex;align-items:center;justify-content:center;padding:0;cursor:pointer;background:var(--agent-gray-800,#3b3f49);color:#fafafa;transition:background .15s,opacity .15s,transform .1s}
#qtc-window .qtc-send:disabled{background:var(--agent-gray-200,#2a2d34);color:var(--muted-foreground);cursor:not-allowed;opacity:.7}
#qtc-window .qtc-send:not(:disabled):hover{filter:brightness(1.12)}
#qtc-window .qtc-stop{flex-shrink:0;width:28px;height:28px;border-radius:8px;border:none;display:inline-flex;align-items:center;justify-content:center;padding:0;cursor:pointer;background:var(--destructive,#ef4444);color:#fff;transition:filter .15s}
#qtc-window .qtc-stop:hover{filter:brightness(1.12)}
#qtc-window .qtc-send.qtc-send-stop{background:var(--agent-gray-800,#3b3f49);color:#fafafa}
#qtc-window .qtc-send.qtc-send-armed{border-radius:50%;background:var(--error-color,#e06c75);color:#fff;font:600 11px/1 var(--font-sans,system-ui,sans-serif);letter-spacing:.02em;animation:qtcArmedPulse 1s ease-in-out infinite}
@keyframes qtcArmedPulse{0%,100%{opacity:1}50%{opacity:.62}}
#qtc-window .qtc-stream-bar{display:flex;align-items:center;gap:6px;padding:0 6px 6px;font:400 13px/1.3 var(--font-sans,system-ui,sans-serif);color:var(--muted-foreground);min-height:24px}
#qtc-window .qtc-stream-bar[hidden]{display:none}
#qtc-window .qtc-stream-spin{display:inline-block;width:12px;text-align:center;color:var(--foreground);font-family:var(--font-mono,monospace)}
#qtc-window .qtc-stream-meta{color:var(--foreground)}
#qtc-window .qtc-cancel-hint{appearance:none;background:none;border:none;padding:0;font:inherit;color:var(--muted-foreground);cursor:pointer}
#qtc-window .qtc-cancel-hint:hover{color:var(--foreground);text-decoration:underline}
#qtc-window .qtc-cancel-hint[data-armed="true"]{color:var(--error-color,#e06c75);font-weight:500}
#qtc-window .qtc-queue{position:relative;z-index:1;display:flex;flex-direction:column;gap:6px;width:calc(100% - 24px);margin:0 auto -8px;padding:10px 12px 14px;border:1px solid var(--border);border-radius:12px 12px 0 0;background:var(--background);color:var(--foreground);font:400 13.5px/20px var(--font-sans,system-ui,sans-serif)}
#qtc-window .qtc-queue[hidden]{display:none}
#qtc-window .qtc-q-row{display:flex;align-items:center;gap:6px;min-width:0;min-height:26px}
#qtc-window .qtc-q-icon{display:inline-flex;width:18px;height:18px;align-items:center;justify-content:center;flex-shrink:0;color:var(--muted-foreground)}
#qtc-window .qtc-q-text{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--foreground)}
#qtc-window .qtc-q-media{display:inline-flex;align-items:center;gap:4px;flex-shrink:0}
#qtc-window .qtc-q-img{width:18px;height:18px;object-fit:cover;border-radius:4px;border:1px solid var(--border);cursor:pointer}
#qtc-window .qtc-q-file{display:inline-flex;align-items:center;gap:3px;max-width:110px;height:20px;padding:0 5px;border:1px solid var(--border);border-radius:4px;background:var(--secondary);color:var(--foreground);font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#qtc-window .qtc-q-state{flex-shrink:0;color:var(--muted-foreground);font-size:12px;margin-left:4px;white-space:nowrap}
#qtc-window .qtc-q-actions{display:inline-flex;align-items:center;gap:2px;flex-shrink:0;margin-left:4px}
#qtc-window .qtc-q-act{display:inline-flex;align-items:center;gap:4px;height:24px;padding:0 7px;border:none;border-radius:6px;background:transparent;color:var(--muted-foreground);font:500 12px/1 var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;transition:background .12s,color .12s}
#qtc-window .qtc-q-act:hover{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-q-act.qtc-q-icon-only{width:24px;padding:0;justify-content:center}
#qtc-window .qtc-q-hint{font-size:12px;color:var(--muted-foreground);padding-top:2px}

#qtc-window .qtc-context-row{position:relative;z-index:1;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:nowrap;margin-top:-12px;padding:18px 4px 6px;border:1px solid color-mix(in srgb,var(--agent-gray-200,var(--border)) 70%,transparent);border-top:none;border-radius:0 0 12px 12px;background:color-mix(in srgb,var(--muted) 75%,transparent)}
#qtc-window .qtc-context-left,#qtc-window .qtc-context-right{display:flex;align-items:center;gap:6px;min-width:0;flex-wrap:nowrap}
#qtc-window .qtc-context-right{overflow:hidden}
#qtc-window .qtc-seg{display:inline-flex;align-items:center;height:28px;padding:2px;border-radius:7px;background:color-mix(in srgb,var(--background) 65%,transparent);border:1px solid var(--border);flex-shrink:0}
#qtc-window .qtc-seg button{border:none;background:transparent;color:var(--muted-foreground);font:500 12px/22px var(--font-sans,system-ui,sans-serif);height:22px;padding:0 9px;border-radius:5px;cursor:pointer;white-space:nowrap;transition:background .12s,color .12s}
#qtc-window .qtc-seg button[aria-pressed="true"]{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-seg button:disabled{opacity:.55;cursor:default}
#qtc-window .qtc-meta-note{font-size:12px;color:var(--muted-foreground);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}

#qtc-window .qtc-popover{position:fixed;z-index:9999;min-width:250px;max-width:min(368px,calc(100vw - 16px));max-height:min(420px,calc(100vh - 80px));overflow-y:auto;padding:6px;border-radius:12px;border:1px solid var(--border);background:var(--popover,#18181b);color:var(--popover-foreground,var(--foreground));box-shadow:0 12px 34px rgba(0,0,0,.52);display:flex;flex-direction:column;gap:2px}
#qtc-window .qtc-pop-section{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--muted-foreground);padding:7px 9px 4px}
#qtc-window .qtc-pop-section-meta{font-weight:500;text-transform:none;letter-spacing:0;color:var(--muted-foreground)}
#qtc-window .qtc-pop-note{font-size:11.5px;line-height:1.4;color:var(--muted-foreground);padding:4px 9px 5px}
#qtc-window .qtc-pop-sep{height:1px;background:var(--border);margin:4px 4px}
#qtc-window .qtc-pop-item{display:grid;grid-template-columns:22px minmax(0,1fr) 18px;gap:10px;align-items:center;width:100%;text-align:left;padding:7px 9px;border:none;border-radius:8px;background:transparent;color:var(--foreground);cursor:pointer;font:400 13px/1.35 var(--font-sans,system-ui,sans-serif);transition:background .1s}
#qtc-window .qtc-pop-item.qtc-compact{grid-template-columns:minmax(0,1fr) 18px;padding:6px 10px}
#qtc-window .qtc-pop-item:hover{background:color-mix(in oklab,var(--accent),var(--foreground) 5%)}
#qtc-window .qtc-pop-item[data-active="true"]{background:color-mix(in oklab,var(--accent),var(--foreground) 7%);font-weight:500}
#qtc-window .qtc-pop-item[data-danger="true"] .qtc-pop-icon,#qtc-window .qtc-pop-item[data-danger="true"] .qtc-pop-label,#qtc-window .qtc-pop-item[data-danger="true"] .qtc-pop-desc{color:var(--destructive)}
#qtc-window .qtc-pop-icon{display:inline-flex;align-items:center;justify-content:center;color:var(--secondary-foreground)}
#qtc-window .qtc-pop-body{display:flex;flex-direction:column;gap:2px;min-width:0}
#qtc-window .qtc-pop-label{font-size:13px;font-weight:550;line-height:18px;overflow-wrap:anywhere}
#qtc-window .qtc-pop-desc{font-size:12px;line-height:16px;color:var(--muted-foreground);overflow-wrap:anywhere}
#qtc-window .qtc-pop-check{display:inline-flex;align-items:center;justify-content:center;color:var(--foreground)}
#qtc-window .qtc-switch-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:6px 10px;border-radius:8px;font-size:13px;color:var(--foreground)}
#qtc-window .qtc-switch{position:relative;width:34px;height:19px;border-radius:999px;border:1px solid var(--border);background:var(--secondary);cursor:pointer;padding:0;transition:background .15s,border-color .15s;flex-shrink:0}
#qtc-window .qtc-switch[aria-checked="true"]{background:var(--chat-editor-accent-color,#4a9eff);border-color:transparent}
#qtc-window .qtc-switch::after{content:"";position:absolute;top:2px;left:2px;width:13px;height:13px;border-radius:999px;background:#fff;transition:transform .15s ease}
#qtc-window .qtc-switch[aria-checked="true"]::after{transform:translateX(15px)}
#qtc-window .qtc-pop-item:disabled{opacity:.42;cursor:not-allowed}
#qtc-window .qtc-ws-path-row{display:flex;align-items:center;gap:6px;padding:6px 6px 4px}
#qtc-window .qtc-ws-path-in{flex:1 1 auto;min-width:0;height:30px;padding:0 9px;border-radius:7px;border:1px solid var(--border);background:var(--secondary);color:var(--foreground);font:400 12.5px var(--font-mono,ui-monospace,Consolas,monospace);outline:none}
#qtc-window .qtc-ws-path-in:focus{border-color:var(--chat-editor-accent-color,#4a9eff)}
#qtc-window .qtc-ws-path-go{height:30px;padding:0 10px;border-radius:7px;border:1px solid var(--border);background:var(--accent);color:var(--foreground);font:500 12px var(--font-sans,system-ui,sans-serif);cursor:pointer;flex-shrink:0}
#qtc-window .qtc-ws-path-go:hover{filter:brightness(1.12)}

#qtc-window .qtc-msg-user{display:flex;flex-direction:column;align-items:flex-end;gap:6px}
#qtc-window .qtc-user-bubble{max-width:85%;padding:10px 15px;border-radius:16px;background:var(--secondary);color:var(--foreground);white-space:pre-wrap;word-break:break-word;line-height:1.55;user-select:text}
#qtc-window .qtc-user-media{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px;max-width:85%}
#qtc-window .qtc-user-img{max-width:220px;max-height:180px;border-radius:10px;border:1px solid var(--border);object-fit:cover;cursor:pointer;display:block}
#qtc-window .qtc-user-file{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:7px;font-size:12px;background:var(--muted);border:1px solid var(--border);color:var(--muted-foreground)}

#qtc-window .qtc-turn{display:flex;flex-direction:column;gap:10px;min-width:0}
#qtc-window .qtc-think{display:flex;flex-direction:column;gap:4px}
#qtc-window .qtc-think-hdr{display:inline-flex;align-items:center;gap:7px;width:fit-content;padding:3px 6px 3px 0;border:none;background:transparent;color:var(--muted-foreground);font:400 13.5px/1.4 var(--font-sans,system-ui,sans-serif);cursor:pointer;transition:color .12s}
#qtc-window .qtc-think-hdr:hover{color:var(--foreground)}
#qtc-window .qtc-think-active{background:linear-gradient(90deg,var(--muted-foreground) 0%,var(--foreground) 50%,var(--muted-foreground) 100%);background-size:200% 100%;-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;animation:qtc-shimmer 1.8s linear infinite}
@keyframes qtc-shimmer{0%{background-position:200% 0}100%{background-position:-200% 0}}
#qtc-window .qtc-think-body{margin-left:8px;padding:4px 0 4px 14px;border-left:2px solid var(--border);color:var(--muted-foreground);font-size:13px;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere;max-height:36vh;overflow-y:auto;user-select:text}
#qtc-window .qtc-think-chev{display:inline-flex;transition:transform .15s ease}
#qtc-window .qtc-think[data-open="true"] .qtc-think-chev{transform:rotate(90deg)}

#qtc-window .qtc-tool{border:1px solid var(--border);border-radius:10px;background:color-mix(in srgb,var(--card,#18181b) 72%,transparent);overflow:hidden}
#qtc-window .qtc-tool-hdr{display:flex;align-items:center;gap:8px;width:100%;padding:8px 12px;border:none;background:transparent;color:var(--foreground);font:500 13px/1.35 var(--font-sans,system-ui,sans-serif);cursor:pointer;text-align:left}
#qtc-window .qtc-tool-hdr:hover{background:color-mix(in srgb,var(--accent) 55%,transparent)}
#qtc-window .qtc-tool-icon{display:inline-flex;align-items:center;justify-content:center;color:var(--muted-foreground);flex-shrink:0}
#qtc-window .qtc-tool-title{font-weight:550;white-space:nowrap;flex-shrink:0}
#qtc-window .qtc-tool-sub{color:var(--muted-foreground);font-weight:400;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1 1 auto;min-width:0;font-family:var(--font-mono,ui-monospace,Consolas,monospace);font-size:12px}
#qtc-window .qtc-tool-status{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:500;white-space:nowrap;flex-shrink:0;color:var(--muted-foreground)}
#qtc-window .qtc-dot{width:7px;height:7px;border-radius:999px;background:var(--chat-editor-accent-color,#4a9eff);animation:qtc-pulse 1.2s ease-in-out infinite}
@keyframes qtc-pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.4;transform:scale(.85)}}
#qtc-window .qtc-tool-status[data-state="awaiting"]{color:#f59e0b}
#qtc-window .qtc-tool-status[data-state="awaiting"] .qtc-dot{background:#f59e0b}
#qtc-window .qtc-tool-status[data-state="preparing"]{color:var(--agent-blue-300,#93c5fd)}
#qtc-window .qtc-tool-status[data-state="preparing"] .qtc-dot{background:var(--agent-blue-300,#93c5fd)}
#qtc-window .qtc-tool-status[data-state="done"]{color:#4ade80}
#qtc-window .qtc-tool-status[data-state="error"],#qtc-window .qtc-tool-status[data-state="rejected"],#qtc-window .qtc-tool-status[data-state="stopped"]{color:var(--destructive)}
#qtc-window .qtc-tool-stop{display:inline-flex;align-items:center;gap:4px;height:22px;padding:0 8px;margin-left:4px;border-radius:6px;border:1px solid color-mix(in srgb,var(--destructive,#ef4444) 48%,transparent);background:color-mix(in srgb,var(--destructive,#ef4444) 14%,transparent);color:var(--destructive,#ef4444);font:500 11.5px/1 var(--font-sans,system-ui,sans-serif);cursor:pointer;flex-shrink:0}
#qtc-window .qtc-tool-stop:hover{background:var(--destructive,#ef4444);color:#fff}
#qtc-window .qtc-tool-stop[hidden]{display:none}
#qtc-window .qtc-bg-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:7px 12px;margin-bottom:8px;border-radius:10px;border:1px solid color-mix(in srgb,#f59e0b 45%,var(--border));background:color-mix(in srgb,#f59e0b 10%,var(--background));font-size:12.5px;color:var(--foreground)}
#qtc-window .qtc-bg-bar[hidden]{display:none}
#qtc-window .qtc-bg-info{display:flex;align-items:center;gap:7px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#qtc-window .qtc-bg-kill{display:inline-flex;align-items:center;gap:5px;height:26px;padding:0 10px;border-radius:7px;border:1px solid color-mix(in srgb,var(--destructive,#ef4444) 55%,transparent);background:color-mix(in srgb,var(--destructive,#ef4444) 16%,transparent);color:var(--destructive,#ef4444);font:550 12px/1 var(--font-sans,system-ui,sans-serif);cursor:pointer;flex-shrink:0}
#qtc-window .qtc-bg-kill:hover{background:var(--destructive,#ef4444);color:#fff}
#qtc-window .qtc-compaction{display:inline-flex;align-items:center;gap:8px;width:fit-content;padding:5px 11px;border-radius:8px;border:1px solid var(--border);background:color-mix(in srgb,var(--secondary) 75%,transparent);color:var(--muted-foreground);font-size:12.5px}
#qtc-window .qtc-tool-detail{border-top:1px solid var(--border);padding:10px 12px;display:flex;flex-direction:column;gap:8px;background:color-mix(in srgb,var(--background) 60%,transparent)}
#qtc-window .qtc-tool-detail-lbl{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--muted-foreground)}
#qtc-window .qtc-tool-pre{margin:0;padding:8px 10px;border-radius:7px;background:var(--secondary);font-family:var(--font-mono,ui-monospace,Consolas,monospace);font-size:12px;line-height:1.45;max-height:24vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;color:var(--foreground)}

#qtc-window .qtc-answer{color:var(--foreground);line-height:1.68;font-size:14.5px;user-select:text;min-width:0;overflow-wrap:anywhere}
#qtc-window .qtc-answer p{margin:0 0 10px}
#qtc-window .qtc-answer p:last-child{margin-bottom:0}
#qtc-window .qtc-answer :is(ul,ol){margin:6px 0 10px;padding-left:22px}
#qtc-window .qtc-answer ul{list-style:disc}
#qtc-window .qtc-answer ol{list-style:decimal}
#qtc-window .qtc-answer li{margin:3px 0}
#qtc-window .qtc-answer :is(h1,h2,h3,h4){font-weight:620;margin:14px 0 6px;line-height:1.35}
#qtc-window .qtc-answer h1{font-size:1.3em}
#qtc-window .qtc-answer h2{font-size:1.18em}
#qtc-window .qtc-answer h3{font-size:1.06em}
#qtc-window .qtc-answer code{font-family:var(--font-mono,ui-monospace,Consolas,monospace);font-size:.88em;padding:1.5px 5px;border-radius:5px;background:var(--secondary)}
#qtc-window .qtc-answer pre{position:relative;margin:10px 0;padding:12px 14px;border-radius:10px;border:1px solid var(--border);background:var(--card,#16161a);overflow:auto}
#qtc-window .qtc-answer pre code{background:transparent;padding:0;font-size:12.5px;line-height:1.55}
#qtc-window .qtc-answer blockquote{margin:8px 0;padding:2px 0 2px 12px;border-left:3px solid var(--border);color:var(--muted-foreground)}
#qtc-window .qtc-answer table{display:block;overflow-x:auto;border-collapse:collapse;margin:10px 0;font-size:13px}
#qtc-window .qtc-answer :is(th,td){padding:6px 10px;border:1px solid var(--border);text-align:left}
#qtc-window .qtc-answer th{background:var(--secondary);font-weight:600}
#qtc-window .qtc-answer a{color:var(--agent-blue-400,#8aa0ff);text-decoration:underline}

#qtc-window .qtc-turn-foot{display:flex;align-items:center;gap:10px;font-size:12px;color:var(--muted-foreground);opacity:.78;padding-top:2px}
#qtc-window .qtc-copy-btn{display:inline-flex;align-items:center;gap:4px;border:none;background:transparent;color:inherit;font:inherit;padding:2px 6px;border-radius:5px;cursor:pointer}
#qtc-window .qtc-copy-btn:hover{background:var(--accent);color:var(--foreground)}
#qtc-window .qtc-err-banner{padding:10px 14px;border-radius:10px;border:1px solid color-mix(in srgb,var(--destructive) 50%,transparent);background:color-mix(in srgb,var(--destructive) 12%,transparent);color:var(--destructive);font-size:13px}
#qtc-window .qtc-toast{position:absolute;bottom:14px;right:20px;z-index:50;padding:7px 12px;border-radius:8px;border:1px solid var(--border);background:var(--popover,#18181b);color:var(--foreground);font-size:12.5px;box-shadow:0 8px 24px rgba(0,0,0,.4)}
#qtc-window .qtc-lightbox{position:fixed;inset:0;z-index:10000;background:rgba(0,0,0,.82);display:flex;align-items:center;justify-content:center;padding:24px;cursor:zoom-out}
#qtc-window .qtc-lightbox img{max-width:92vw;max-height:90vh;border-radius:10px;box-shadow:0 16px 48px rgba(0,0,0,.6)}
 `);
 document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];

 // Helper DOM factory & SVG builder
 const el = (tag, parent, cls = '', text = '') => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  if (parent) parent.append(n);
  return n;
 };
 const svg = (html, w = 16, h = 16, vb = '0 0 24 24') => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('width', String(w));
  s.setAttribute('height', String(h));
  s.setAttribute('viewBox', vb);
  s.setAttribute('fill', 'none');
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = html;
  return s;
 };

 const ICONS = {
  tempChat: () => svg('<path d="M4 7a9 9 0 0 1 5-4M13 3a9 9 0 0 1 6 3M21 10a9 9 0 0 1-1 6M17 19a9 9 0 0 1-9 1L3 21l1-5M3 13v-2M12 8v4l3 2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>', 16, 16),
  plus: () => svg('<path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>', 16, 16),
  chevronDown: () => svg('<path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>', 13, 13),
  chevronRight: () => svg('<path d="M9 6l6 6-6 6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>', 13, 13),
  check: () => svg('<path d="M5 12.5l4.2 4.2L19 7" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>', 15, 15),
  cube: () => svg('<path d="M12 2.8 20 7.4v9.2l-8 4.6-8-4.6V7.4L12 2.8Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 12v9.2M12 12 20 7.4M12 12 4 7.4" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>', 15, 15),
  upArrow: () => svg('<path d="M12 19V5M6.5 10.5 12 5l5.5 5.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>', 15, 15),
  stop: () => svg('<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/>', 14, 14),
  bulb: () => svg('<path d="M7.2 15.2h4" stroke="currentColor" stroke-width="1.45" stroke-linecap="round"/><path d="M6.5 13.1h5.4" stroke="currentColor" stroke-width="1.45" stroke-linecap="round"/><path d="M9.1 2.8c-3 0-5.1 2.3-5.1 5 0 1.7.8 3.1 2.1 4 .5.4.8.8.8 1.4h4.5c0-.6.3-1 .8-1.4 1.3-.9 2.1-2.3 2.1-4 0-.8-.2-1.6-.6-2.3" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/><path d="M13.2 1.8 14 3.6l1.8.8-1.8.8-.8 1.8-.8-1.8-1.8-.8 1.8-.8.8-1.8Z" fill="currentColor"/>', 16, 16, '0 0 18 18'),
  sparkle: () => svg('<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>', 14, 14),
  globe: () => svg('<circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.6"/><path d="M3.6 9h16.8M3.6 15h16.8M12 3c2.5 2.7 3.8 5.8 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.8-3.8-9s1.3-6.3 3.8-9Z" stroke="currentColor" stroke-width="1.4"/>', 15, 15),
  terminal: () => svg('<rect x="3" y="4" width="18" height="16" rx="3" stroke="currentColor" stroke-width="1.6"/><path d="M7.5 9.5 10.5 12l-3 2.5M12.5 14.5h4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>', 15, 15),
  edit: () => svg('<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>', 15, 15),
  file: () => svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M14 3v5h5" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>', 14, 14),
  search: () => svg('<circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="1.6"/><path d="m20 20-3.5-3.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>', 15, 15),
  copy: () => svg('<rect x="9" y="9" width="11" height="11" rx="2" stroke="currentColor" stroke-width="1.6"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" stroke="currentColor" stroke-width="1.6"/>', 13, 13),
  folder: () => svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>', 14, 14),
  folderOpen: () => svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H5.5a1.5 1.5 0 0 0-1.45 1.12L3 15V7Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M3.4 17.6A1.5 1.5 0 0 0 4.86 19h13.5a1.5 1.5 0 0 0 1.46-1.15l1.18-5A1.2 1.2 0 0 0 19.83 11H5.6a1.5 1.5 0 0 0-1.46 1.15l-.74 5.45Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>', 15, 15),
  queued: () => svg('<path d="M5 5v6a3 3 0 0 0 3 3h11M15 10l4 4-4 4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>', 14, 14),
  sendNow: () => svg('<path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>', 13, 13),
  trash: () => svg('<path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6 7l1 13a1.5 1.5 0 0 0 1.5 1.4h7A1.5 1.5 0 0 0 17 20l1-13" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>', 14, 14),
 };

 // Use Qwen Code's exact built-in mode icons (exported dynamically via VEIL_MODE_ICONS)
 const MODE_MASK_URLS = (typeof VEIL_MODE_ICONS === 'object' && VEIL_MODE_ICONS) ? VEIL_MODE_ICONS : {};
 const makeModeIcon = (mode) => {
  const url = MODE_MASK_URLS[mode];
  if (typeof url === 'string' && url) {
   const sp = document.createElement('span');
   sp.className = 'qtc-mode-icon';
   sp.style.webkitMaskImage = `url("${url}")`;
   sp.style.maskImage = `url("${url}")`;
   return sp;
  }
  return mode === 'auto-edit' ? ICONS.edit() : ICONS.terminal();
 };

 const EXEC_MODES = [
  { id: 'default', short: 'Ask Approval', label: 'Ask Approval (default)', desc: 'Ask before running commands, editing files, or accessing external resources', danger: false },
  { id: 'auto-edit', short: 'Auto Edit', label: 'Auto Edit (auto-edit)', desc: 'Automatically approve file edits and ask before command execution or other sensitive actions', danger: false },
  { id: 'auto', short: 'Classifier Approval', label: 'Classifier Approval (auto)', desc: 'Evaluate tool risk automatically, run safe actions, and confirm risky ones', danger: false },
  { id: 'yolo', short: 'Full Access', label: 'Full Access (yolo)', desc: 'Automatically approve all tool calls in trusted contexts', danger: true },
 ];
 const PLAN_MODE_META = { id: 'plan', short: 'Plan', label: 'Plan (plan)', desc: 'Analyze only, do not modify files or execute commands', danger: false };
 const APPROVAL_MODES = [...EXEC_MODES, PLAN_MODE_META];
 const EFFORT_MODES = [
  { id: 'low', label: 'Low' },
  { id: 'high', label: 'High' },
  { id: 'xhigh', label: 'Extra High' },
 ];

 const state = {
  sessionId: (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : ('qtc-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)),
  personalized: false,
  approval: 'default',
  execApproval: 'default',
  userSetApproval: false,
  model: '',
  userSetModel: false,
  effort: 'xhigh',
  lastOnEffort: 'xhigh',
  userSetEffort: false,
  skill: '',
  workspaceCwd: '',
  workspaceName: '',
  workspaces: [],
  models: [],
  skills: [],
  attachments: [],
  history: [],
  queue: [],
  running: false,
  statusHint: '',
  backgroundTasks: [],
  cancelArmed: false,
  clearArmed: false,
  stoppedExplicitly: false,
  abortController: null,
  notesCount: 0,
  lastUsage: null,
 };

 const roots = [];
 let activePopover = null;
 let activeApproval = null;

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

 const closePopover = () => {
  if (!activePopover) return;
  activePopover.el.remove();
  if (activePopover.trigger) activePopover.trigger.removeAttribute('data-open');
  document.removeEventListener('mousedown', activePopover.onDocDown, true);
  document.removeEventListener('keydown', activePopover.onKey, true);
  activePopover = null;
 };

 const openPopover = (trigger, buildFn) => {
  if (activePopover && activePopover.trigger === trigger) {
   closePopover();
   return;
  }
  closePopover();
  const pop = el('div', d, 'qtc-popover');
  buildFn(pop);
  trigger.setAttribute('data-open', 'true');
  const rect = trigger.getBoundingClientRect();
  pop.style.visibility = 'hidden';
  const pw = pop.offsetWidth, ph = pop.offsetHeight;
  let left = Math.max(8, Math.min(rect.left, window.innerWidth - pw - 8));
  let top = rect.top - ph - 8;
  if (top < 8) top = Math.min(window.innerHeight - ph - 8, rect.bottom + 8);
  pop.style.left = left + 'px';
  pop.style.top = top + 'px';
  pop.style.visibility = 'visible';

  const onDocDown = (ev) => {
   if (pop.contains(ev.target) || trigger.contains(ev.target)) return;
   closePopover();
  };
  const onKey = (ev) => {
   if (ev.key === 'Escape') { ev.stopPropagation(); closePopover(); trigger.focus(); }
  };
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
  toastTimer = setTimeout(() => t.remove(), 2600);
 };

 // Top minimal header
 const head = el('div', d, 'qtc-head');
 const headLeft = el('div', head, 'qtc-head-left');
 headLeft.append(ICONS.tempChat());
 el('span', headLeft, 'qtc-head-title', 'Temporary chat');
 const memPill = el('span', headLeft, 'qtc-pill', 'Unpersonalized');
 const headRight = el('div', head, 'qtc-head-actions');
 const saveBtn=el('button',headRight,'qtc-ghost-btn','Save to normal chat');
 saveBtn.type='button';
 saveBtn.hidden=true;
 saveBtn.style.color='var(--foreground)';
 saveBtn.title='Choose a title and workspace before saving to normal history';
 const saveTurns=[];
 let saving=false;
 const syncSave=()=>{
  saveBtn.hidden=!saveTurns.length;
  saveBtn.disabled=saving||state.running||!!state.queue.length;
 };
 saveBtn.onclick=async(ev)=>{
  if(!ev.isTrusted||saving||state.running||state.queue.length||!saveTurns.length)return;
  if(input.value.trim()||state.attachments.length){showToast('Send or remove your draft before saving.');return;}
  saving=true;syncSave();
  const overlay=el('dialog',d,'');
  overlay.style.cssText='border:1px solid #45454b;color:#fff;background:#212124;border-radius:14px;padding:22px;font:14px system-ui';
  overlay.textContent='Waiting for your Windows save confirmation…';
  overlay.oncancel=e=>e.preventDefault();
  try{
   overlay.showModal();
   const r=await apiPost({saveTemporary:true,sessionId:state.sessionId,workspaceCwd:state.workspaceCwd,turns:saveTurns});
   const info=await r.json().catch(()=>({}));
   if(!r.ok)throw Error(info.error||(r.status===413?'Chat too large to save. The temporary chat is still open.':'Could not save this chat.'));
   if(info.cancelled)return;
   if(!info.saved)throw Error('Save not confirmed.');
   overlay.close();close();
   try{if(info.workspaceCwd&&window.__qtcOpenSaved){await window.__qtcOpenSaved(info.id,info.workspaceCwd,info.noProject);return}}catch{}
   const note=el('div',document.body,'','Saved to normal chat. Open it from the sidebar.');
   note.setAttribute('role','status');
   note.style.cssText='position:fixed;bottom:30px;left:50%;transform:translateX(-50%);z-index:2147483646;border-radius:14px;background:#29292e;color:white;padding:13px 20px;box-shadow:0 4px 24px #0005;font:14px system-ui';
   setTimeout(()=>note.remove(),5500);
  }catch(e){showToast(e.message||'Save failed. Your temporary chat remains open.')}
  finally{overlay.remove();saving=false;syncSave()}
 };

 const newBtn = el('button', headRight, 'qtc-ghost-btn', 'Clear');
 newBtn.type = 'button';
 newBtn.hidden = true;
 const endBtn = el('button', headRight, 'qtc-ghost-btn', 'End & clear');
 endBtn.type = 'button';

 // Main body
 const main = el('div', d, 'qtc-main');
 const scroll = el('div', main, 'qtc-scroll');
 const thread = el('div', scroll, 'qtc-thread');
 thread.setAttribute('role', 'log');

 // Welcome screen (exact Qwen Code match)
 const welcome = el('div', thread, 'qtc-welcome');
 const welcomeRow = el('div', welcome, 'qtc-welcome-row');
 el('span', welcomeRow, '', 'Welcome to');
 el('span', welcomeRow, 'qtc-welcome-brand', 'Qwen Code');
 el('div', welcome, 'qtc-welcome-sub', 'What would you like to do?');

 // Footer & Composer
 const footer = el('div', main, 'qtc-footer');
 const approvalDock = el('div', footer, 'qtc-approval-dock');
 const bgBar = el('div', footer, 'qtc-bg-bar');
 bgBar.hidden = true;
 const bgInfo = el('span', bgBar, 'qtc-bg-info');
 const bgKillBtn = el('button', bgBar, 'qtc-bg-kill', 'Terminate');
 bgKillBtn.type = 'button';
 const renderBgBar = () => {
  const list = Array.isArray(state.backgroundTasks) ? state.backgroundTasks : [];
  if (!list.length) {
   bgBar.hidden = true;
   return;
  }
  bgBar.hidden = false;
  const first = list[0]?.name || 'Background command';
  const label = list.length === 1
   ? `Running in background: ${first}`
   : `${list.length} background commands running (${first}…)`;
  bgInfo.replaceChildren(el('span', null, 'qtc-dot'), el('span', null, '', label));
 };
 bgKillBtn.onclick = async () => {
  bgKillBtn.disabled = true;
  try {
   await apiPost({ sessionId: state.sessionId, killTasks: true });
   state.backgroundTasks = [];
   renderBgBar();
   showToast('Terminated running background command(s).');
  } catch {
   showToast('Could not terminate background command.');
  } finally {
   bgKillBtn.disabled = false;
  }
 };
 const streamBar = el('div', footer, 'qtc-stream-bar');
 streamBar.hidden = true;
 const streamSpin = el('span', streamBar, 'qtc-stream-spin', '⠋');
 const streamMeta = el('span', streamBar, 'qtc-stream-meta', '0s');
 el('span', streamBar, '', '·');
 const streamCancelBtn = el('button', streamBar, 'qtc-cancel-hint', 'esc to cancel');
 streamCancelBtn.type = 'button';

 const editorShell = el('div', footer, 'qtc-editor-shell');
 const queueDock = el('div', editorShell, 'qtc-queue');
 queueDock.hidden = true;
 const composer = el('div', editorShell, 'qtc-composer');
 const attachRow = el('div', composer, 'qtc-attach-row');

 const input = el('textarea', composer, 'qtc-input');
 input.rows = 1;
 input.autocomplete = 'off';
 input.spellcheck = false;
 input.placeholder = 'Type a message, paste a picture, or attach a file';
 input.setAttribute('aria-label', 'Temporary message');

 const autoResize = () => {
  input.style.height = 'auto';
  input.style.height = Math.min(240, Math.max(44, input.scrollHeight)) + 'px';
  updateSendBtn();
 };
 input.addEventListener('input', autoResize);

 // Toolbar inside composer
 const toolbar = el('div', composer, 'qtc-toolbar');
 const tbLeft = el('div', toolbar, 'qtc-toolbar-left');

 const fileInput = el('input', composer);
 fileInput.type = 'file';
 fileInput.multiple = true;
 fileInput.accept = '';
 fileInput.hidden = true;

 const addBtn = el('button', tbLeft, 'qtc-tool-btn');
 addBtn.type = 'button';
 addBtn.title = 'Attach files or toggle Plan mode';
 addBtn.setAttribute('aria-label', 'Attach files or toggle Plan mode');
 addBtn.append(ICONS.plus());
 addBtn.onclick = () => openPopover(addBtn, (pop) => {
  const attItem = el('button', pop, 'qtc-pop-item');
  attItem.type = 'button';
  const aic = el('span', attItem, 'qtc-pop-icon');
  aic.append(ICONS.file());
  const abody = el('span', attItem, 'qtc-pop-body');
  el('span', abody, 'qtc-pop-label', 'Attach files or images');
  el('span', abody, 'qtc-pop-desc', 'Upload pictures, PDFs, Office docs, or code files');
  el('span', attItem, 'qtc-pop-check');
  attItem.onclick = () => { closePopover(); fileInput.click(); };

  el('div', pop, 'qtc-pop-sep');
  const planOn = state.approval === 'plan';
  const pItem = el('button', pop, 'qtc-pop-item');
  pItem.type = 'button';
  if (planOn) pItem.setAttribute('data-active', 'true');
  const pic = el('span', pItem, 'qtc-pop-icon');
  pic.append(makeModeIcon('plan'));
  const pbody = el('span', pItem, 'qtc-pop-body');
  el('span', pbody, 'qtc-pop-label', 'Plan mode');
  el('span', pbody, 'qtc-pop-desc', PLAN_MODE_META.desc);
  const pchk = el('span', pItem, 'qtc-pop-check');
  if (planOn) pchk.append(ICONS.check());
  pItem.onclick = () => {
   closePopover();
   void setApprovalMode(planOn ? (state.execApproval || 'default') : 'plan');
  };
 });

 // Brave Browser Permission, Auto-save, and Strict toggles (matching Normal Chat toolbar order!)
 const bravePermBtn = el('button', tbLeft, 'qtc-tool-btn');
 const autoBtn=el('button',tbLeft,'qtc-tool-btn');
 if(!VEIL_BROWSER_ENABLED){autoBtn.remove();bravePermBtn.remove();}
 autoBtn.type='button';autoBtn.setAttribute('role','switch');
 autoBtn.title='Auto-save supported downloads without asking. Defaults to Downloads. The model may choose any writable local directory.';
 autoBtn.onclick=()=>void changeAutoSave();
 // Strict tool mode (anyOf) toggle — NEVER disabled during a run!
 const strictBtn = el('button', tbLeft, 'qtc-tool-btn');
 if (!VEIL_STRICT_ENABLED) strictBtn.remove();
 strictBtn.type = 'button';
 strictBtn.setAttribute('role', 'switch');
 strictBtn.setAttribute('data-qwen-strict-tools-btn', 'true');
 strictBtn.title = 'Strict tool mode (anyOf): always toggleable, including mid-run. Takes effect on the next model call.';
 strictBtn.onmousedown = (ev) => ev.preventDefault();
 strictBtn.onclick = () => void changeStrictTools();
 bravePermBtn.type = 'button';
 bravePermBtn.setAttribute('data-qwen-browser-perm-btn', 'true');
 bravePermBtn.title = 'Brave Browser Permission (browser settings always locked)';

 // Approval Mode Trigger (exact Normal Chat compact icon button, NEVER disabled during a run!)
 const modeBtn = el('button', tbLeft, 'qtc-tool-btn qtc-mode-btn');
 modeBtn.type = 'button';
 modeBtn.title = 'Approval Mode (Shift+Tab to cycle · changeable while running)';

 // Active Plan Chip right next to Approval Mode icon (exact Normal Chat planChip!)
 const planChipBtn = el('button', tbLeft, 'qtc-tool-btn qtc-plan-chip');
 planChipBtn.type = 'button';
 planChipBtn.hidden = true;
 planChipBtn.title = 'Planning mode active. Click to exit planning.';
 planChipBtn.onclick = () => void setApprovalMode(state.execApproval || 'default');

 // Combined Model & Reasoning Trigger (matches Screenshot 1!)
 const modelBtn = el('button', tbLeft, 'qtc-tool-btn qtc-model-btn');
 modelBtn.type = 'button';
 modelBtn.title = 'Model & Reasoning Effort (changeable while running)';

 const sendWrap = el('div', toolbar, 'qtc-send-wrap');
 const stopBtn = el('button', sendWrap, 'qtc-stop');
 stopBtn.type = 'button';
 stopBtn.title = 'Stop response';
 stopBtn.setAttribute('aria-label', 'Stop response');
 stopBtn.append(ICONS.stop());
 stopBtn.hidden = true;

 const sendBtn = el('button', sendWrap, 'qtc-send');
 sendBtn.type = 'button';
 sendBtn.title = 'Send (Enter)';
 sendBtn.setAttribute('aria-label', 'Send');
 sendBtn.append(ICONS.upArrow());

 composer.addEventListener('mousedown', (ev) => {
  if (ev.target === composer || ev.target === attachRow) {
   ev.preventDefault();
   input.focus();
  }
 });

 // Lower stacked context strip (matches 📁 Qwen bar under composer)
 const ctxRow = el('div', editorShell, 'qtc-context-row');
 const ctxLeft = el('div', ctxRow, 'qtc-context-left');
 const ctxRight = el('div', ctxRow, 'qtc-context-right');

 const wsBtn = el('button', ctxLeft, 'qtc-tool-btn');
 wsBtn.type = 'button';
 wsBtn.title = 'Select workspace folder';

 const memSeg = el('div', ctxLeft, 'qtc-seg');
 memSeg.setAttribute('role', 'group');
 memSeg.setAttribute('aria-label', 'Temporary chat memory mode');
 const memOffBtn = el('button', memSeg, '', 'Unpersonalized');
 memOffBtn.type = 'button';
 memOffBtn.title = 'Uses only this temporary chat. Saved memory stays out.';
 const memOnBtn = el('button', memSeg, '', 'Personalized');
 memOnBtn.type = 'button';
 memOnBtn.title = 'Reads saved user memories on each turn. Never writes new memories.';

 const skillBtn = el('button', ctxRight, 'qtc-tool-btn');
 skillBtn.type = 'button';
 skillBtn.title = 'Skills & Tools';

 const metaNote = el('span', ctxRight, 'qtc-meta-note', 'No history or memory writes');

 // Render dynamic button labels (exact Normal Chat icon button + Plan chip)
 const renderModeBtn = () => {
  const isPlan = state.approval === 'plan';
  const execId = isPlan ? (state.execApproval || 'default') : state.approval;
  const em = EXEC_MODES.find((x) => x.id === execId) || EXEC_MODES[0];
  modeBtn.replaceChildren(makeModeIcon(em.id));
  modeBtn.title = `Approval Mode: ${em.label} (Shift+Tab to cycle)`;
  modeBtn.setAttribute('aria-label', `Approval Mode: ${em.short}`);
  if (em.danger) modeBtn.setAttribute('data-danger', 'true');
  else modeBtn.removeAttribute('data-danger');

  planChipBtn.hidden = !isPlan;
  if (isPlan) {
   const icWrap = el('span', null, 'qtc-plan-ic');
   icWrap.append(makeModeIcon('plan'));
   const xWrap = el('span', null, 'qtc-plan-x', '×');
   planChipBtn.replaceChildren(icWrap, xWrap, el('span', null, '', 'Plan'));
   planChipBtn.title = `Planning; execute with ${em.short} after exiting. Click to exit planning.`;
  }
 };

 const renderStrictBtn = () => {
  const on = !!getQwenStrictToolsState().enabled;
  strictBtn.textContent = on ? 'Strict: ON' : 'Strict: OFF';
  strictBtn.setAttribute('aria-checked', String(on));
  strictBtn.style.color = on ? '#86efac' : '';
  strictBtn.style.fontWeight = on ? '500' : '';
 };

 const renderBravePermBtn = () => {
  const on=!!getQwenBrowserPermState().autoSave;
  autoBtn.textContent=on?'Auto-save ON':'Auto-save OFF';
  autoBtn.setAttribute('aria-checked',String(on));
  if(on)autoBtn.setAttribute('data-danger','true');else autoBtn.removeAttribute('data-danger');
  const mode = getQwenBrowserPermState().mode || 'off';
  const label = formatBrowserPermShort(mode);
  bravePermBtn.setAttribute('data-mode', mode);
  bravePermBtn.replaceChildren(ICONS.globe(), el('span', null, '', label), ICONS.chevronDown());
  if (['persistent','downloads'].includes(mode)) {
   bravePermBtn.setAttribute('data-danger', 'true');
   bravePermBtn.style.color = '';
  } else if (mode === 'session' || mode === 'session-next') {
   bravePermBtn.removeAttribute('data-danger');
   bravePermBtn.style.color = '#b4aaff';
  } else {
   bravePermBtn.removeAttribute('data-danger');
   bravePermBtn.style.color = '';
  }
 };

 bravePermBtn.onclick = () => {
  void qwenBrowserPermCall('status');
  openPopover(bravePermBtn, (pop) => {
   pop.style.width = '330px'; pop.style.maxHeight='75vh'; pop.style.overflowY='auto';
   const hdr = el('div', pop, 'qtc-pop-section');
   el('span', hdr, '', 'Brave Browser Permission');
   el('span', hdr, 'qtc-pop-section-meta', getQwenBrowserPermState().active ? 'Brave open · Live' : 'Brave closed');
   const curKey = getQwenBrowserPermState().mode === 'session-next' ? 'session' : (getQwenBrowserPermState().mode || 'off');
   for (const opt of getQwenBrowserPermOpts()) {
    const b = el('button', pop, 'qtc-pop-item qtc-compact');
    b.type = 'button';
    if (opt.danger) b.setAttribute('data-danger', 'true');
    if (curKey === opt.id) b.setAttribute('data-active', 'true');
    const body = el('span', b, 'qtc-pop-body');
    el('span', body, 'qtc-pop-label', opt.label);
    el('span', body, 'qtc-pop-desc', opt.desc);
    const ck = el('span', b, 'qtc-pop-check');
    if (curKey === opt.id) ck.append(ICONS.check());
    b.onclick = async () => {
     closePopover();
     const res = await qwenBrowserPermCall(opt.id);
     showToast(formatBrowserPermShort(res.mode) + ' · settings locked');
    };
   }
   el('div', pop, 'qtc-pop-sep');
   el('div', pop, 'qtc-pop-note', 'Auto-save overrides download prompts. Browser settings stay locked.');
  });
 };

 const renderModelBtn = () => {
  const m = state.models.find((x) => x.id === state.model) || state.models[0];
  const e = EFFORT_MODES.find((x) => x.id === state.effort);
  const effTxt = state.effort === 'off' ? 'Thinking Off' : (e ? e.label : 'Extra High');
  const txt = `${m ? m.name : state.model} · ${effTxt}`;
  modelBtn.replaceChildren(ICONS.cube(), el('span', null, 'qtc-trunc', txt), ICONS.chevronDown());
 };

 const renderWsBtn = () => {
  const label = state.workspaceCwd ? (state.workspaceName || state.workspaceCwd) : 'Temp folder';
  wsBtn.replaceChildren(ICONS.folder(), el('span', null, 'qtc-trunc', label), ICONS.chevronDown());
  wsBtn.title = state.workspaceCwd ? `Workspace: ${state.workspaceCwd} (click to change)` : 'Temporary empty folder (click to select a workspace folder)';
 };

 const renderSkillBtn = () => {
  const label = state.skill === '_none' ? 'No tools' : state.skill ? state.skill : 'All tools';
  skillBtn.replaceChildren(ICONS.sparkle(), el('span', null, '', label), ICONS.chevronDown());
 };

 const renderMemoryState = () => {
  memOffBtn.setAttribute('aria-pressed', String(!state.personalized));
  memOnBtn.setAttribute('aria-pressed', String(state.personalized));
  const locked = state.history.length > 0 || state.running;
  memOffBtn.disabled = locked;
  memOnBtn.disabled = locked;
  memPill.setAttribute('data-personalized', String(state.personalized));
  memPill.textContent = state.personalized
   ? (state.notesCount ? `Personalized · ${state.notesCount} memories` : 'Personalized · Read-only')
   : 'Unpersonalized';
 };

 const updateSendBtn = () => {
  syncSave();
  const hasDraft = Boolean(input.value.trim() || state.attachments.length > 0);
  stopBtn.hidden = true;
  sendBtn.hidden = false;
  sendBtn.classList.remove('qtc-send-stop', 'qtc-send-armed');
  if (state.running && !hasDraft) {
   stopBtn.hidden = true;
   sendBtn.disabled = false;
   if (state.cancelArmed) {
    sendBtn.classList.add('qtc-send-armed');
    sendBtn.title = 'Press Esc again to stop';
    sendBtn.setAttribute('aria-label', 'Press Esc again to stop');
    sendBtn.replaceChildren(el('span', null, '', 'Esc'));
   } else {
    sendBtn.classList.add('qtc-send-stop');
    sendBtn.title = 'Stop response / running command (Esc twice)';
    sendBtn.setAttribute('aria-label', 'Stop response');
    sendBtn.replaceChildren(ICONS.stop());
   }
  } else if (state.running && hasDraft) {
   stopBtn.hidden = false;
   sendBtn.disabled = false;
   sendBtn.title = 'Queue message (Enter)';
   sendBtn.setAttribute('aria-label', 'Queue message');
   sendBtn.replaceChildren(ICONS.upArrow());
  } else {
   stopBtn.hidden = true;
   sendBtn.disabled = !hasDraft;
   sendBtn.title = 'Send (Enter)';
   sendBtn.setAttribute('aria-label', 'Send');
   sendBtn.replaceChildren(ICONS.upArrow());
  }
 };

 // Live approval mode switcher (works even while Qwen is running!)
 const setApprovalMode = async (newMode) => {
  if (!APPROVAL_MODES.some((x) => x.id === newMode)) return;
  const prev = state.approval;
  state.approval = newMode;
  state.userSetApproval = true;
  if (newMode !== 'plan') state.execApproval = newMode;
  renderModeBtn();
  if (prev === newMode) return;
  const m = APPROVAL_MODES.find((x) => x.id === newMode);
  try {
   const r = await apiPost({ sessionId: state.sessionId, setApprovalMode: newMode });
   if (r.ok && state.running) {
    showToast(`Approval mode → ${m.short}`);
   }
  } catch {}
 };

 const setModelChoice = async (modelId) => {
  state.model = modelId;
  state.userSetModel = true;
  renderModelBtn();
  try { await apiPost({ sessionId: state.sessionId, setModel: modelId }); } catch {}
 };

 const setEffortChoice = async (effortId) => {
  state.effort = effortId;
  state.userSetEffort = true;
  if (effortId !== 'off') state.lastOnEffort = effortId;
  renderModelBtn();
  const label = effortId === 'off' ? 'Thinking Off' : (EFFORT_MODES.find((x) => x.id === effortId)?.label || effortId);
  try {
   await apiPost({ sessionId: state.sessionId, setEffort: effortId });
   const suffix = state.skill === '_none' ? ' (applies on next message)' : ' (applies on next step)';
   showToast(state.running ? `Reasoning → ${label}${suffix}` : `Reasoning → ${label}`);
  } catch {}
 };

 const selectWorkspace = (cwd, name) => {
  state.workspaceCwd = cwd || '';
  state.workspaceName = name || (cwd ? cwd.split(/[\\/]/).filter(Boolean).pop() || cwd : '');
  if (cwd && !state.workspaces.some((w) => w.cwd.toLowerCase() === cwd.toLowerCase())) {
   state.workspaces.push({ cwd, name: state.workspaceName, primary: false });
  }
  renderWsBtn();
  showToast(cwd ? `Workspace → ${state.workspaceName}` : 'Workspace → Temp folder');
 };

 // Workspace Folder Picker Popover (Desktop workspaces + native Windows Browse + direct path)
 wsBtn.onclick = () => openPopover(wsBtn, (pop) => {
  el('div', pop, 'qtc-pop-section', 'Workspace Folder');
  for (const w of state.workspaces) {
   const item = el('button', pop, 'qtc-pop-item');
   item.type = 'button';
   const active = state.workspaceCwd && state.workspaceCwd.toLowerCase() === w.cwd.toLowerCase();
   if (active) item.setAttribute('data-active', 'true');
   const ic = el('span', item, 'qtc-pop-icon');
   ic.append(ICONS.folder());
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', w.name);
   el('span', body, 'qtc-pop-desc', w.cwd);
   const chk = el('span', item, 'qtc-pop-check');
   if (active) chk.append(ICONS.check());
   item.onclick = () => { closePopover(); selectWorkspace(w.cwd, w.name); };
  }
  // Empty temporary folder option
  {
   const item = el('button', pop, 'qtc-pop-item');
   item.type = 'button';
   const active = !state.workspaceCwd;
   if (active) item.setAttribute('data-active', 'true');
   const ic = el('span', item, 'qtc-pop-icon');
   ic.append(ICONS.tempChat());
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', 'Temporary empty folder (Default)');
   el('span', body, 'qtc-pop-desc', 'No workspace folder; wiped when Temporary chat closes');
   const chk = el('span', item, 'qtc-pop-check');
   if (active) chk.append(ICONS.check());
   item.onclick = () => { closePopover(); selectWorkspace('', ''); };
  }
  el('div', pop, 'qtc-pop-sep');
  // Native Windows folder browser button
  const browse = el('button', pop, 'qtc-pop-item');
  browse.type = 'button';
  const bic = el('span', browse, 'qtc-pop-icon');
  bic.append(ICONS.folderOpen());
  const bbody = el('span', browse, 'qtc-pop-body');
  el('span', bbody, 'qtc-pop-label', 'Browse folder…');
  el('span', bbody, 'qtc-pop-desc', 'Open Windows folder picker');
  el('span', browse, 'qtc-pop-check');
  browse.onclick = async () => {
   browse.disabled = true;
   try {
    const r = await apiPost({ pickWorkspace: true, currentCwd: state.workspaceCwd });
    const data = await r.json();
    if (r.ok && data.ok && data.cwd) {
     closePopover();
     selectWorkspace(data.cwd, data.name);
    } else if (!data.cancelled) {
     showToast(data.error || 'Could not open folder picker');
    }
   } catch {
    showToast('Could not open folder picker');
   } finally {
    browse.disabled = false;
   }
  };
  // Quick direct folder path entry
  const row = el('div', pop, 'qtc-ws-path-row');
  const pIn = el('input', row, 'qtc-ws-path-in');
  pIn.type = 'text';
  pIn.placeholder = 'Or paste folder path…';
  pIn.value = state.workspaceCwd || '';
  const go = el('button', row, 'qtc-ws-path-go', 'Use');
  go.type = 'button';
  const applyPath = async () => {
   const val = pIn.value.trim();
   go.disabled = true;
   try {
    const r = await apiPost({ validateWorkspace: val });
    const data = await r.json();
    if (!r.ok) { showToast(data.error || 'Folder not found'); return; }
    closePopover();
    selectWorkspace(data.cwd, data.name);
   } catch {
    showToast('Could not validate folder path');
   } finally {
    go.disabled = false;
   }
  };
  go.onclick = () => void applyPath();
  pIn.addEventListener('keydown', (ev) => {
   if (ev.key === 'Enter') { ev.preventDefault(); void applyPath(); }
  });
 });

 // Approval Mode Popover (exact Normal Chat 4 execution modes + icons)
 modeBtn.onclick = () => openPopover(modeBtn, (pop) => {
  const activeExec = state.approval === 'plan' ? (state.execApproval || 'default') : state.approval;
  for (const m of EXEC_MODES) {
   const item = el('button', pop, 'qtc-pop-item');
   item.type = 'button';
   if (activeExec === m.id) item.setAttribute('data-active', 'true');
   if (m.danger) item.setAttribute('data-danger', 'true');
   const ic = el('span', item, 'qtc-pop-icon');
   ic.append(makeModeIcon(m.id));
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', m.label);
   el('span', body, 'qtc-pop-desc', m.desc);
   const chk = el('span', item, 'qtc-pop-check');
   if (activeExec === m.id) chk.append(ICONS.check());
   item.onclick = () => {
    closePopover();
    if (state.approval === 'plan') {
     state.execApproval = m.id;
     renderModeBtn();
     showToast(`Plan execution mode → ${m.short}`);
    } else {
     void setApprovalMode(m.id);
    }
   };
  }
 });

 // Model & Reasoning Popover (exact Qwen Code BHn layout: Models + Thinking switch + Low/High/Extra High)
 modelBtn.onclick = () => openPopover(modelBtn, (pop) => {
  const mHdr = el('div', pop, 'qtc-pop-section');
  mHdr.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px';
  el('span', mHdr, '', 'Model');
  const mRef = el('button', mHdr, '', 'Refresh');
  mRef.type = 'button';
  mRef.style.cssText = 'border:none;background:transparent;color:var(--agent-blue-300,#93c5fd);font:500 11px var(--font-sans,system-ui,sans-serif);cursor:pointer;padding:0;text-transform:none;letter-spacing:0';
  mRef.onclick = async (ev) => {
   ev.stopPropagation();
   mRef.textContent = '…';
   await loadCatalog();
   closePopover();
   showToast(`Models refreshed (${state.models.length})`);
  };
  for (const m of state.models) {
   const item = el('button', pop, 'qtc-pop-item qtc-compact');
   item.type = 'button';
   if (state.model === m.id) item.setAttribute('data-active', 'true');
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', m.name);
   const chk = el('span', item, 'qtc-pop-check');
   if (state.model === m.id) chk.append(ICONS.check());
   item.onclick = () => { closePopover(); void setModelChoice(m.id); showToast(`Model → ${m.name}`); };
  }
  el('div', pop, 'qtc-pop-sep');
  el('div', pop, 'qtc-pop-section', 'Reasoning Options');
  const thinkingOn = state.effort !== 'off';
  const swRow = el('div', pop, 'qtc-switch-row');
  el('span', swRow, '', 'Thinking');
  const swBtn = el('button', swRow, 'qtc-switch');
  swBtn.type = 'button';
  swBtn.setAttribute('role', 'switch');
  swBtn.setAttribute('aria-label', 'Thinking');
  swBtn.setAttribute('aria-checked', String(thinkingOn));

  const effortButtons = [];
  el('div', pop, 'qtc-pop-sep');
  el('div', pop, 'qtc-pop-section', 'Reasoning Effort');
  for (const e of EFFORT_MODES) {
   const item = el('button', pop, 'qtc-pop-item qtc-compact');
   item.type = 'button';
   const active = state.effort === e.id;
   if (active) item.setAttribute('data-active', 'true');
   item.disabled = !thinkingOn;
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', e.label);
   const chk = el('span', item, 'qtc-pop-check');
   if (active) chk.append(ICONS.check());
   item.onclick = () => { closePopover(); void setEffortChoice(e.id); };
   effortButtons.push({ item, chk, id: e.id });
  }

  swBtn.onclick = () => {
   const nextOn = state.effort === 'off';
   const nextEffort = nextOn ? (state.lastOnEffort || 'xhigh') : 'off';
   swBtn.setAttribute('aria-checked', String(nextOn));
   for (const eb of effortButtons) {
    eb.item.disabled = !nextOn;
    const isAct = nextEffort === eb.id;
    if (isAct) eb.item.setAttribute('data-active', 'true');
    else eb.item.removeAttribute('data-active');
    eb.chk.replaceChildren(...(isAct ? [ICONS.check()] : []));
   }
   void setEffortChoice(nextEffort);
  };
 });

 // Skills Popover
 skillBtn.onclick = () => openPopover(skillBtn, (pop) => {
  const addOpt = (id, label, desc) => {
   const item = el('button', pop, 'qtc-pop-item qtc-compact');
   item.type = 'button';
   if (state.skill === id) item.setAttribute('data-active', 'true');
   const body = el('span', item, 'qtc-pop-body');
   el('span', body, 'qtc-pop-label', label);
   if (desc) el('span', body, 'qtc-pop-desc', desc);
   const chk = el('span', item, 'qtc-pop-check');
   if (state.skill === id) chk.append(ICONS.check());
   item.onclick = () => { state.skill = id; renderSkillBtn(); closePopover(); };
  };
  addOpt('', 'All tools (default)', 'All Qwen Code tools & installed skills (including agent-browser)');
  addOpt('_none', 'No tools (chat only)', 'Disable all tool execution; direct model conversation only');
  const userSkills = state.skills.filter((s) => s.source === 'User');
  const bundledSkills = state.skills.filter((s) => s.source !== 'User');
  if (userSkills.length) {
   el('div', pop, 'qtc-pop-sep');
   el('div', pop, 'qtc-pop-section', 'User Skills');
   for (const s of userSkills) addOpt(s.name, s.name, s.description || 'User skill');
  }
  if (bundledSkills.length) {
   el('div', pop, 'qtc-pop-sep');
   el('div', pop, 'qtc-pop-section', 'Bundled Skills');
   for (const s of bundledSkills) addOpt(s.name, s.name, s.description || 'Bundled skill');
  }
 });

 memOffBtn.onclick = () => { if (!state.history.length && !state.running) { state.personalized = false; renderMemoryState(); } };
 memOnBtn.onclick = () => { if (!state.history.length && !state.running) { state.personalized = true; renderMemoryState(); } };

 // Image & File Attachment Handling (Picker + Ctrl+V Paste + Drag & Drop)
 const openLightbox = (src) => {
  const lb = el('div', d, 'qtc-lightbox');
  const im = el('img', lb);
  im.src = src;
  lb.onclick = () => lb.remove();
 };

 const renderAttachments = () => {
  attachRow.replaceChildren();
  state.attachments.forEach((att, idx) => {
   if (att.kind === 'image') {
    const wrap = el('div', attachRow, 'qtc-att-img');
    wrap.title = att.name;
    const im = el('img', wrap);
    im.src = att.data;
    im.alt = att.name;
    im.onclick = () => openLightbox(att.data);
    const rm = el('button', wrap, 'qtc-att-rm', '×');
    rm.type = 'button';
    rm.setAttribute('aria-label', 'Remove ' + att.name);
    rm.onclick = (ev) => { ev.stopPropagation(); state.attachments.splice(idx, 1); renderAttachments(); updateSendBtn(); };
   } else {
    const chip = el('div', attachRow, 'qtc-att-file');
    chip.title = att.name;
    chip.append(ICONS.file());
    el('span', chip, 'qtc-att-name', att.name);
    const rm = el('button', chip, 'qtc-att-rm', '×');
    rm.type = 'button';
    rm.setAttribute('aria-label', 'Remove ' + att.name);
    rm.onclick = (ev) => { ev.stopPropagation(); state.attachments.splice(idx, 1); renderAttachments(); updateSendBtn(); };
   }
  });
 };

 const readAsDataUrl = (file) => new Promise((resolve, reject) => {
  const r = new FileReader();
  r.onload = () => resolve(String(r.result || ''));
  r.onerror = reject;
  r.readAsDataURL(file);
 });

 const compressImageIfNeeded = async (file) => {
  const rawUrl = await readAsDataUrl(file);
  if (rawUrl.length <= 5500000 && /^data:image\/(?:png|jpeg|jpg|webp|gif);base64,/i.test(rawUrl)) {
   return rawUrl;
  }
  const img = await new Promise((resolve, reject) => {
   const elImg = new Image();
   elImg.onload = () => resolve(elImg);
   elImg.onerror = reject;
   elImg.src = rawUrl;
  });
  const maxDim = 2048;
  let w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
  if (w > maxDim || h > maxDim) {
   const scale = maxDim / Math.max(w, h);
   w = Math.max(1, Math.round(w * scale));
   h = Math.max(1, Math.round(h * scale));
  }
  const canvas = document.createElement('canvas');
  canvas.width = w; canvas.height = h;
  canvas.getContext('2d').drawImage(img, 0, 0, w, h);
  return canvas.toDataURL('image/jpeg', 0.88);
 };

 const addFiles = async (fileList) => {
  for (const f of Array.from(fileList || [])) {
   if (state.attachments.length >= 6) {
    showToast('Maximum 6 attachments per message.');
    break;
   }
   if(f.size>8388608){showToast('Maximum 8 MiB per file: '+f.name);continue}
   try {
    const image=/^image\/(bmp|png|jpe?g|gif|webp)$/i.test(f.type);
    if(image&&!f.size)throw Error();
    const data=image?await compressImageIfNeeded(f):(await readAsDataUrl(f)).split(',').pop();
    if(state.attachments.length>=6){showToast('Maximum 6 attachments per message.');break}
    const plain=!image && f.size<=250000 && (/^text\//i.test(f.type)||/\.(txt|md|csv|json|py|js|ts|tsx|jsx|html|css|xml|yaml|yml|log|sh|ps1|bat|cmd|sql|c|cpp|h|rs|go|java)$/i.test(f.name));
    const txt=plain?await f.text():null;
    state.attachments.push(plain&&!/[\0\uFFFD]/.test(txt)?{kind:'text',name:f.name,mimeType:f.type,data:txt}:{kind:image?'image':'file',name:f.name||'attachment',mimeType:f.type,data});
   }catch{showToast('Could not read '+f.name)}
  }
  renderAttachments();
  updateSendBtn();
 };

 fileInput.onchange = async () => {
  const files = Array.from(fileInput.files || []);
  fileInput.value = '';
  await addFiles(files);
  input.focus();
 };

 // Clipboard image paste (Ctrl+V)
 input.addEventListener('paste', async (ev) => {
  const items = Array.from(ev.clipboardData?.items || []);
  const imgs = items.filter((it) => it.kind === 'file').map((it) => it.getAsFile()).filter(Boolean);
  if (imgs.length) {
   ev.preventDefault();
   await addFiles(imgs);
  }
 });

 // Drag and drop images/files onto composer
 composer.addEventListener('dragover', (ev) => { ev.preventDefault(); composer.classList.add('qtc-drag'); });
 composer.addEventListener('dragleave', (ev) => { if (!composer.contains(ev.relatedTarget)) composer.classList.remove('qtc-drag'); });
 composer.addEventListener('drop', async (ev) => {
  ev.preventDefault();
  composer.classList.remove('qtc-drag');
  if (ev.dataTransfer?.files?.length) await addFiles(ev.dataTransfer.files);
 });

 // Smart tool formatting helpers (matches Qwen Code style)
 const formatToolMeta = (name, inp) => {
  const n = String(name || 'tool');
  const a = (inp && typeof inp === 'object') ? inp : {};
  const icon =
   /web_fetch|web_search/i.test(n) ? ICONS.globe() :
   /shell|bash|command/i.test(n) ? ICONS.terminal() :
   /edit|write|create|notebook/i.test(n) ? ICONS.edit() :
   /grep|glob|search/i.test(n) ? ICONS.search() :
   /read|file|list/i.test(n) ? ICONS.file() :
   ICONS.sparkle();
  const titleMap = {
   web_fetch: 'Fetch web page',
   web_search: 'Web search',
   run_shell_command: 'Run command',
   read_file: 'Read file',
   write_file: 'Write file',
   edit: 'Edit file',
   grep_search: 'Search text',
   glob: 'Find files',
   list_directory: 'List directory',
   skill: 'Use skill',
   agent: 'Run agent',
   search_memory: 'Search memory',
   ask_user_question: 'Question',
  };
  const title = titleMap[n] || n.replace(/_/g, ' ');
  let sub = '';
  if (typeof a.url === 'string') sub = a.url;
  else if (typeof a.command === 'string') sub = a.command;
  else if (typeof a.file_path === 'string') sub = a.file_path;
  else if (typeof a.path === 'string') sub = a.path;
  else if (typeof a.pattern === 'string') sub = a.pattern;
  else if (typeof a.query === 'string') sub = a.query;
  else if (typeof a.skill === 'string') sub = a.skill;
  else if (typeof a.name === 'string') sub = a.name;
  else if (typeof a.description === 'string') sub = a.description;
  return { icon, title, sub };
 };

 // Live streaming Markdown renderer helper (using Qwen Code's bundled Markdown + remarkGfm via VEIL_* aliases)
 const createMarkdownBlock = (parent) => {
  const host = el('div', parent, 'qtc-answer');
  let root = null;
  try { root = VEIL_ROOT.createRoot(host); roots.push(root); } catch {}
  let mdText = '', timer = null;
  const renderNow = () => {
   timer = null;
   if (!d.isConnected) return;
   if (root) {
    try {
     root.render(VEIL_JSX.jsx(VEIL_MD, {
      remarkPlugins: [VEIL_GFM],
      skipHtml: true,
      components: {
       img: ({ alt }) => VEIL_JSX.jsx('span', { children: alt || '[image]' }),
       a: ({ href, children }) => (/^https?:\/\//i.test(String(href || '')) ? VEIL_JSX.jsx('a', { href, target: '_blank', rel: 'noopener noreferrer', children }) : VEIL_JSX.jsx('span', { children })),
       input: () => null,
      },
      children: mdText,
     }));
     return;
    } catch {}
   }
   host.textContent = mdText;
  };
  return {
   host,
   append(chunk) {
    mdText += chunk;
    if (!timer) timer = setTimeout(renderNow, 65);
   },
   flush() {
    if (timer) { clearTimeout(timer); timer = null; }
    renderNow();
   },
   getText() { return mdText; },
  };
 };

 // Inline Approval Card (Qwen Code jl.approval style + live auto-resolve on mode switch!)
 const dismissApproval = () => {
  if (!activeApproval) return;
  document.removeEventListener('keydown', activeApproval.onKey, true);
  activeApproval.card.remove();
  activeApproval = null;
 };

 const showApprovalCard = (review) => {
  dismissApproval();
  const meta = formatToolMeta(review.name, review.input);
  const card = el('div', approvalDock, 'qtc-approval-card');
  const hdr = el('div', card, 'qtc-approval-head');
  hdr.append(meta.icon);
  el('span', hdr, '', meta.title);
  el('span', hdr, 'qtc-approval-badge', review.name);

  const previewText = (meta.sub && review.name === 'run_shell_command')
   ? meta.sub
   : (review.raw || JSON.stringify(review.input || {}, null, 2)).replace(/[\u202a-\u202e\u2066-\u2069]/g, '');
  el('pre', card, 'qtc-approval-code', previewText);

  const qText = review.name === 'web_fetch'
   ? 'Direct network request outside Brave. Review the address before allowing.'
   : 'Do you want to allow this action? Changes and external requests may persist.';
  el('div', card, 'qtc-approval-q', qText);

  const actions = el('div', card, 'qtc-approval-actions');
  const onceBtn = el('button', actions, 'qtc-btn-primary');
  onceBtn.type = 'button';
  onceBtn.append(el('span', null, '', 'Allow once'), el('span', null, 'qtc-kbd', '1'));

  const sessBtn = el('button', actions, 'qtc-btn-secondary');
  sessBtn.type = 'button';
  const scoped = Array.isArray(review.rules) && review.rules.length > 0;
  if (!scoped) sessBtn.remove();
  else {
   const scope = el('pre', null, 'qtc-session-scope', 'Session permission rules\n' + review.rules.join('\n'));
   scope.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;user-select:text';
   actions.before(scope);
  }
  sessBtn.append(el('span', null, '', `Allow these rules for session`), el('span', null, 'qtc-kbd', '2'));

  const denyBtn = el('button', actions, 'qtc-btn-secondary');
  denyBtn.type = 'button';
  denyBtn.append(el('span', null, '', 'Reject'), el('span', null, 'qtc-kbd', 'Esc'));

  let sent = false;
  const decide = async (allow, allowAlways = false) => {
   if (sent) return;
   sent = true;
   onceBtn.disabled = sessBtn.disabled = denyBtn.disabled = true;
   dismissApproval();
   try {
    await apiPost({ decision: review.id, allow, allowAlways });
   } catch {}
  };

  onceBtn.onclick = () => void decide(true, false);
  sessBtn.onclick = () => void decide(true, true);
  denyBtn.onclick = () => void decide(false, false);

  const onKey = (ev) => {
   if (activePopover || document.activeElement === input) return;
   if (ev.key === '1') { ev.preventDefault(); void decide(true, false); }
   else if (scoped && ev.key === '2') { ev.preventDefault(); void decide(true, true); }
   else if (ev.key === 'Escape') { ev.preventDefault(); void decide(false, false); }
  };
  document.addEventListener('keydown', onKey, true);
  activeApproval = { id: review.id, toolUseId: review.toolUseId, card, onKey };
 };

 // Interactive Question Card for ask_user_question (step-by-step wizard matching Normal Qwen Code Desktop)
 const showQuestionCard = (qEvent) => {
  dismissApproval();
  const questions = Array.isArray(qEvent.questions) && qEvent.questions.length
   ? qEvent.questions
   : [{ header: 'Question', question: 'Please provide your answer:', options: [], multiSelect: false }];
  const total = questions.length;
  let curIdx = 0;
  let collapsed = false;
  let sent = false;

  const selections = questions.map(() => ({ chosen: new Set(), custom: '' }));
  const isAnswered = (idx) => selections[idx].chosen.size > 0 || selections[idx].custom.trim().length > 0;
  const isRequired = (q) => q?.required !== false;
  const allReady = () => questions.every((q, idx) => !isRequired(q) || isAnswered(idx));
  const collectAnswers = () => {
   const out = {};
   questions.forEach((q, idx) => {
    const parts = [...selections[idx].chosen];
    const c = selections[idx].custom.trim();
    if (c) parts.push(c);
    if (parts.length) out[String(idx)] = parts.join(', ');
   });
   return out;
  };

  const card = el('div', approvalDock, 'qtc-approval-card');
  const hdr = el('div', card, 'qtc-approval-head');
  hdr.append(ICONS.sparkle());
  const titleSpan = el('span', hdr, '', '');
  const topRight = el('div', hdr, 'qtc-q-top-right');
  const tabsWrap = total > 1 ? el('div', topRight, 'qtc-q-tabs') : null;
  const collapseBtn = el('button', topRight, 'qtc-q-collapse', 'Collapse');
  collapseBtn.type = 'button';

  const bodyWrap = el('div', card, '');
  const blk = el('div', bodyWrap, 'qtc-q-block');
  const foot = el('div', bodyWrap, 'qtc-q-foot');
  const hintsEl = el('span', foot, 'qtc-q-hints', '');
  const actions = el('div', foot, 'qtc-approval-actions');

  const skipBtn = el('button', actions, 'qtc-btn-secondary');
  skipBtn.type = 'button';
  skipBtn.append(el('span', null, '', 'Skip'), el('span', null, 'qtc-kbd', 'Esc'));

  const prevBtn = total > 1 ? el('button', actions, 'qtc-btn-secondary', 'Previous') : null;
  if (prevBtn) prevBtn.type = 'button';
  const nextBtn = total > 1 ? el('button', actions, 'qtc-btn-secondary', 'Next') : null;
  if (nextBtn) nextBtn.type = 'button';

  const submitBtn = el('button', actions, 'qtc-btn-primary');
  submitBtn.type = 'button';
  submitBtn.append(el('span', null, '', 'Submit'), el('span', null, 'qtc-kbd', 'Ctrl↵'));

  let activeOptHandlers = [];
  let activeOtherIn = null;

  const sendDecision = async (allow) => {
   if (sent) return;
   const answers = allow ? collectAnswers() : undefined;
   if (allow && (!answers || !Object.keys(answers).length || !allReady())) return;
   sent = true;
   submitBtn.disabled = skipBtn.disabled = true;
   if (prevBtn) prevBtn.disabled = true;
   if (nextBtn) nextBtn.disabled = true;
   dismissApproval();
   try {
    await apiPost({ decision: qEvent.id, allow, answers });
   } catch {}
  };

  const syncButtons = () => {
   titleSpan.textContent = total > 1 ? `Question ${curIdx + 1} of ${total}` : 'Qwen has a question';
   if (tabsWrap) {
    tabsWrap.replaceChildren();
    questions.forEach((q, idx) => {
     const tab = el('button', tabsWrap, 'qtc-q-tab');
     tab.type = 'button';
     tab.setAttribute('data-active', String(idx === curIdx));
     tab.setAttribute('data-answered', String(isAnswered(idx)));
     tab.title = `${idx + 1}. ${q.header || q.question || 'Question'}`;
     tab.setAttribute('aria-label', `Question ${idx + 1} of ${total}`);
     tab.onclick = () => { curIdx = idx; renderStep(); };
    });
   }
   if (prevBtn) prevBtn.disabled = sent || curIdx <= 0;
   if (nextBtn) {
    nextBtn.disabled = sent || curIdx >= total - 1;
    nextBtn.className = (curIdx < total - 1 && isAnswered(curIdx)) ? 'qtc-btn-primary' : 'qtc-btn-secondary';
   }
   const canSubmit = !sent && allReady() && Object.keys(collectAnswers()).length > 0;
   submitBtn.disabled = !canSubmit;
   if (total > 1 && curIdx < total - 1) {
    submitBtn.className = 'qtc-btn-secondary';
    hintsEl.textContent = '1–9 select · ←/→ switch · Enter next · Ctrl+Enter submit';
   } else {
    submitBtn.className = 'qtc-btn-primary';
    hintsEl.textContent = total > 1 ? '1–9 select · ← prev · Enter / Ctrl+Enter submit' : '1–9 select · Enter submit · Esc skip';
   }
  };

  const renderStep = () => {
   blk.replaceChildren();
   activeOptHandlers = [];
   activeOtherIn = null;
   const q = questions[curIdx];
   if (q.header) el('div', blk, 'qtc-q-hdr', q.header);
   const multi = q.multiSelect === true;
   el('div', blk, 'qtc-q-text', (q.question || 'Choose an option:') + (multi ? ' (Select all that apply)' : ''));
   const opts = Array.isArray(q.options) ? q.options : [];
   el('div', blk, 'qtc-q-sub', opts.length ? (multi ? 'Select one or more options, or type a custom answer.' : 'Select an option, or type a custom answer.') : 'Type your answer below.');

   const optBtns = [];
   const syncOptionStyles = () => {
    const sel = selections[curIdx].chosen;
    for (const ob of optBtns) {
     const isSel = sel.has(ob.label);
     ob.btn.setAttribute('data-selected', String(isSel));
     ob.num.replaceChildren(...(isSel && multi ? [ICONS.check()] : [document.createTextNode(String(ob.index + 1))]));
    }
   };

   const selectOption = (label) => {
    const sel = selections[curIdx].chosen;
    if (multi) {
     if (sel.has(label)) sel.delete(label);
     else sel.add(label);
    } else {
     sel.clear();
     sel.add(label);
     if (activeOtherIn) activeOtherIn.value = '';
     selections[curIdx].custom = '';
    }
    syncOptionStyles();
    syncButtons();
   };

   if (opts.length) {
    const list = el('div', blk, 'qtc-q-opts');
    opts.forEach((opt, optIdx) => {
     const label = typeof opt === 'string' ? opt : (opt?.label || '');
     const desc = typeof opt === 'object' ? (opt?.description || '') : '';
     const recommended = typeof opt === 'object' && opt?.recommended === true;
     if (!label) return;
     const btn = el('button', list, 'qtc-q-opt');
     btn.type = 'button';
     if (multi) btn.setAttribute('data-multi', 'true');
     const num = el('span', btn, 'qtc-q-num', String(optIdx + 1));
     const body = el('span', btn, 'qtc-pop-body');
     const lrow = el('span', body, 'qtc-q-label-row');
     el('span', lrow, 'qtc-pop-label', label);
     if (recommended) el('span', lrow, 'qtc-q-rec', 'Recommended');
     if (desc) el('span', body, 'qtc-pop-desc', desc);
     btn.onclick = () => selectOption(label);
     optBtns.push({ btn, num, label, index: optIdx });
     activeOptHandlers.push(() => selectOption(label));
    });
    syncOptionStyles();
   }

   const otherIn = el('input', blk, 'qtc-q-other');
   otherIn.type = 'text';
   otherIn.value = selections[curIdx].custom || '';
   otherIn.placeholder = opts.length ? 'Or type a custom answer…' : 'Type your answer…';
   activeOtherIn = otherIn;
   otherIn.addEventListener('input', () => {
    selections[curIdx].custom = otherIn.value;
    if (!multi && otherIn.value.trim()) {
     selections[curIdx].chosen.clear();
     syncOptionStyles();
    }
    syncButtons();
   });
   otherIn.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) {
     ev.preventDefault();
     if (!submitBtn.disabled) void sendDecision(true);
    } else if (ev.key === 'Enter' && !ev.shiftKey) {
     ev.preventDefault();
     if (curIdx < total - 1 && isAnswered(curIdx)) {
      curIdx += 1;
      renderStep();
     } else if (!submitBtn.disabled) {
      void sendDecision(true);
     }
    }
   });

   syncButtons();
  };

  collapseBtn.onclick = () => {
   collapsed = !collapsed;
   bodyWrap.hidden = collapsed;
   collapseBtn.textContent = collapsed ? 'Expand' : 'Collapse';
  };
  if (prevBtn) prevBtn.onclick = () => { if (curIdx > 0) { curIdx -= 1; renderStep(); } };
  if (nextBtn) nextBtn.onclick = () => { if (curIdx < total - 1) { curIdx += 1; renderStep(); } };
  submitBtn.onclick = () => void sendDecision(true);
  skipBtn.onclick = () => void sendDecision(false);

  renderStep();

  const onKey = (ev) => {
   if (activePopover) return;
   if (ev.key === 'Escape') { ev.preventDefault(); void sendDecision(false); return; }
   if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) {
    ev.preventDefault();
    if (!submitBtn.disabled) void sendDecision(true);
    return;
   }
   const tag = (document.activeElement?.tagName || '').toLowerCase();
   const typing = tag === 'input' || tag === 'textarea';
   if (typing || collapsed) return;
   if (ev.key === 'ArrowLeft' && total > 1 && curIdx > 0) {
    ev.preventDefault();
    curIdx -= 1;
    renderStep();
   } else if (ev.key === 'ArrowRight' && total > 1 && curIdx < total - 1) {
    ev.preventDefault();
    curIdx += 1;
    renderStep();
   } else if (ev.key >= '1' && ev.key <= '9') {
    const n = parseInt(ev.key, 10) - 1;
    if (n >= 0 && n < activeOptHandlers.length) {
     ev.preventDefault();
     activeOptHandlers[n]();
    }
   } else if (ev.key === 'Enter' && !ev.shiftKey) {
    if (curIdx < total - 1 && isAnswered(curIdx)) {
     ev.preventDefault();
     curIdx += 1;
     renderStep();
    } else if (!submitBtn.disabled) {
     ev.preventDefault();
     void sendDecision(true);
    }
   }
  };
  document.addEventListener('keydown', onKey, true);
  activeApproval = { id: qEvent.id, toolUseId: qEvent.toolUseId, card, onKey };
 };

 // Clear / Reset / Close lifecycle
 const closeRemoteSession = (useBeacon = false) => {
  const c = localTemporaryClient;
  if (!c) return;
  const opts = {
   method: 'POST',
   headers: c.headers({ 'Content-Type': 'application/json', 'X-Temporary-Chat': '1' }),
   cache: 'no-store',
   keepalive: useBeacon,
   body: JSON.stringify({ sessionId: state.sessionId, closeSession: true }),
  };
  try { void c._fetch(c.baseUrl + '/local-temporary-chat', opts).catch(() => {}); } catch {}
 };

 const resetChat = () => {
  closePopover();
  dismissApproval();
  if (state.abortController) { state.abortController.abort(); state.abortController = null; }
  closeRemoteSession(false);
  state.sessionId = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : ('qtc-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10));
  state.workspaceCwd = '';
  state.workspaceName = '';
  renderWsBtn();
  state.history.length = 0;
  saveTurns.length=0;syncSave();
  state.attachments.length = 0;
  state.queue.length = 0;
  state.running = false;
  state.statusHint = '';
  state.backgroundTasks = [];
  renderBgBar();
  state.stoppedExplicitly = false;
  disarmKeys();
  stopStreamBar();
  renderQueue();
  state.notesCount = 0;
  state.lastUsage = null;
  for (const r of roots) { try { r.unmount(); } catch {} }
  roots.length = 0;
  thread.replaceChildren(welcome);
  welcome.hidden = false;
  d.classList.remove('qtc-has-msgs');
  newBtn.hidden = true;
  metaNote.textContent = 'No history or memory writes';
  renderAttachments();
  renderMemoryState();
  updateSendBtn();
  input.value = '';
  autoResize();
  input.focus();
 };

 const close = () => {
  if (!d.isConnected) return;
  closePopover();
  dismissApproval();
  if (state.abortController) { state.abortController.abort(); state.abortController = null; }
  closeRemoteSession(true);
  state.history.length = 0;
  saveTurns.length=0;syncSave();
  state.attachments.length = 0;
  state.queue.length = 0;
  disarmKeys();
  stopStreamBar();
  input.value = '';
  for (const r of roots) { try { r.unmount(); } catch {} }
  roots.length = 0;
  thread.replaceChildren();
  d.remove();
  side.removeEventListener('click', leave, true);
  document.removeEventListener('keydown', onGlobalKeyDown, true);
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== sheet);
  getQwenBrowserPermListeners().delete(onBravePermChange);
  window.removeEventListener('pagehide', onPageHide);
 };
 const onPageHide = () => closeRemoteSession(true);
 const leave = (ev) => {
  if(saving){ev.preventDefault();ev.stopPropagation();return;}
  if (ev.target.closest('button[aria-label="Temporary chat"],[data-web-shell-sidebar-collapse]')) return;
  if (ev.target.closest('button,a,[role=button]')) close();
 };
 side.addEventListener('click', leave, true);
 newBtn.onclick = resetChat;
 endBtn.onclick = close;
 window.addEventListener('pagehide', onPageHide);

 // Streaming status bar (exact match to Qwen Code's spinner, duration, tokens & esc to cancel)
 const SPIN_FRAMES = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'];
 let streamStartMs = 0, streamEstChars = 0, streamSpinIdx = 0;
 let streamMetaTimer = null, streamSpinTimer = null;
 let armTimer = null;

 const fmtDuration = (sec) => {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const parts = [];
  if (h > 0) parts.push(`${h}h`);
  if (m > 0) parts.push(`${m}m`);
  if (s > 0 || !parts.length) parts.push(`${s}s`);
  return parts.join(' ');
 };

 const renderStreamBar = () => {
  if (!state.running) {
   streamBar.hidden = true;
   return;
  }
  streamBar.hidden = false;
  const sec = Math.max(0, Math.floor((Date.now() - streamStartMs) / 1000));
  const estTok = Math.floor(streamEstChars / 4);
  const baseMeta = estTok > 0 ? `${fmtDuration(sec)} · ↓ ${estTok.toLocaleString()} tokens` : fmtDuration(sec);
  streamMeta.textContent = state.statusHint ? `${state.statusHint} · ${baseMeta}` : baseMeta;
  streamCancelBtn.textContent = state.cancelArmed ? 'Press Esc again to stop' : 'esc to cancel';
  if (state.cancelArmed) streamCancelBtn.setAttribute('data-armed', 'true');
  else streamCancelBtn.removeAttribute('data-armed');
 };

 const startStreamBar = () => {
  stopStreamBar();
  streamStartMs = Date.now();
  streamEstChars = 0;
  streamSpinIdx = 0;
  streamSpin.textContent = SPIN_FRAMES[0];
  renderStreamBar();
  streamMetaTimer = setInterval(renderStreamBar, 1000);
  streamSpinTimer = setInterval(() => {
   if (!d.isConnected || !state.running) { stopStreamBar(); return; }
   streamSpinIdx = (streamSpinIdx + 1) % SPIN_FRAMES.length;
   streamSpin.textContent = SPIN_FRAMES[streamSpinIdx];
  }, 250);
 };

 const stopStreamBar = () => {
  if (streamMetaTimer) { clearInterval(streamMetaTimer); streamMetaTimer = null; }
  if (streamSpinTimer) { clearInterval(streamSpinTimer); streamSpinTimer = null; }
  streamBar.hidden = true;
 };

 const disarmKeys = () => {
  if (armTimer) { clearTimeout(armTimer); armTimer = null; }
  if (state.cancelArmed || state.clearArmed) {
   state.cancelArmed = false;
   state.clearArmed = false;
   renderStreamBar();
   updateSendBtn();
  }
 };

 const armKey = (kind, ms) => {
  if (armTimer) clearTimeout(armTimer);
  state.cancelArmed = kind === 'cancel';
  state.clearArmed = kind === 'clear';
  renderStreamBar();
  updateSendBtn();
  armTimer = setTimeout(disarmKeys, ms);
 };

 // Mid-turn message queue (replicates normal Qwen Code Desktop: Queue -> Send now / Edit / Delete / ↑ / Esc)
 let queueSeq = 0;
 const restoreQueueItemToInput = (item) => {
  if (!item) return;
  const existing = input.value.trim();
  input.value = existing ? (item.text ? `${item.text}
${existing}` : existing) : (item.text || '');
  if (Array.isArray(item.attachments) && item.attachments.length) {
   for (const att of item.attachments) {
    if (state.attachments.length < 6) state.attachments.push(att);
   }
   renderAttachments();
  }
  autoResize();
  updateSendBtn();
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
 };

 const renderQueue = () => {
  queueDock.replaceChildren();
  if (!state.queue.length) {
   queueDock.hidden = true;
   return;
  }
  queueDock.hidden = false;
  for (const item of state.queue) {
   const row = el('div', queueDock, 'qtc-q-row');
   const ic = el('span', row, 'qtc-q-icon');
   ic.append(ICONS.queued());
   const labelTxt = item.text || (item.attachments.length ? `[${item.attachments.length} attachment${item.attachments.length > 1 ? 's' : ''}]` : '');
   el('span', row, 'qtc-q-text', labelTxt);
   if (item.attachments.length) {
    const media = el('span', row, 'qtc-q-media');
    for (const att of item.attachments) {
     if (att.kind === 'image') {
      const im = el('img', media, 'qtc-q-img');
      im.src = att.data;
      im.alt = att.name;
      im.onclick = () => openLightbox(att.data);
     } else {
      const fc = el('span', media, 'qtc-q-file', att.name);
      fc.title = att.name;
     }
    }
   }
   el('span', row, 'qtc-q-state', 'Queued...');
   const acts = el('span', row, 'qtc-q-actions');

   const sendNowBtn = el('button', acts, 'qtc-q-act');
   sendNowBtn.type = 'button';
   sendNowBtn.title = 'Send queued message now. May interrupt the current response or tools.';
   sendNowBtn.setAttribute('aria-label', 'Send now');
   sendNowBtn.append(ICONS.sendNow(), el('span', null, '', 'Send now'));
   sendNowBtn.onclick = () => {
    const idx = state.queue.findIndex((q) => q.id === item.id);
    if (idx === -1) return;
    const [picked] = state.queue.splice(idx, 1);
    renderQueue();
    void runTurn(picked.text, picked.attachments, { interruptPrevious: state.running });
   };

   const editBtn = el('button', acts, 'qtc-q-act qtc-q-icon-only');
   editBtn.type = 'button';
   editBtn.title = 'Remove from queue and edit again';
   editBtn.setAttribute('aria-label', 'Edit');
   editBtn.append(ICONS.edit());
   editBtn.onclick = () => {
    const idx = state.queue.findIndex((q) => q.id === item.id);
    if (idx === -1) return;
    const [picked] = state.queue.splice(idx, 1);
    renderQueue();
    restoreQueueItemToInput(picked);
   };

   const delBtn = el('button', acts, 'qtc-q-act qtc-q-icon-only');
   delBtn.type = 'button';
   delBtn.title = 'Remove from queue';
   delBtn.setAttribute('aria-label', 'Delete');
   delBtn.append(ICONS.trash());
   delBtn.onclick = () => {
    const idx = state.queue.findIndex((q) => q.id === item.id);
    if (idx === -1) return;
    state.queue.splice(idx, 1);
    renderQueue();
    input.focus();
   };
  }
  el('div', queueDock, 'qtc-q-hint', 'Press ↑ to edit the latest queued message · Esc to clear queue');
 };

 // Stop active response or running command (without destroying the temporary session)
 let activeTurnSeq = 0;
 let activeMarkToolsStopped = null;
 const stopRunning = async (force = false) => {
  if (!state.running) return;
  state.stoppedExplicitly = true;
  disarmKeys();
  dismissApproval();
  try { activeMarkToolsStopped?.(); } catch {}
  const ac = state.abortController;
  if (ac) ac.abort();
  try { await apiPost({ sessionId: state.sessionId, interrupt: true, force: force === true }); } catch {}
 };
 stopBtn.onclick = () => void stopRunning(true);
 streamCancelBtn.onclick = () => { void stopRunning(true); input.focus(); };

 // Shift+Tab cycles approval modes & Esc mirrors normal Qwen priority (attached to document so focus never breaks Esc cancel!)
 const onGlobalKeyDown = (ev) => {
  if (!d.isConnected) return;
  const inside = d.contains(ev.target);
  if (inside) ev.stopPropagation();
  if (inside && ev.key === 'Tab' && ev.shiftKey && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
   ev.preventDefault();
   disarmKeys();
   const curId = state.approval === 'plan' ? (state.execApproval || 'default') : state.approval;
   const idx = EXEC_MODES.findIndex((x) => x.id === curId);
   const next = EXEC_MODES[(idx + 1) % EXEC_MODES.length];
   void setApprovalMode(next.id);
   showToast(`Approval mode → ${next.short}`);
   return;
  }
  if (ev.key !== 'Escape') {
   if (inside) disarmKeys();
   return;
  }
  if (ev.defaultPrevented || ev.isComposing || activePopover || activeApproval) return;
  if (state.queue.length > 0) {
   ev.preventDefault();
   state.queue.length = 0;
   renderQueue();
   disarmKeys();
   showToast('Queue cleared.');
   return;
  }
  const hasDraft = Boolean(input.value.trim() || state.attachments.length > 0);
  if (inside && hasDraft) {
   ev.preventDefault();
   if (state.clearArmed) {
    input.value = '';
    state.attachments.length = 0;
    renderAttachments();
    autoResize();
    disarmKeys();
   } else {
    armKey('clear', 500);
   }
   return;
  }
  if (state.running) {
   ev.preventDefault();
   if (state.cancelArmed) {
    void stopRunning(true);
   } else {
    armKey('cancel', 2000);
   }
  }
 };
 document.addEventListener('keydown', onGlobalKeyDown, true);

 // Run an actual turn (called immediately when idle, on auto-drain from queue, or on explicit "Send now")
 const runTurn = async (text, sentAttachments, { interruptPrevious = false } = {}) => {
  const wasInterrupting = Boolean(interruptPrevious && state.running);
  state.stoppedExplicitly = false;
  disarmKeys();
  if (wasInterrupting) {
   dismissApproval();
   if (state.abortController) {
    state.abortController.abort();
    state.abortController = null;
   }
  }

  closePopover();
  const mySeq = ++activeTurnSeq;
  const saveTurn={text,answer:'',thought:'',model:state.model,files:sentAttachments.slice(),stopped:true};
  saveTurns.push(saveTurn);
  state.running = true;
  state.statusHint = '';
  const controller = state.abortController = new AbortController();
  d.classList.add('qtc-has-msgs');
  welcome.hidden = true;
  newBtn.hidden = false;
  renderMemoryState();
  startStreamBar();
  updateSendBtn();
  input.focus();

  // Render user bubble with image thumbnails & file chips
  const userRow = el('div', thread, 'qtc-msg-user');
  if (sentAttachments.length) {
   const media = el('div', userRow, 'qtc-user-media');
   for (const att of sentAttachments) {
    if (att.kind === 'image') {
     const im = el('img', media, 'qtc-user-img');
     im.src = att.data;
     im.alt = att.name;
     im.onclick = () => openLightbox(att.data);
    } else {
     const fc = el('span', media, 'qtc-user-file');
     fc.append(ICONS.file(), el('span', null, '', att.name));
    }
   }
  }
  if (text) el('div', userRow, 'qtc-user-bubble', text);
  scroll.scrollTop = scroll.scrollHeight;

  // Chronological assistant turn container
  const turnEl = el('div', thread, 'qtc-turn');
  const turnStart = performance.now();
  let curThink = null;
  let curAnswer = null;
  let curCompaction = null;
  let prepPlaceholderCard = null;
  let fullAnswerText = '';
  let turnUsage = null;
  let turnModel = state.model;
  const toolCards = new Map();
  const completedTools = [];

  const markActiveToolsStopped = () => {
   for (const tc of toolCards.values()) {
    const st = tc.statusSpan.getAttribute('data-state');
    if (st === 'running' || st === 'preparing' || st === 'awaiting') {
     tc.setStatus('stopped', 'Stopped');
    }
   }
   if (curCompaction && curCompaction.active) {
    curCompaction.active = false;
    curCompaction.el.replaceChildren(el('span', null, '', 'Compaction stopped'));
   }
  };
  activeMarkToolsStopped = markActiveToolsStopped;

  const shouldStick = () => scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 120;
  const scrollDown = () => { scroll.scrollTop = scroll.scrollHeight; };

  const closeActiveThinking = () => {
   if (!curThink || curThink.closed) return;
   curThink.closed = true;
   if (curThink.timer) { clearInterval(curThink.timer); curThink.timer = null; }
   const secs = (performance.now() - curThink.start) / 1000;
   curThink.label.classList.remove('qtc-think-active');
   curThink.label.textContent = secs < 1 ? 'Thought briefly' : `Thought for ${fmtDuration(Math.max(1, Math.round(secs)))}`;
   curThink.wrap.setAttribute('data-open', 'false');
   curThink.body.hidden = true;
  };

  const ensureThinking = () => {
   if (curThink && !curThink.closed) return curThink;
   if (curAnswer) { curAnswer.flush(); curAnswer = null; }
   const wrap = el('div', turnEl, 'qtc-think');
   wrap.setAttribute('data-open', 'true');
   const hdr = el('button', wrap, 'qtc-think-hdr');
   hdr.type = 'button';
   hdr.append(ICONS.bulb());
   const label = el('span', hdr, 'qtc-think-active', 'Thinking…');
   const chev = el('span', hdr, 'qtc-think-chev');
   chev.append(ICONS.chevronRight());
   const body = el('div', wrap, 'qtc-think-body');
   hdr.onclick = () => {
    const open = wrap.getAttribute('data-open') === 'true';
    wrap.setAttribute('data-open', String(!open));
    body.hidden = open;
   };
   const start = performance.now();
   const timer = setInterval(() => {
    if (!d.isConnected) { clearInterval(timer); return; }
    const s = Math.max(1, Math.floor((performance.now() - start) / 1000));
    label.textContent = `Thinking ${fmtDuration(s)}…`;
   }, 1000);
   curThink = { wrap, hdr, label, body, start, timer, closed: false };
   return curThink;
  };

  const getOrCreateToolCard = (id, name, initialInput) => {
   let tc = toolCards.get(id);
   if (!tc && prepPlaceholderCard && prepPlaceholderCard.name === name && !prepPlaceholderCard.boundId) {
    tc = prepPlaceholderCard;
    prepPlaceholderCard = null;
    tc.boundId = true;
    toolCards.delete(tc.id);
    tc.id = id;
    toolCards.set(id, tc);
    tc.updateMeta(name, initialInput);
    tc.setStatus('running', 'Running…');
    return tc;
   }
   if (tc) return tc;
   closeActiveThinking();
   if (curAnswer) { curAnswer.flush(); curAnswer = null; }
   const card = el('div', turnEl, 'qtc-tool');
   const hdr = el('button', card, 'qtc-tool-hdr');
   hdr.type = 'button';
   const iconSpan = el('span', hdr, 'qtc-tool-icon');
   const titleSpan = el('span', hdr, 'qtc-tool-title');
   const subSpan = el('span', hdr, 'qtc-tool-sub');
   const statusSpan = el('span', hdr, 'qtc-tool-status');
   statusSpan.setAttribute('data-state', 'running');
   statusSpan.append(el('span', null, 'qtc-dot'), el('span', null, '', 'Running…'));
   const killBtn = el('button', hdr, 'qtc-tool-stop', 'Stop');
   killBtn.type = 'button';
   killBtn.title = 'Terminate this running command/task';
   killBtn.onclick = (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    void stopRunning(true);
   };
   const chev = el('span', hdr, 'qtc-think-chev');
   chev.append(ICONS.chevronRight());

   const detail = el('div', card, 'qtc-tool-detail');
   detail.hidden = true;
   el('div', detail, 'qtc-tool-detail-lbl', 'Input');
   const inPre = el('pre', detail, 'qtc-tool-pre', '');
   const outLbl = el('div', detail, 'qtc-tool-detail-lbl', 'Output');
   const outPre = el('pre', detail, 'qtc-tool-pre', '');
   outLbl.hidden = outPre.hidden = true;

   hdr.onclick = () => {
    detail.hidden = !detail.hidden;
    chev.style.transform = detail.hidden ? '' : 'rotate(90deg)';
   };

   tc = {
    id, name, boundId: true, start: performance.now(), rawJson: '', inputObj: initialInput || null,
    card, iconSpan, titleSpan, subSpan, statusSpan, killBtn, detail, inPre, outLbl, outPre,
    updateMeta(n, inp) {
     if (n) tc.name = n;
     if (inp && typeof inp === 'object') tc.inputObj = inp;
     const m = formatToolMeta(tc.name, tc.inputObj);
     iconSpan.replaceChildren(m.icon);
     titleSpan.textContent = m.title;
     subSpan.textContent = m.sub || '';
     if (tc.inputObj && Object.keys(tc.inputObj).length) {
      inPre.textContent = JSON.stringify(tc.inputObj, null, 2);
     }
    },
    setStatus(st, text) {
     statusSpan.setAttribute('data-state', st);
     killBtn.hidden = !(st === 'running' || st === 'preparing');
     if (st === 'running' || st === 'awaiting' || st === 'preparing') {
      statusSpan.replaceChildren(el('span', null, 'qtc-dot'), el('span', null, '', text));
     } else {
      statusSpan.replaceChildren(el('span', null, '', text));
     }
    },
    setOutput(content, isErr) {
     outLbl.hidden = outPre.hidden = false;
     outPre.textContent = content || (isErr ? 'Tool returned an error.' : 'Completed.');
     const dur = Math.max(0.1, (performance.now() - tc.start) / 1000).toFixed(1);
     tc.setStatus(isErr ? 'error' : 'done', isErr ? 'Error' : `Done · ${dur}s`);
    },
   };
   tc.updateMeta(name, initialInput);
   toolCards.set(id, tc);
   return tc;
  };

  let turnFailed = false;
  try {
   const replayFiles=[];
   let room=71*1024*1024-new Blob([JSON.stringify([sentAttachments,state.history,text])]).size;
   let skipped=false;
   for(let i=saveTurns.length-2;i>=0;i--){
    for(const file of [...saveTurns[i].files].reverse()){
     const size=new Blob([JSON.stringify(file)]).size+1;
     if(size>room){skipped=true;continue}
     room-=size;replayFiles.unshift(file);
    }
   }
   if(skipped)showToast('Some earlier files exceed the request limit. Reattach any you need for this answer.');
   const response = await apiPost({
    sessionId: state.sessionId,
    message: text,
    attachments: sentAttachments,
    previousFiles: replayFiles,
    history: state.history,
    personalized: state.personalized,
    skill: state.skill,
    model: state.model,
    effort: state.effort,
    approval: state.approval,
    workspaceCwd: state.workspaceCwd,
    interruptPrevious: wasInterrupting,
   }, { signal: controller.signal });

   if (!response.ok) {
    let errMsg = response.status===413?'Combined files and history exceed 72 MiB. Start a new Temporary Chat to send more files.':'Local request failed';
    try { errMsg = (await response.json()).error || errMsg; } catch {}
    throw Error(errMsg);
   }

   const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
   let buf = '';
   const handleEventLine = (line) => {
     if (!line.trim()) return;
     let ev;
     try { ev = JSON.parse(line); } catch { return; }
     if (ev.notice) showToast(ev.notice);
     if (typeof ev.statusHint === 'string') {
      state.statusHint = ev.statusHint;
      renderStreamBar();
      return;
     }
     if (ev.compaction) {
      closeActiveThinking();
      const info = ev.compaction;
      if (info.active) {
       if (!curCompaction || !curCompaction.active) {
        const box = el('div', turnEl, 'qtc-compaction');
        curCompaction = { el: box, start: performance.now(), active: true };
       }
       const estTok = Math.floor((Number(info.chars) || 0) / 4);
       const lbl = estTok > 0
        ? `Compacting conversation context… (~${estTok.toLocaleString()} tokens)`
        : 'Compacting conversation context…';
       curCompaction.el.replaceChildren(el('span', null, 'qtc-dot'), el('span', null, '', lbl));
      } else if (curCompaction && curCompaction.active) {
       curCompaction.active = false;
       const secs = Math.max(1, Math.round((performance.now() - curCompaction.start) / 1000));
       curCompaction.el.replaceChildren(el('span', null, '', `Compacted conversation context · ${fmtDuration(secs)}`));
      }
      return;
     }
     if (Array.isArray(ev.backgroundTasks)) {
      state.backgroundTasks = ev.backgroundTasks;
      renderBgBar();
      return;
     }
     if (ev.toolPreparing) {
      closeActiveThinking();
      const p = ev.toolPreparing;
      const cid = p.id || ('prep_' + p.name);
      const inp = p.filePath ? { file_path: p.filePath } : null;
      const tc = getOrCreateToolCard(cid, p.name, inp);
      if (!p.id) { tc.boundId = false; prepPlaceholderCard = tc; }
      if (inp) tc.updateMeta(p.name, inp);
      const verb = /^(write_file|edit|create_file|notebook_edit)$/i.test(p.name) ? 'Writing' : 'Preparing';
      const ch = Number(p.chars) || 0;
      tc.setStatus('preparing', ch > 0 ? `${verb}… ${ch.toLocaleString()} chars` : `${verb}…`);
      return;
     }
     if (ev.stopped) {
      state.stoppedExplicitly = true;
      markActiveToolsStopped();
      return;
     }
     if (ev.error) throw Error(ev.error);
     if (ev.session) {
      state.sessionId = ev.session;
      if (ev.model) turnModel = ev.model;
      if (typeof ev.notes === 'number') { state.notesCount = ev.notes; renderMemoryState(); }
      return;
     }
     if (ev.modeChanged?.mode) {
      state.approval = ev.modeChanged.mode;
      if (ev.modeChanged.mode !== 'plan') state.execApproval = ev.modeChanged.mode;
      renderModeBtn();
      return;
     }
     if (ev.thinkingStart) {
      ensureThinking();
      return;
     }
     if (ev.thought) {
      const th = ensureThinking();
      const follow = th.body.scrollHeight - th.body.scrollTop - th.body.clientHeight < 48;
      th.body.append(ev.thought);
      saveTurn.thought+=ev.thought;
      streamEstChars += ev.thought.length;
      if (follow) th.body.scrollTop = th.body.scrollHeight;
      return;
     }
     if (ev.thinkingStop) {
      closeActiveThinking();
      return;
     }
     if (ev.toolStart) {
      const tc = getOrCreateToolCard(ev.toolStart.id, ev.toolStart.name, ev.toolStart.input);
      if (tc.statusSpan.getAttribute('data-state') === 'preparing') {
       tc.start = performance.now();
       tc.updateMeta(ev.toolStart.name, ev.toolStart.input);
       tc.setStatus('running', 'Running…');
      }
      return;
     }
     if (ev.toolInput) {
      const tc = toolCards.get(ev.toolInput.id);
      if (tc) {
       tc.rawJson += ev.toolInput.partialJson;
       tc.inPre.textContent = tc.rawJson;
       try { tc.updateMeta(tc.name, JSON.parse(tc.rawJson)); } catch {}
      }
      return;
     }
     if (ev.toolCall) {
      const tc = getOrCreateToolCard(ev.toolCall.id, ev.toolCall.name, ev.toolCall.input);
      tc.updateMeta(ev.toolCall.name, ev.toolCall.input);
      return;
     }
     if (ev.toolProgress) {
      const tc = toolCards.get(ev.toolProgress.id);
      if (tc) {
       tc.outLbl.hidden = tc.outPre.hidden = false;
       tc.outPre.textContent = (tc.outPre.textContent ? tc.outPre.textContent + '\n' : '') + ev.toolProgress.content;
      }
      return;
     }
     if (ev.toolResult) {
      const tc = toolCards.get(ev.toolResult.id);
      if (tc) {
       tc.setOutput(ev.toolResult.content, ev.toolResult.isError);
       if (completedTools.length < 12) {
        const sub = tc.subSpan?.textContent ? ` (${tc.subSpan.textContent.slice(0, 80)})` : '';
        const outSnip = String(ev.toolResult.content || '').replace(/\s+/g, ' ').trim().slice(0, 180);
        completedTools.push(`${tc.name}${sub}: ${ev.toolResult.isError ? '[error] ' : ''}${outSnip || 'done'}`);
       }
      }
      return;
     }
     if (ev.question) {
      const tc = getOrCreateToolCard(ev.question.toolUseId || ev.question.id, 'ask_user_question', { questions: ev.question.questions });
      tc.setStatus('awaiting', 'Waiting for answer');
      showQuestionCard(ev.question);
      return;
     }
     if (ev.questionResolved) {
      const r = ev.questionResolved;
      if (activeApproval && (activeApproval.id === r.id || activeApproval.toolUseId === r.toolUseId)) {
       dismissApproval();
      }
      const tc = toolCards.get(r.toolUseId || r.id);
      if (tc) {
       if (r.outcome === 'answered') tc.setStatus('running', 'Answered · Continuing…');
       else tc.setStatus('rejected', 'Skipped');
      }
      return;
     }
     if (ev.review) {
      const tc = getOrCreateToolCard(ev.review.toolUseId || ev.review.id, ev.review.name, ev.review.input);
      tc.setStatus('awaiting', 'Awaiting approval');
      showApprovalCard(ev.review);
      return;
     }
     if (ev.approvalResolved) {
      const r = ev.approvalResolved;
      if (activeApproval && (activeApproval.id === r.id || activeApproval.toolUseId === r.toolUseId)) {
       dismissApproval();
      }
      const tc = toolCards.get(r.toolUseId || r.id);
      if (tc) {
       if (r.outcome === 'auto_approved') {
        tc.setStatus('running', 'Auto-approved · Running…');
        showToast(`Auto-approved ${r.name || 'tool'}`);
       } else if (r.outcome === 'allowed_once' || r.outcome === 'allowed_session') {
        tc.setStatus('running', 'Running…');
       } else {
        tc.setStatus('rejected', 'Rejected');
       }
      }
      return;
     }
     if (ev.text) {
      closeActiveThinking();
      if (!curAnswer) {
       curAnswer = createMarkdownBlock(turnEl);
       if (fullAnswerText && !fullAnswerText.endsWith('\n')) fullAnswerText += '\n\n';
      }
      curAnswer.append(ev.text);
      fullAnswerText += ev.text;
      saveTurn.answer=fullAnswerText;
      streamEstChars += ev.text.length;
      return;
     }
     if (ev.usage) {
      turnUsage = ev.usage;
      return;
     }
     if (ev.result) {
      if (ev.result.usage) turnUsage = ev.result.usage;
      if (ev.result.isError) throw Error(ev.result.text || 'Qwen Code could not complete the request.');
     }
   };
   for (;;) {
    const part = await reader.read();
    if (part.done) break;
    if (!d.isConnected) return;
    const stick = shouldStick();
    const lines = (buf + part.value).split('\n');
    buf = lines.pop();
    for (const line of lines) handleEventLine(line);
    if (stick) scrollDown();
   }
   if (buf.trim()) handleEventLine(buf);
   saveTurn.stopped=controller.signal.aborted||state.stoppedExplicitly;

   closeActiveThinking();
   if (curAnswer) curAnswer.flush();
   if (mySeq === activeTurnSeq) dismissApproval();

   if (state.stoppedExplicitly && !controller.signal.aborted) {
    markActiveToolsStopped();
    el('div', turnEl, 'qtc-meta-note', 'Stopped.');
   } else if (fullAnswerText) {
    state.history.push(
     { role: 'user', content: text || '[Attached files]' },
     { role: 'assistant', content: fullAnswerText }
    );
    const foot = el('div', turnEl, 'qtc-turn-foot');
    const copyBtn = el('button', foot, 'qtc-copy-btn');
    copyBtn.type = 'button';
    copyBtn.append(ICONS.copy(), el('span', null, '', 'Copy'));
    copyBtn.onclick = async () => {
     try { await navigator.clipboard.writeText(fullAnswerText); copyBtn.lastChild.textContent = 'Copied'; setTimeout(() => { copyBtn.lastChild.textContent = 'Copy'; }, 1400); } catch {}
    };
    const shortModel = String(turnModel || 'local').slice(0, 36);
    const elapsed = ((performance.now() - turnStart) / 1000).toFixed(1) + 's';
    const tokStr = turnUsage?.outputTokens ? ` · ${turnUsage.outputTokens} out` : '';
    el('span', foot, '', `${shortModel}${tokStr} · ${elapsed}`);
    if (turnUsage?.totalTokens) {
     state.lastUsage = turnUsage;
     metaNote.textContent = `${turnUsage.inputTokens.toLocaleString()} in · ${turnUsage.outputTokens.toLocaleString()} out`;
    }
   }
  } catch (err) {
   closeActiveThinking();
   if (curAnswer) curAnswer.flush();
   if (mySeq === activeTurnSeq) dismissApproval();
   if (!d.isConnected) return;
   if (controller.signal.aborted || state.stoppedExplicitly) {
    markActiveToolsStopped();
    const partialParts = [];
    if (completedTools.length) partialParts.push('[Completed tools before interrupt: ' + completedTools.join(' | ') + ']');
    if (fullAnswerText) partialParts.push(fullAnswerText);
    const interruptedSummary = (partialParts.length ? partialParts.join('\n') + '\n' : '') + '[Interrupted by user — continue directly from the next user message without repeating completed work.]';
    if (text || sentAttachments.length || partialParts.length) {
     state.history.push(
      { role: 'user', content: text || '[Attached files]' },
      { role: 'assistant', content: interruptedSummary }
     );
    }
    el('div', turnEl, 'qtc-meta-note', mySeq !== activeTurnSeq ? 'Interrupted by new message.' : 'Stopped.');
   } else {
    turnFailed = true;
    el('div', turnEl, 'qtc-err-banner', String(err?.message || err).slice(0, 240));
   }
  } finally {
   if (mySeq === activeTurnSeq) {
    activeMarkToolsStopped = null;
    const autoNext = d.isConnected && !controller.signal.aborted && !state.stoppedExplicitly && !turnFailed && state.queue.length > 0;
    state.running = false;
    state.statusHint = '';
    state.abortController = null;
    disarmKeys();
    stopStreamBar();
    if (d.isConnected) {
     renderMemoryState();
     updateSendBtn();
     if (autoNext) {
      const nextItem = state.queue.shift();
      renderQueue();
      if (nextItem) void runTurn(nextItem.text, nextItem.attachments, { interruptPrevious: false });
     } else {
      input.focus();
     }
    }
   }
  }
 };

 // Submit handler: when idle sends immediately; when running queues cleanly just like normal Qwen Code!
 const submit = () => {
  const text = input.value.trim();
  const sentAttachments = state.attachments.slice();
  if (!text && !sentAttachments.length) return;
  input.value = '';
  state.attachments.length = 0;
  renderAttachments();
  autoResize();
  if (state.running) {
   state.queue.push({ id: ++queueSeq, text, attachments: sentAttachments });
   renderQueue();
   updateSendBtn();
   input.focus();
   return;
  }
  void runTurn(text, sentAttachments, { interruptPrevious: false });
 };

 sendBtn.onclick = () => {
  const hasDraft = Boolean(input.value.trim() || state.attachments.length > 0);
  if (state.running && !hasDraft) {
   void stopRunning(true);
   return;
  }
  submit();
 };
 input.addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
   ev.preventDefault();
   if (input.value.trim() || state.attachments.length > 0) submit();
  } else if (ev.key === 'ArrowUp' && !ev.shiftKey && !ev.ctrlKey && !ev.altKey && !ev.metaKey && !activePopover && !activeApproval) {
   if (!input.value.trim() && state.attachments.length === 0 && state.queue.length > 0) {
    ev.preventDefault();
    const last = state.queue.pop();
    renderQueue();
    restoreQueueItemToInput(last);
   }
  }
 });

 // Initial render & load catalog from server
 const onBravePermChange = () => renderBravePermBtn();
 const onStrictToolsChange = () => renderStrictBtn();
 if (VEIL_BROWSER_ENABLED) getQwenBrowserPermListeners().add(onBravePermChange);
 if (VEIL_STRICT_ENABLED) getQwenStrictToolsListeners().add(onStrictToolsChange);
 renderModeBtn();
 if (VEIL_BROWSER_ENABLED) renderBravePermBtn();
 if (VEIL_STRICT_ENABLED) renderStrictBtn();
 renderModelBtn();
 renderWsBtn();
 renderSkillBtn();
 renderMemoryState();
 updateSendBtn();
 if (VEIL_BROWSER_ENABLED) void qwenBrowserPermCall('status');
 if (VEIL_STRICT_ENABLED) void qwenStrictToolsCall('status');

 const loadCatalog = async () => {
  try {
   const r = await apiPost({ catalog: true });
   if (!r.ok || !d.isConnected) return;
   const info = await r.json();
   if (Array.isArray(info.models) && info.models.length) state.models = info.models;
   if (Array.isArray(info.skills)) state.skills = info.skills;
   if (Array.isArray(info.workspaces)) state.workspaces = info.workspaces;
   if (!state.userSetModel) {
    if (info.current && state.models.some((m) => m.id === info.current)) state.model = info.current;
    else if (state.models.length && (!state.model || !state.models.some((m) => m.id === state.model))) state.model = state.models[0].id;
   }
   if (!state.userSetEffort && info.defaultEffort && (info.defaultEffort === 'off' || EFFORT_MODES.some((e) => e.id === info.defaultEffort))) {
    state.effort = info.defaultEffort;
    if (info.defaultEffort !== 'off') state.lastOnEffort = info.defaultEffort;
   }
   if (!state.userSetApproval && info.defaultApproval && APPROVAL_MODES.some((m) => m.id === info.defaultApproval)) {
    state.approval = info.defaultApproval;
    if (info.defaultApproval !== 'plan') state.execApproval = info.defaultApproval;
   }
   renderModeBtn();
   renderModelBtn();
   renderWsBtn();
   renderSkillBtn();
  } catch {}
 };

 normal.before(d);
 void loadCatalog();
 input.focus();
}
