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

/* Publication-grade KaTeX display/inline styling & LaTeX delimiter normalizer (\[...\], \(...\), bare math envs). */
if (typeof document !== 'undefined' && !document.getElementById('veil-math-css')) {
 const mst = document.createElement('style');
 mst.id = 'veil-math-css';
 mst.textContent = [
  '.katex{font-size:1.09em!important}',
  '.katex-display{display:block!important;margin:1.25em 0!important;padding:.45em .5em!important;text-align:center!important;overflow-x:auto!important;overflow-y:hidden!important}',
  '.katex-display>.katex{display:block!important;font-size:1.28em!important;line-height:1.35!important;text-align:center!important;white-space:nowrap}',
  '.katex-display>.katex>.katex-html{display:block!important;position:relative!important}',
  '.katex-display>.katex>.katex-html>.katex-tag{position:absolute!important;right:.25em!important}',
 ].join('');
 (document.head || document.documentElement).appendChild(mst);
}

function veilNormalizeMath(src) {
 if (typeof src !== 'string' || (!src.includes('\\') && !src.includes('$$'))) return src;
 const n = src.length;
 let out = '';
 let i = 0;
 const isEscaped = (pos) => {
  let bs = 0;
  for (let k = pos - 1; k >= 0 && src[k] === '\\'; k--) bs++;
  return (bs & 1) === 1;
 };
 const atLineStart = (pos) => pos === 0 || src[pos - 1] === '\n';
 const emitDisplay = (inner, afterPos) => {
  const body = inner.trim();
  if (!body) return false;
  if (out.length > 0 && !out.endsWith('\n')) out += '\n';
  out += '$$\n' + body + '\n$$';
  if (afterPos < n && src[afterPos] !== '\n') out += '\n';
  return true;
 };
 const BARE_ENV_RE = /^\\begin\{(equation\*?|align\*?|aligned|gather\*?|multline\*?|cases)\}/;

 while (i < n) {
  if (atLineStart(i)) {
   let sp = i;
   while (sp < n && sp - i < 3 && src[sp] === ' ') sp++;
   const ch = src[sp];
   if (ch === '`' || ch === '~') {
    let fLen = 0;
    while (sp + fLen < n && src[sp + fLen] === ch) fLen++;
    if (fLen >= 3) {
     const nl = src.indexOf('\n', sp + fLen);
     if (nl === -1) { out += src.slice(i); break; }
     let pos = nl + 1;
     let end = n;
     while (pos < n) {
      let cs = pos;
      while (cs < n && cs - pos < 3 && src[cs] === ' ') cs++;
      let cf = 0;
      while (cs + cf < n && src[cs + cf] === ch) cf++;
      const cnl = src.indexOf('\n', cs + cf);
      const lineEnd = cnl === -1 ? n : cnl;
      if (cf >= fLen && src.slice(cs + cf, lineEnd).trim() === '') {
       end = cnl === -1 ? n : cnl + 1;
       break;
      }
      pos = cnl === -1 ? n : cnl + 1;
     }
     out += src.slice(i, end);
     i = end;
     continue;
    }
   }
  }

  if (src[i] === '`') {
   let ticks = 0;
   while (i + ticks < n && src[i + ticks] === '`') ticks++;
   const closeTok = '`'.repeat(ticks);
   let search = i + ticks;
   let closeIdx = -1;
   while (search < n) {
    const found = src.indexOf(closeTok, search);
    if (found === -1) break;
    if ((found === i + ticks || src[found - 1] !== '`') && src[found + ticks] !== '`') {
     closeIdx = found;
     break;
    }
    search = found + 1;
   }
   if (closeIdx !== -1) {
    out += src.slice(i, closeIdx + ticks);
    i = closeIdx + ticks;
    continue;
   }
   out += closeTok;
   i += ticks;
   continue;
  }

  if (src[i] === '$' && src[i + 1] === '$' && !isEscaped(i)) {
   let j = i + 2;
   let closeIdx = -1;
   while (j < n - 1) {
    if (src[j] === '$' && src[j + 1] === '$' && !isEscaped(j)) { closeIdx = j; break; }
    j++;
   }
   if (closeIdx !== -1 && emitDisplay(src.slice(i + 2, closeIdx), closeIdx + 2)) {
    i = closeIdx + 2;
    continue;
   }
   out += '$$';
   i += 2;
   continue;
  }

  if (src[i] === '$' && src[i + 1] !== '$' && !isEscaped(i)) {
   const nextCh = src[i + 1] || '';
   if (nextCh && nextCh !== ' ' && nextCh !== '\t' && nextCh !== '\n') {
    let j = i + 1;
    let closeIdx = -1;
    while (j < n) {
     if (src[j] === '\n' && src[j + 1] === '\n') break;
     if (src[j] === '$' && src[j + 1] !== '$' && !isEscaped(j)) {
      if (src[j - 1] !== ' ' && src[j - 1] !== '\t') { closeIdx = j; break; }
     }
     j++;
    }
    if (closeIdx !== -1) {
     const inner = src.slice(i + 1, closeIdx);
     const looksCurrency = /^\d[\d,.]*\s+/.test(inner) && !/[\\^_{}=<>+\-*/]/.test(inner);
     if (!looksCurrency) {
      out += src.slice(i, closeIdx + 1);
      i = closeIdx + 1;
      continue;
     }
    }
   }
   out += '$';
   i += 1;
   continue;
  }

  if (src[i] === '\\' && src[i + 1] === '[' && !isEscaped(i)) {
   let j = i + 2;
   let closeIdx = -1;
   while (j < n - 1) {
    if (src[j] === '\\' && src[j + 1] === ']' && !isEscaped(j)) { closeIdx = j; break; }
    j++;
   }
   if (closeIdx !== -1 && emitDisplay(src.slice(i + 2, closeIdx), closeIdx + 2)) {
    i = closeIdx + 2;
    continue;
   }
   out += '\\[';
   i += 2;
   continue;
  }

  if (src[i] === '\\' && src[i + 1] === '(' && !isEscaped(i)) {
   let j = i + 2;
   let closeIdx = -1;
   while (j < n - 1) {
    if (src[j] === '\n' && src[j + 1] === '\n') break;
    if (src[j] === '\\' && src[j + 1] === ')' && !isEscaped(j)) { closeIdx = j; break; }
    j++;
   }
   if (closeIdx !== -1) {
    const body = src.slice(i + 2, closeIdx).trim();
    if (body) {
     out += '$' + body + '$';
     i = closeIdx + 2;
     continue;
    }
   }
   out += '\\(';
   i += 2;
   continue;
  }

  if (src[i] === '\\' && src.startsWith('\\begin{', i) && !isEscaped(i)) {
   const m = BARE_ENV_RE.exec(src.slice(i, i + 40));
   if (m) {
    const endTag = '\\end{' + m[1] + '}';
    const endIdx = src.indexOf(endTag, i + m[0].length);
    if (endIdx !== -1) {
     const fullEnd = endIdx + endTag.length;
     if (emitDisplay(src.slice(i, fullEnd), fullEnd)) {
      i = fullEnd;
      continue;
     }
    }
   }
  }

  out += src[i++];
 }
 return out;
}

/* Inline Interactive Widgets for Qwen Veil:
   - ```simulation / ```widget / ```interactive : offline-sandboxed HTML/CSS/Canvas/SVG/JS simulations
   - ```quiz / ```test                          : interactive single/multi-choice quiz cards with KaTeX
   - ```flashcards / ```cards                   : interactive flip-card study decks with mastery tracking
   - ```svg                                     : script-disabled inline SVG diagram viewer with zoom/backdrop */
if (typeof document !== 'undefined' && !document.getElementById('veil-widgets-css')) {
 const wst = document.createElement('style');
 wst.id = 'veil-widgets-css';
 wst.textContent = `
.veil-w-card{margin:14px 0;border:1px solid var(--border,#2f313a);border-radius:12px;background:color-mix(in srgb,var(--card,var(--background,#141418)) 96%,var(--foreground,#fff) 4%);overflow:hidden;box-shadow:0 4px 18px rgba(0,0,0,.16);font-family:var(--font-sans,system-ui,-apple-system,sans-serif)}
.veil-w-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 12px;border-bottom:1px solid var(--border,#2f313a);background:color-mix(in srgb,var(--secondary,#1f2028) 65%,transparent);flex-wrap:wrap}
.veil-w-title-wrap{display:flex;align-items:center;gap:8px;min-width:0;flex:1}
.veil-w-title{font-size:12.5px;font-weight:600;color:var(--foreground,#f4f4f6);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.veil-w-pill{font-size:10.5px;font-weight:500;padding:2px 7px;border-radius:999px;border:1px solid var(--border,#2f313a);color:var(--muted-foreground,#a1a1aa);background:color-mix(in srgb,var(--background,#121216) 75%,transparent);white-space:nowrap}
.veil-w-actions{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.veil-w-btn{display:inline-flex;align-items:center;gap:4px;height:26px;padding:0 9px;border-radius:7px;border:1px solid var(--border,#2f313a);background:transparent;color:var(--muted-foreground,#a1a1aa);font:500 11.5px var(--font-sans,system-ui,sans-serif);cursor:pointer;white-space:nowrap;transition:background .12s,color .12s,border-color .12s}
.veil-w-btn:hover:not(:disabled){background:var(--accent,#272834);color:var(--foreground,#fafafa)}
.veil-w-btn[data-active="true"]{background:color-mix(in srgb,var(--primary,#a78bfa) 18%,transparent);color:var(--foreground,#fafafa);border-color:color-mix(in srgb,var(--primary,#a78bfa) 50%,var(--border,#2f313a))}
.veil-w-btn:disabled{opacity:.42;cursor:default}
.veil-w-primary{background:var(--primary,#8b5cf6);color:var(--primary-foreground,#fff);border-color:transparent}
.veil-w-primary:hover:not(:disabled){opacity:.92;background:var(--primary,#8b5cf6);color:var(--primary-foreground,#fff)}
.veil-w-iframe{display:block;width:100%;border:0;background:transparent}
.veil-w-code{margin:0;padding:12px 14px;max-height:420px;overflow:auto;font:12px/1.55 var(--font-mono,ui-monospace,Consolas,monospace);color:var(--foreground,#e4e4e7);background:color-mix(in srgb,var(--background,#0e0e12) 92%,#000 8%);white-space:pre;tab-size:2}
.veil-w-streaming{display:flex;align-items:center;gap:10px;padding:18px 16px;color:var(--muted-foreground,#a1a1aa);font-size:13px}
.veil-w-spin{width:15px;height:15px;border-radius:50%;border:2px solid var(--border,#333);border-top-color:var(--foreground,#eee);animation:veil-w-rot .75s linear infinite;flex-shrink:0}
@keyframes veil-w-rot{to{transform:rotate(360deg)}}
.veil-w-modal{position:fixed;inset:0;z-index:2147483645;background:rgba(0,0,0,.72);backdrop-filter:blur(4px);display:flex;align-items:center;justify-content:center;padding:20px}
.veil-w-modal-inner{width:min(1180px,94vw);height:min(860px,88vh);display:flex;flex-direction:column;border-radius:14px;border:1px solid var(--border,#333);background:var(--background,#121216);overflow:hidden;box-shadow:0 24px 64px rgba(0,0,0,.6)}
.veil-w-body{padding:16px 18px}
.veil-w-prog-track{height:4px;background:color-mix(in srgb,var(--border,#2f313a) 80%,transparent);overflow:hidden}
.veil-w-prog-fill{height:100%;background:var(--primary,#8b5cf6);transition:width .22s ease}
.veil-w-qtext{font-size:15px;font-weight:500;line-height:1.55;color:var(--foreground,#fafafa);margin-bottom:14px}
.veil-w-qtext p:first-child,.veil-w-opt-text p:first-child,.veil-w-expl p:first-child,.veil-w-fc-content p:first-child{margin-top:0}
.veil-w-qtext p:last-child,.veil-w-opt-text p:last-child,.veil-w-expl p:last-child,.veil-w-fc-content p:last-child{margin-bottom:0}
.veil-w-opts{display:flex;flex-direction:column;gap:8px}
.veil-w-opt{display:flex;align-items:flex-start;gap:10px;width:100%;padding:10px 12px;border-radius:10px;border:1px solid var(--border,#2f313a);background:color-mix(in srgb,var(--background,#121216) 70%,transparent);color:var(--foreground,#f4f4f6);text-align:left;cursor:pointer;font-size:13.5px;line-height:1.45;transition:background .12s,border-color .12s,transform .08s}
.veil-w-opt:hover:not(:disabled){background:color-mix(in srgb,var(--accent,#272834) 70%,transparent);border-color:color-mix(in srgb,var(--primary,#8b5cf6) 45%,var(--border,#2f313a))}
.veil-w-opt:disabled{cursor:default}
.veil-w-opt[data-state="selected"]{border-color:var(--primary,#8b5cf6);background:color-mix(in srgb,var(--primary,#8b5cf6) 14%,transparent)}
.veil-w-opt[data-state="correct"]{border-color:#22c55e;background:color-mix(in srgb,#22c55e 14%,transparent)}
.veil-w-opt[data-state="wrong"]{border-color:#ef4444;background:color-mix(in srgb,#ef4444 14%,transparent)}
.veil-w-opt-key{width:24px;height:24px;border-radius:6px;border:1px solid var(--border,#3b3d4a);display:inline-flex;align-items:center;justify-content:center;font-size:11.5px;font-weight:700;flex-shrink:0;color:var(--muted-foreground,#a1a1aa);margin-top:1px}
.veil-w-opt[data-state="correct"] .veil-w-opt-key{background:#22c55e;color:#052e16;border-color:#22c55e}
.veil-w-opt[data-state="wrong"] .veil-w-opt-key{background:#ef4444;color:#fff;border-color:#ef4444}
.veil-w-opt[data-state="selected"] .veil-w-opt-key{background:var(--primary,#8b5cf6);color:#fff;border-color:var(--primary,#8b5cf6)}
.veil-w-opt-text{flex:1;min-width:0}
.veil-w-expl{margin-top:12px;padding:11px 13px;border-radius:10px;border:1px solid var(--border,#2f313a);background:color-mix(in srgb,var(--secondary,#1d1e26) 80%,transparent);font-size:13px;line-height:1.5;color:var(--foreground,#e4e4e7)}
.veil-w-expl[data-tone="ok"]{border-color:color-mix(in srgb,#22c55e 45%,var(--border,#2f313a))}
.veil-w-expl[data-tone="bad"]{border-color:color-mix(in srgb,#ef4444 45%,var(--border,#2f313a))}
.veil-w-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:14px;padding-top:12px;border-top:1px solid var(--border,#2f313a);flex-wrap:wrap}
.veil-w-dots{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.veil-w-dot{width:24px;height:24px;border-radius:999px;border:1px solid var(--border,#333);background:transparent;color:var(--muted-foreground,#a1a1aa);font-size:11px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;justify-content:center}
.veil-w-dot[data-cur="true"]{border-color:var(--primary,#8b5cf6);color:var(--foreground,#fff);box-shadow:0 0 0 2px color-mix(in srgb,var(--primary,#8b5cf6) 28%,transparent)}
.veil-w-dot[data-res="ok"]{background:color-mix(in srgb,#22c55e 22%,transparent);border-color:#22c55e;color:#4ade80}
.veil-w-dot[data-res="bad"]{background:color-mix(in srgb,#ef4444 22%,transparent);border-color:#ef4444;color:#f87171}
.veil-w-fc-stage{min-height:190px;padding:24px 22px;border-radius:12px;border:1px solid var(--border,#2f313a);background:color-mix(in srgb,var(--background,#111217) 84%,var(--primary,#8b5cf6) 4%);cursor:pointer;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;position:relative;transition:border-color .15s,background .15s;user-select:none}
.veil-w-fc-stage:hover{border-color:color-mix(in srgb,var(--primary,#8b5cf6) 55%,var(--border,#2f313a))}
.veil-w-fc-stage[data-flipped="true"]{background:color-mix(in srgb,var(--secondary,#1d1e26) 86%,var(--primary,#8b5cf6) 6%)}
.veil-w-fc-label{position:absolute;top:10px;left:14px;font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted-foreground,#9ca3af)}
.veil-w-fc-tap{position:absolute;bottom:10px;right:14px;font-size:11px;color:var(--muted-foreground,#9ca3af);opacity:.8}
.veil-w-fc-content{font-size:15.5px;line-height:1.55;color:var(--foreground,#fafafa);max-width:640px;width:100%;padding:12px 0;user-select:text}
.veil-w-svg-wrap{display:flex;align-items:center;justify-content:center;overflow:auto;padding:12px;min-height:180px;max-height:560px}
 `;
 (document.head || document.documentElement).appendChild(wst);
}

const VEIL_SIM_LANGS = new Set(['simulation', 'sim', 'widget', 'interactive', 'interactive-html', 'html-widget', 'live-html']);
const VEIL_QUIZ_LANGS = new Set(['quiz', 'test', 'mcq']);
const VEIL_CARD_LANGS = new Set(['flashcards', 'flashcard', 'cards']);
const VEIL_SIM_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; script-src 'unsafe-inline' data:; style-src 'unsafe-inline' data:; img-src data: blob:; font-src data:; media-src data:; frame-src 'none';";
const VEIL_SVG_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'unsafe-inline'; img-src data:;";

const VEIL_OFFLINE_LIBS = {
 three: {
  file: 'three.min.js', label: 'Three.js',
  cdnRe: /<script\b[^>]*\bsrc\s*=\s*["'][^"']*(?:three(?:\.min|\.module|\.cjs)?\.js|OrbitControls\.js|\/three(?:@[^/"']+)?\/?)[^"']*["'][^>]*>\s*<\/script>/gi,
  usageRe: /\bTHREE\s*\./,
 },
 d3: {
  file: 'd3.min.js', label: 'D3.js',
  cdnRe: /<script\b[^>]*\bsrc\s*=\s*["'][^"']*\/d3(?:\.v\d+|@[^/"']+)?(?:\/[^"']*)?(?:\.min)?\.js[^"']*["'][^>]*>\s*<\/script>/gi,
  usageRe: /\bd3\s*\./,
 },
 chart: {
  file: 'chart.min.js', label: 'Chart.js',
  cdnRe: /<script\b[^>]*\bsrc\s*=\s*["'][^"']*chart(?:\.js|@[^/"']+|\.umd|\.min)[^"']*["'][^>]*>\s*<\/script>/gi,
  usageRe: /\bnew\s+Chart\s*\(/,
 },
 matter: {
  file: 'matter.min.js', label: 'Matter.js',
  cdnRe: /<script\b[^>]*\bsrc\s*=\s*["'][^"']*matter(?:-js|@[^/"']+|\.min)[^"']*["'][^>]*>\s*<\/script>/gi,
  usageRe: /\bMatter\s*\./,
 },
 lucide: {
  file: 'lucide.min.js', label: 'Lucide',
  cdnRe: /<script\b[^>]*\bsrc\s*=\s*["'][^"']*lucide[^"']*["'][^>]*>\s*<\/script>/gi,
  usageRe: /\blucide\s*\./,
 },
};
const VEIL_LIB_ALIASES = { 'three.js': 'three', threejs: 'three', 'd3.js': 'd3', d3js: 'd3', 'chart.js': 'chart', chartjs: 'chart', 'matter.js': 'matter', 'matter-js': 'matter', matterjs: 'matter', 'lucide-icons': 'lucide' };
const veilLibCache = new Map();

function veilDetectSimLibs(code) {
 const s = String(code || '');
 const found = new Set();
 const mComment = /<!--\s*libs?\s*:\s*([^-]{1,160})-->/i.exec(s);
 if (mComment) {
  for (const raw of mComment[1].split(/[,\s]+/)) {
   const k = raw.trim().toLowerCase();
   const key = VEIL_OFFLINE_LIBS[k] ? k : VEIL_LIB_ALIASES[k];
   if (key) found.add(key);
  }
 }
 for (const [key, cfg] of Object.entries(VEIL_OFFLINE_LIBS)) {
  cfg.cdnRe.lastIndex = 0;
  if (cfg.cdnRe.test(s) || cfg.usageRe.test(s)) found.add(key);
  cfg.cdnRe.lastIndex = 0;
 }
 return [...found];
}

async function veilLoadOfflineLib(key) {
 const cfg = VEIL_OFFLINE_LIBS[key];
 if (!cfg) return '';
 if (veilLibCache.has(key)) return veilLibCache.get(key);
 const url = (typeof location !== 'undefined' ? location.origin : '') + '/assets/veil-libs/' + cfg.file;
 const p = fetch(url, { cache: 'no-cache' })
  .then(async (r) => {
   if (!r.ok) return '';
   const ct = (r.headers?.get?.('content-type') || '').toLowerCase();
   if (ct.includes('text/html')) return '';
   const txt = await r.text();
   if (!txt || /^\s*</.test(txt)) return '';
   return txt;
  })
  .catch(() => '');
 veilLibCache.set(key, p);
 p.then((txt) => { if (!txt && veilLibCache.get(key) === p) veilLibCache.delete(key); });
 return p;
}

function veilRichText(text) {
 const s = String(text ?? '');
 if (!s) return null;
 if (typeof VEIL_RICH_MD === 'function' || (typeof VEIL_RICH_MD === 'object' && VEIL_RICH_MD)) {
  return VEIL_JSX.jsx(VEIL_RICH_MD, { content: s, tableMode: 'basic' });
 }
 return s;
}

function veilCopyText(text, setCopied) {
 try {
  navigator.clipboard?.writeText?.(String(text || '')).then(() => {
   setCopied(true);
   setTimeout(() => setCopied(false), 1400);
  }).catch(() => {});
 } catch {}
}

// Repair single-backslash LaTeX macros inside JSON strings (e.g. "\frac", "\times", "\sqrt", "\theta", "\boxed")
// without disturbing already-escaped "\\frac", real newlines "\n", quotes "\"", or unicode "\uXXXX".
function veilRepairJsonLatex(s) {
 const LATEX_TRN_RE = /^(?:times|theta|tan|tanh|tau|text|textbf|textit|textrm|texttt|tfrac|tilde|to|top|tag|triangle|therefore|right|rightarrow|Rightarrow|rho|rangle|rceil|rfloor|rm|neq|ne|nabla|neg|not|notin|nu|nless|ngtr|nmid)(?![A-Za-z])/;
 let out = '';
 let inStr = false;
 for (let i = 0; i < s.length; i++) {
  const ch = s[i];
  if (!inStr) {
   if (ch === '"') inStr = true;
   out += ch;
   continue;
  }
  if (ch === '"') {
   inStr = false;
   out += ch;
   continue;
  }
  if (ch === '\\' && i + 1 < s.length) {
   const nx = s[i + 1];
   if (nx === '\\' || nx === '"' || nx === '/') {
    out += '\\' + nx;
    i++;
    continue;
   }
   if (nx === 'u' && /^[0-9a-fA-F]{4}/.test(s.slice(i + 2, i + 6))) {
    out += s.slice(i, i + 6);
    i += 5;
    continue;
   }
   // Never treat \b or \f in quiz/flashcard text as ASCII backspace/formfeed; always LaTeX (\boxed, \beta, \begin, \frac)
   if (nx === 'b' || nx === 'f') {
    out += '\\\\' + nx;
    i++;
    continue;
   }
   if (nx === 't' || nx === 'r' || nx === 'n') {
    if (LATEX_TRN_RE.test(s.slice(i + 1, i + 20))) {
     out += '\\\\' + nx;
     i++;
     continue;
    }
    out += '\\' + nx;
    i++;
    continue;
   }
   // Any other single-escaped char (\s, \l, \a, \c, \i, \m, \p, \(, \), \[, \], etc.) is invalid JSON -> double-escape it
   out += '\\\\' + nx;
   i++;
   continue;
  }
  out += ch;
 }
 return out;
}

function veilParseLooseJson(raw) {
 const s = String(raw || '').trim();
 if (!s) return null;
 const stripped = s.replace(/^```[a-z0-9_-]*\s*/i, '').replace(/\s*```$/, '');
 const repaired = veilRepairJsonLatex(stripped);
 for (const cand of [repaired, repaired.replace(/,\s*([}\]])/g, '$1'), stripped, stripped.replace(/,\s*([}\]])/g, '$1')]) {
  try { return JSON.parse(cand); } catch {}
 }
 return null;
}

function veilExtractHtmlTitle(code, fallback) {
 const mTitle = /<title[^>]*>([^<]{1,80})<\/title>/i.exec(code);
 if (mTitle && mTitle[1].trim()) return mTitle[1].trim();
 const mComment = /<!--\s*title\s*:\s*([^-]{1,80})-->/i.exec(code);
 if (mComment && mComment[1].trim()) return mComment[1].trim();
 const mH = /<h[1-3][^>]*>([^<]{1,80})<\/h[1-3]>/i.exec(code);
 if (mH && mH[1].trim()) return mH[1].trim();
 return fallback;
}

function veilBuildSandboxedSimDoc(rawCode, wid, isDark, libBundles = []) {
 let stripped = String(rawCode || '')
  .replace(/<meta\b(?=[^>]*\bhttp-equiv\s*=\s*["']?(?:Content-Security-Policy|refresh)["']?)[^>]*>/gi, '')
  .replace(/<base\b[^>]*>/gi, '');
 // Strip external CDN <script src="http..."> and <link rel="stylesheet" href="http..."> (replaced by local offline libs when known)
 for (const cfg of Object.values(VEIL_OFFLINE_LIBS)) {
  cfg.cdnRe.lastIndex = 0;
  stripped = stripped.replace(cfg.cdnRe, '');
  cfg.cdnRe.lastIndex = 0;
 }
 stripped = stripped
  .replace(/<script\b[^>]*\bsrc\s*=\s*["']https?:\/\/[^"']*["'][^>]*>\s*<\/script>/gi, '')
  .replace(/<link\b[^>]*\bhref\s*=\s*["']https?:\/\/[^"']*["'][^>]*>/gi, '');

 const themeCss = isDark
  ? ':root{color-scheme:dark;--bg:#121318;--surface:#1a1c24;--card:#1e202b;--fg:#f4f4f6;--muted:#a1a1aa;--border:#2e3140;--accent:#8b5cf6;--accent-soft:rgba(139,92,246,.18);--success:#22c55e;--danger:#ef4444}'
  : ':root{color-scheme:light;--bg:#f8f9fb;--surface:#ffffff;--card:#ffffff;--fg:#18181b;--muted:#64748b;--border:#e2e8f0;--accent:#6d28d9;--accent-soft:rgba(109,40,217,.12);--success:#16a34a;--danger:#dc2626}';
 const baseCss = themeCss + 'html,body{margin:0;padding:0;height:auto;min-height:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;overflow-x:hidden}*,*::before,*::after{box-sizing:border-box}button,select,input{font:inherit;color:inherit}button{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:6px 12px;cursor:pointer}button:hover{border-color:var(--accent)}input[type="range"]{accent-color:var(--accent)}canvas,svg{max-width:100%}#veil-sim-err{display:none;position:fixed;left:10px;right:10px;bottom:10px;z-index:99999;padding:8px 12px;border-radius:8px;border:1px solid #ef4444;background:rgba(30,14,18,.94);color:#fca5a5;font:12px/1.4 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}';
 const pauseShim = `<script>(function(){var id=${JSON.stringify(wid)};var origRaf=window.requestAnimationFrame?window.requestAnimationFrame.bind(window):null;var origCaf=window.cancelAnimationFrame?window.cancelAnimationFrame.bind(window):null;var origSI=window.setInterval?window.setInterval.bind(window):null;var origNow=(window.performance&&window.performance.now)?window.performance.now.bind(window.performance):function(){return Date.now();};var paused=false,pauseAt=0,pausedMs=0,nextId=1;var rafQ=new Map(),activeRaf=new Map();function runQueued(fid,cb){if(!origRaf)return;var hid=origRaf(function(ts){activeRaf.delete(fid);if(paused){rafQ.set(fid,cb);return;}cb(Math.max(0,ts-pausedMs));});activeRaf.set(fid,hid);}if(origRaf){window.requestAnimationFrame=function(cb){if(typeof cb!=='function')return 0;var fid=nextId++;if(paused){rafQ.set(fid,cb);return fid;}runQueued(fid,cb);return fid;};window.cancelAnimationFrame=function(fid){rafQ.delete(fid);var hid=activeRaf.get(fid);if(hid!==undefined){activeRaf.delete(fid);origCaf&&origCaf(hid);}};}if(origSI){window.setInterval=function(fn,ms){var rest=Array.prototype.slice.call(arguments,2);return origSI(function(){if(paused)return;if(typeof fn==='function')fn.apply(window,rest);},ms);};}window.addEventListener('message',function(ev){var d=ev.data;if(!d||d.type!=='veilSimPause'||d.wid!==id)return;var want=!!d.paused;if(want===paused)return;paused=want;if(paused){pauseAt=origNow();}else{if(pauseAt>0){pausedMs+=Math.max(0,origNow()-pauseAt);pauseAt=0;}var pending=Array.from(rafQ.entries());rafQ.clear();for(var i=0;i<pending.length;i++)runQueued(pending[i][0],pending[i][1]);}});})();<\/script>`;
 const libScripts = (libBundles || [])
  .filter((src) => typeof src === 'string' && src.length > 0)
  .map((src) => `<script>${src.replace(/<\/script>/gi, '<\\/script>')}<\/script>`)
  .join('');
 const runtimeHelper = `<script>(function(){var id=${JSON.stringify(wid)};var last=0,bumps=0;function showErr(msg){try{var el=document.getElementById('veil-sim-err');if(!el){el=document.createElement('div');el.id='veil-sim-err';(document.body||document.documentElement).appendChild(el);}el.textContent='Simulation error: '+msg;el.style.display='block';}catch(e){}}window.addEventListener('error',function(ev){showErr((ev.message||'Runtime error')+(ev.lineno?' (line '+ev.lineno+')':''));});window.addEventListener('unhandledrejection',function(ev){showErr(ev.reason&&(ev.reason.message||String(ev.reason))||'Unhandled rejection');});function measure(){var b=document.body;if(!b)return 0;var maxB=0;var ch=b.children;for(var i=0;i<ch.length;i++){var el=ch[i];if(el.id==='veil-sim-err'||el.tagName==='SCRIPT'||el.tagName==='STYLE')continue;var r=el.getBoundingClientRect();if(r.height>0&&r.bottom>maxB)maxB=r.bottom;}var cs=getComputedStyle(b);var pb=parseFloat(cs.paddingBottom)||0;var calc=Math.ceil(maxB+pb);return calc>40?calc:Math.ceil(b.scrollHeight);}function send(){try{var h=measure();if(h>0&&Math.abs(h-last)>4&&bumps<25){bumps++;last=h;parent.postMessage({type:'veilWidgetHeight',wid:id,height:h},'*');}}catch(e){}}if(typeof ResizeObserver==='function'){try{new ResizeObserver(send).observe(document.documentElement);}catch(e){}}window.addEventListener('load',function(){send();setTimeout(send,150);setTimeout(send,500);});setInterval(send,700);send();})();<\/script>`;
 const headInject = `<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="${VEIL_SIM_CSP}"><style>${baseCss}</style>${pauseShim}${libScripts}`;
 if (/<head\b[^>]*>/i.test(stripped)) {
  const withHead = stripped.replace(/<head\b[^>]*>/i, (m) => m + headInject);
  return /<\/body>/i.test(withHead) ? withHead.replace(/<\/body>/i, runtimeHelper + '</body>') : (withHead + runtimeHelper);
 }
 if (/<html\b[^>]*>/i.test(stripped)) {
  return stripped.replace(/<html\b[^>]*>/i, (m) => m + `<head>${headInject}</head>`) + runtimeHelper;
 }
 return `<!doctype html><html><head>${headInject}</head><body style="padding:16px">${stripped}${runtimeHelper}</body></html>`;
}

function veilEnsureSvgViewBox(rawSvg) {
 const s = String(rawSvg || '');
 return s.replace(/<svg\b([^>]*)>/i, (full, attrs) => {
  if (/\bviewBox\s*=/i.test(attrs)) return full;
  const mw = /\bwidth\s*=\s*["']\s*([\d.]+)(?:px)?\s*["']/i.exec(attrs);
  const mh = /\bheight\s*=\s*["']\s*([\d.]+)(?:px)?\s*["']/i.exec(attrs);
  if (mw && mh) {
   const w = parseFloat(mw[1]), h = parseFloat(mh[1]);
   if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
    return `<svg${attrs} viewBox="0 0 ${w} ${h}">`;
   }
  }
  return full;
 });
}

function veilExtractSvgAspectHeight(rawSvg) {
 const normalized = veilEnsureSvgViewBox(rawSvg);
 const mVb = /viewBox\s*=\s*["']\s*[-+]?[\d.]+\s+[-+]?[\d.]+\s+([\d.]+)\s+([\d.]+)\s*["']/i.exec(normalized);
 if (mVb) {
  const w = parseFloat(mVb[1]), h = parseFloat(mVb[2]);
  if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
   return Math.max(200, Math.min(600, Math.round(700 * (h / w)) + 32));
  }
 }
 return 380;
}

function veilBuildSvgDoc(rawSvg, darkBg, zoom = 100) {
 const safeSvg = veilEnsureSvgViewBox(rawSvg)
  .replace(/<script\b[\s\S]*?<\/script>/gi, '')
  .replace(/<foreignObject\b[\s\S]*?<\/foreignObject>/gi, '');
 const bg = darkBg ? '#121318' : '#ffffff';
 const fg = darkBg ? '#f4f4f6' : '#18181b';
 const z = Math.max(50, Math.min(250, Number(zoom) || 100));
 const svgRule = z <= 100
  ? `width:${z}%;max-width:100%;max-height:100%;height:auto;display:block;margin:auto`
  : `width:${z}%;max-width:none;height:auto;display:block;margin:auto`;
 return `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${VEIL_SVG_CSP}"><style>html,body{margin:0;padding:14px;width:100%;min-height:100%;box-sizing:border-box;display:flex;align-items:center;justify-content:center;background:${bg};color:${fg};overflow:auto}svg{${svgRule}}svg text,svg tspan{font-family:system-ui,-apple-system,"Segoe UI",sans-serif}</style></head><body>${safeSvg}</body></html>`;
}

function VeilStreamingCard({ label, code }) {
 const lines = String(code || '').split('\n').length;
 return VEIL_JSX.jsxs('div', {
  className: 'veil-w-card',
  children: [
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-head',
    children: [
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-title-wrap',
      children: [
       VEIL_JSX.jsx('span', { className: 'veil-w-title', children: label }),
       VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: `${lines} lines` }),
      ],
     }),
    ],
   }),
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-streaming',
    children: [
     VEIL_JSX.jsx('span', { className: 'veil-w-spin' }),
     VEIL_JSX.jsx('span', { children: `Building ${label.toLowerCase()}…` }),
    ],
   }),
  ],
 });
}

function VeilSimulationWidget({ code, theme }) {
 const [mode, setMode] = VEIL_REACT.useState('preview');
 const [runKey, setRunKey] = VEIL_REACT.useState(0);
 const [height, setHeight] = VEIL_REACT.useState(400);
 const [expanded, setExpanded] = VEIL_REACT.useState(false);
 const [copied, setCopied] = VEIL_REACT.useState(false);
 const [manualPaused, setManualPaused] = VEIL_REACT.useState(false);
 const [offscreen, setOffscreen] = VEIL_REACT.useState(false);
 const [docHidden, setDocHidden] = VEIL_REACT.useState(() => (typeof document !== 'undefined' ? !!document.hidden : false));
 const cardRef = VEIL_REACT.useRef(null);
 const iframeRef = VEIL_REACT.useRef(null);
 const modalIframeRef = VEIL_REACT.useRef(null);
 const widRef = VEIL_REACT.useRef('vw-' + Math.random().toString(36).slice(2, 10));
 const isDark = theme !== 'light';
 const title = VEIL_REACT.useMemo(() => veilExtractHtmlTitle(code, 'Interactive simulation'), [code]);
 const neededLibs = VEIL_REACT.useMemo(() => veilDetectSimLibs(code), [code]);
 const neededKey = neededLibs.join(',');
 const [libState, setLibState] = VEIL_REACT.useState(() => ({ ready: neededLibs.length === 0, bundles: [], missing: [] }));

 VEIL_REACT.useEffect(() => {
  if (!neededLibs.length) {
   setLibState({ ready: true, bundles: [], missing: [] });
   return;
  }
  let cancelled = false;
  setLibState((prev) => (prev.ready && prev.key === neededKey && prev.missing.length === 0 ? prev : { ready: false, bundles: [], missing: [], key: neededKey }));
  Promise.all(neededLibs.map((k) => veilLoadOfflineLib(k))).then((bundles) => {
   if (cancelled) return;
   const missing = neededLibs.filter((_, idx) => !bundles[idx]);
   setLibState({ ready: true, bundles, missing, key: neededKey });
  });
  return () => { cancelled = true; };
 }, [neededKey, runKey]);

 const srcDoc = VEIL_REACT.useMemo(
  () => (libState.ready ? veilBuildSandboxedSimDoc(code, widRef.current, isDark, libState.bundles) : ''),
  [code, isDark, libState]
 );
 const inlinePaused = manualPaused || offscreen || docHidden || expanded;
 const modalPaused = manualPaused || docHidden;
 const sendPause = VEIL_REACT.useCallback((el, paused) => {
  try { el?.contentWindow?.postMessage({ type: 'veilSimPause', wid: widRef.current, paused: !!paused }, '*'); } catch {}
 }, []);

 VEIL_REACT.useEffect(() => {
  const el = cardRef.current;
  if (!el || typeof IntersectionObserver !== 'function') return;
  const obs = new IntersectionObserver((entries) => {
   const entry = entries[0];
   if (entry) setOffscreen(!entry.isIntersecting);
  }, { threshold: 0.02 });
  obs.observe(el);
  return () => obs.disconnect();
 }, []);

 VEIL_REACT.useEffect(() => {
  if (typeof document === 'undefined') return;
  const onVis = () => setDocHidden(!!document.hidden);
  document.addEventListener('visibilitychange', onVis);
  return () => document.removeEventListener('visibilitychange', onVis);
 }, []);

 VEIL_REACT.useEffect(() => { sendPause(iframeRef.current, inlinePaused); }, [inlinePaused, sendPause, runKey, mode, libState.ready]);
 VEIL_REACT.useEffect(() => { if (expanded) sendPause(modalIframeRef.current, modalPaused); }, [expanded, modalPaused, sendPause, runKey, libState.ready]);

 const libBadge = !neededLibs.length
  ? 'Interactive · Offline'
  : (libState.ready && libState.missing.length
   ? 'Missing offline lib: ' + libState.missing.map((k) => VEIL_OFFLINE_LIBS[k]?.label || k).join(', ')
   : 'Offline · ' + neededLibs.map((k) => VEIL_OFFLINE_LIBS[k]?.label || k).join(' + '));

 VEIL_REACT.useEffect(() => {
  const onMsg = (ev) => {
   const data = ev.data;
   if (!data || data.type !== 'veilWidgetHeight' || data.wid !== widRef.current) return;
   if (iframeRef.current && ev.source !== iframeRef.current.contentWindow) return;
   const h = Number(data.height);
   if (Number.isFinite(h) && h >= 120) setHeight(Math.max(220, Math.min(760, Math.ceil(h) + 8)));
  };
  window.addEventListener('message', onMsg);
  return () => window.removeEventListener('message', onMsg);
 }, []);

 VEIL_REACT.useEffect(() => {
  if (!expanded) return;
  const onKey = (ev) => { if (ev.key === 'Escape') setExpanded(false); };
  window.addEventListener('keydown', onKey);
  return () => window.removeEventListener('keydown', onKey);
 }, [expanded]);

 const header = (inModal) => VEIL_JSX.jsxs('div', {
  className: 'veil-w-head',
  children: [
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-title-wrap',
    children: [
     VEIL_JSX.jsx('span', { className: 'veil-w-title', title, children: title }),
     VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: libBadge }),
     manualPaused ? VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: 'Paused' }) : null,
    ],
   }),
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-actions',
    children: [
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', 'data-active': String(manualPaused), onClick: () => setManualPaused((p) => !p), title: manualPaused ? 'Resume animation loop' : 'Pause animation loop to save CPU/GPU', children: manualPaused ? 'Resume' : 'Pause' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => { setManualPaused(false); setRunKey((k) => k + 1); }, title: 'Restart simulation', children: 'Reset' }),
     !inModal ? VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', 'data-active': String(mode === 'code'), onClick: () => setMode((m) => m === 'preview' ? 'code' : 'preview'), children: mode === 'code' ? 'Preview' : 'Code' }) : null,
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => veilCopyText(code, setCopied), children: copied ? 'Copied' : 'Copy' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setExpanded((e) => !e), children: inModal ? 'Close' : 'Expand' }),
    ],
   }),
  ],
 });

 const modal = expanded && libState.ready && typeof document !== 'undefined' ? VEIL_DOM.createPortal(
  VEIL_JSX.jsx('div', {
   className: 'veil-w-modal',
   onClick: (ev) => { if (ev.target === ev.currentTarget) setExpanded(false); },
   children: VEIL_JSX.jsxs('div', {
    className: 'veil-w-modal-inner',
    children: [
     header(true),
     VEIL_JSX.jsx('iframe', {
      ref: modalIframeRef,
      className: 'veil-w-iframe',
      style: { flex: '1 1 0', height: '100%' },
      title,
      sandbox: 'allow-scripts',
      referrerPolicy: 'no-referrer',
      onLoad: () => sendPause(modalIframeRef.current, modalPaused),
      srcDoc,
     }, 'm-' + runKey),
    ],
   }),
  }),
  document.body
 ) : null;

 return VEIL_JSX.jsxs('div', {
  ref: cardRef,
  className: 'veil-w-card',
  children: [
   header(false),
   mode === 'code'
    ? VEIL_JSX.jsx('pre', { className: 'veil-w-code', children: code })
    : (!libState.ready
     ? VEIL_JSX.jsxs('div', { className: 'veil-w-streaming', children: [VEIL_JSX.jsx('span', { className: 'veil-w-spin' }), VEIL_JSX.jsx('span', { children: 'Loading local offline libraries…' })] })
     : VEIL_JSX.jsx('iframe', {
      ref: iframeRef,
      className: 'veil-w-iframe',
      style: { height: height + 'px' },
      title,
      sandbox: 'allow-scripts',
      referrerPolicy: 'no-referrer',
      onLoad: () => sendPause(iframeRef.current, inlinePaused),
      srcDoc,
     }, 'p-' + runKey)),
   modal,
  ],
 });
}

function VeilSvgWidget({ code, theme }) {
 const [mode, setMode] = VEIL_REACT.useState('preview');
 const [darkBg, setDarkBg] = VEIL_REACT.useState(theme !== 'light');
 const [zoom, setZoom] = VEIL_REACT.useState(100);
 const [expanded, setExpanded] = VEIL_REACT.useState(false);
 const [copied, setCopied] = VEIL_REACT.useState(false);
 const title = VEIL_REACT.useMemo(() => veilExtractHtmlTitle(code, 'Vector diagram'), [code]);
 const baseHeight = VEIL_REACT.useMemo(() => veilExtractSvgAspectHeight(code), [code]);
 const srcDoc = VEIL_REACT.useMemo(() => veilBuildSvgDoc(code, darkBg, zoom), [code, darkBg, zoom]);

 const downloadSvg = () => {
  try {
   const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'diagram';
   const blob = new Blob([String(code || '')], { type: 'image/svg+xml;charset=utf-8' });
   const url = URL.createObjectURL(blob);
   const a = document.createElement('a');
   a.href = url;
   a.download = slug + '.svg';
   document.body.appendChild(a);
   a.click();
   a.remove();
   setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch {}
 };

 VEIL_REACT.useEffect(() => {
  if (!expanded) return;
  const onKey = (ev) => { if (ev.key === 'Escape') setExpanded(false); };
  window.addEventListener('keydown', onKey);
  return () => window.removeEventListener('keydown', onKey);
 }, [expanded]);

 const header = (inModal) => VEIL_JSX.jsxs('div', {
  className: 'veil-w-head',
  children: [
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-title-wrap',
    children: [
     VEIL_JSX.jsx('span', { className: 'veil-w-title', title, children: title }),
     VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: 'Vector SVG' }),
    ],
   }),
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-actions',
    children: [
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setZoom((z) => Math.max(50, z - 25)), title: 'Zoom out', children: '−' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setZoom(100), title: 'Reset zoom', children: zoom + '%' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setZoom((z) => Math.min(250, z + 25)), title: 'Zoom in', children: '+' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setDarkBg((d) => !d), title: 'Toggle light/dark backdrop', children: darkBg ? 'Light bg' : 'Dark bg' }),
     !inModal ? VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', 'data-active': String(mode === 'code'), onClick: () => setMode((m) => m === 'preview' ? 'code' : 'preview'), children: mode === 'code' ? 'Diagram' : 'Code' }) : null,
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: downloadSvg, title: 'Save SVG file', children: 'Save' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => veilCopyText(code, setCopied), children: copied ? 'Copied' : 'Copy' }),
     VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setExpanded((e) => !e), children: inModal ? 'Close' : 'Expand' }),
    ],
   }),
  ],
 });

 const frameHeight = Math.max(200, Math.min(680, Math.round(baseHeight * Math.min(1.5, Math.max(0.7, zoom / 100)))));
 const modal = expanded && typeof document !== 'undefined' ? VEIL_DOM.createPortal(
  VEIL_JSX.jsx('div', {
   className: 'veil-w-modal',
   onClick: (ev) => { if (ev.target === ev.currentTarget) setExpanded(false); },
   children: VEIL_JSX.jsxs('div', {
    className: 'veil-w-modal-inner',
    children: [
     header(true),
     VEIL_JSX.jsx('iframe', { className: 'veil-w-iframe', style: { flex: '1 1 0', height: '100%' }, title, sandbox: '', referrerPolicy: 'no-referrer', srcDoc }),
    ],
   }),
  }),
  document.body
 ) : null;

 return VEIL_JSX.jsxs('div', {
  className: 'veil-w-card',
  children: [
   header(false),
   mode === 'code'
    ? VEIL_JSX.jsx('pre', { className: 'veil-w-code', children: code })
    : VEIL_JSX.jsx('iframe', { className: 'veil-w-iframe', style: { height: Math.max(220, Math.min(720, frameHeight)) + 'px' }, title, sandbox: '', referrerPolicy: 'no-referrer', srcDoc }),
   modal,
  ],
 });
}

function veilNormalizeQuizData(parsed) {
 const rawList = Array.isArray(parsed) ? parsed : (Array.isArray(parsed?.questions) ? parsed.questions : (Array.isArray(parsed?.items) ? parsed.items : null));
 if (!rawList || !rawList.length) return null;
 const title = (typeof parsed?.title === 'string' && parsed.title.trim()) ? parsed.title.trim() : 'Interactive Quiz';
 const resolveIndex = (val, opts) => {
  if (typeof val === 'number' && Number.isInteger(val) && val >= 0 && val < opts.length) return val;
  if (typeof val === 'string') {
   const t = val.trim();
   if (/^[A-Za-z]$/.test(t)) {
    const idx = t.toUpperCase().charCodeAt(0) - 65;
    if (idx >= 0 && idx < opts.length) return idx;
   }
   if (/^\d+$/.test(t)) {
    const idx = Number(t);
    if (idx >= 0 && idx < opts.length) return idx;
   }
   const exact = opts.findIndex((o) => o.trim().toLowerCase() === t.toLowerCase());
   if (exact >= 0) return exact;
  }
  return -1;
 };
 const questions = [];
 for (const item of rawList) {
  if (!item || typeof item !== 'object') continue;
  const qText = String(item.question ?? item.prompt ?? item.q ?? '').trim();
  const rawOpts = Array.isArray(item.options) ? item.options : (Array.isArray(item.choices) ? item.choices : null);
  if (!qText || !rawOpts || rawOpts.length < 2) continue;
  const options = rawOpts.map((o) => (typeof o === 'string' ? o : String(o?.text ?? o?.label ?? o ?? '')));
  const rawAns = item.answers ?? item.answer ?? item.correct ?? item.correctIndex ?? item.correct_answer;
  let correctSet = [];
  if (Array.isArray(rawAns)) {
   correctSet = [...new Set(rawAns.map((a) => resolveIndex(a, options)).filter((x) => x >= 0))].sort((a, b) => a - b);
  } else {
   const one = resolveIndex(rawAns, options);
   if (one >= 0) correctSet = [one];
  }
  if (!correctSet.length) continue;
  questions.push({
   question: qText,
   options,
   correct: correctSet,
   multi: Boolean(item.multi || correctSet.length > 1),
   hint: String(item.hint ?? '').trim(),
   explanation: String(item.explanation ?? item.rationale ?? '').trim(),
  });
 }
 return questions.length ? { title, questions } : null;
}

function VeilQuizWidget({ data, rawCode }) {
 const { title, questions } = data;
 const [idx, setIdx] = VEIL_REACT.useState(0);
 const [answers, setAnswers] = VEIL_REACT.useState(() => ({}));
 const [draftMulti, setDraftMulti] = VEIL_REACT.useState(() => new Set());
 const [showHint, setShowHint] = VEIL_REACT.useState(false);
 const [showSummary, setShowSummary] = VEIL_REACT.useState(false);
 const [showRaw, setShowRaw] = VEIL_REACT.useState(false);
 const [copied, setCopied] = VEIL_REACT.useState(false);

 const q = questions[idx];
 const chosen = answers[idx];
 const isAnswered = Array.isArray(chosen) && chosen.length > 0;
 const isCorrectFn = (qi) => {
  const ch = answers[qi];
  if (!Array.isArray(ch) || !ch.length) return null;
  const cor = questions[qi].correct;
  return ch.length === cor.length && cor.every((v, k) => ch[k] === v);
 };
 const curResult = isCorrectFn(idx);
 const answeredCount = Object.keys(answers).length;
 const scoreCount = questions.reduce((acc, _, qi) => acc + (isCorrectFn(qi) === true ? 1 : 0), 0);

 const goTo = (nextIdx) => {
  setShowSummary(false);
  setIdx(nextIdx);
  setDraftMulti(new Set());
  setShowHint(false);
 };
 const resetQuiz = () => {
  setAnswers({});
  setDraftMulti(new Set());
  setShowHint(false);
  setShowSummary(false);
  setIdx(0);
 };
 const pickOption = (oi) => {
  if (isAnswered) return;
  if (q.multi) {
   setDraftMulti((prev) => {
    const next = new Set(prev);
    if (next.has(oi)) next.delete(oi); else next.add(oi);
    return next;
   });
  } else {
   setAnswers((prev) => ({ ...prev, [idx]: [oi] }));
  }
 };
 const submitMulti = () => {
  if (isAnswered || !draftMulti.size) return;
  const sorted = [...draftMulti].sort((a, b) => a - b);
  setAnswers((prev) => ({ ...prev, [idx]: sorted }));
 };

 return VEIL_JSX.jsxs('div', {
  className: 'veil-w-card',
  children: [
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-head',
    children: [
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-title-wrap',
      children: [
       VEIL_JSX.jsx('span', { className: 'veil-w-title', children: title }),
       VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: showSummary ? `Score ${scoreCount}/${questions.length}` : `Q ${idx + 1} / ${questions.length}` }),
       answeredCount > 0 && !showSummary ? VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: `${scoreCount} correct` }) : null,
      ],
     }),
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-actions',
      children: [
       answeredCount > 0 ? VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: resetQuiz, children: 'Reset' }) : null,
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', 'data-active': String(showRaw), onClick: () => setShowRaw((r) => !r), children: showRaw ? 'Quiz' : 'JSON' }),
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => veilCopyText(rawCode, setCopied), children: copied ? 'Copied' : 'Copy' }),
      ],
     }),
    ],
   }),
   !showRaw ? VEIL_JSX.jsx('div', {
    className: 'veil-w-prog-track',
    children: VEIL_JSX.jsx('div', { className: 'veil-w-prog-fill', style: { width: Math.round((answeredCount / questions.length) * 100) + '%' } }),
   }) : null,
   showRaw ? VEIL_JSX.jsx('pre', { className: 'veil-w-code', children: rawCode }) : (
    showSummary ? VEIL_JSX.jsxs('div', {
     className: 'veil-w-body',
     children: [
      VEIL_JSX.jsx('div', { style: { fontSize: '20px', fontWeight: 700, marginBottom: '6px' }, children: `${scoreCount} / ${questions.length} (${Math.round((scoreCount / questions.length) * 100)}%)` }),
      VEIL_JSX.jsx('div', { style: { fontSize: '13px', color: 'var(--muted-foreground,#a1a1aa)', marginBottom: '14px' }, children: scoreCount === questions.length ? 'Perfect score!' : 'Click any question number below to review its explanation.' }),
      VEIL_JSX.jsx('div', {
       className: 'veil-w-dots',
       style: { marginBottom: '16px' },
       children: questions.map((_, qi) => {
        const res = isCorrectFn(qi);
        return VEIL_JSX.jsx('button', {
         type: 'button', className: 'veil-w-dot',
         'data-res': res === true ? 'ok' : (res === false ? 'bad' : ''),
         onClick: () => goTo(qi),
         children: String(qi + 1),
        }, qi);
       }),
      }),
      VEIL_JSX.jsxs('div', {
       style: { display: 'flex', gap: '8px', flexWrap: 'wrap' },
       children: [
        VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn veil-w-primary', onClick: resetQuiz, children: 'Retry quiz' }),
        scoreCount < questions.length ? VEIL_JSX.jsx('button', {
         type: 'button', className: 'veil-w-btn',
         onClick: () => {
          const firstWrong = questions.findIndex((_, qi) => isCorrectFn(qi) === false);
          if (firstWrong >= 0) goTo(firstWrong);
         },
         children: 'Review mistakes',
        }) : null,
       ],
      }),
     ],
    }) : VEIL_JSX.jsxs('div', {
     className: 'veil-w-body',
     children: [
      VEIL_JSX.jsx('div', { className: 'veil-w-qtext', children: veilRichText(q.question) }),
      q.multi && !isAnswered ? VEIL_JSX.jsx('div', { style: { fontSize: '11.5px', color: 'var(--muted-foreground,#a1a1aa)', marginBottom: '8px' }, children: 'Select all that apply, then click Check answer.' }) : null,
      VEIL_JSX.jsx('div', {
       className: 'veil-w-opts',
       children: q.options.map((opt, oi) => {
        const keyLetter = String.fromCharCode(65 + oi);
        let state = '';
        if (isAnswered) {
         if (q.correct.includes(oi)) state = 'correct';
         else if (chosen.includes(oi)) state = 'wrong';
        } else if (draftMulti.has(oi)) {
         state = 'selected';
        }
        return VEIL_JSX.jsxs('button', {
         type: 'button',
         className: 'veil-w-opt',
         disabled: isAnswered,
         'data-state': state,
         onClick: () => pickOption(oi),
         children: [
          VEIL_JSX.jsx('span', { className: 'veil-w-opt-key', children: state === 'correct' ? '✓' : (state === 'wrong' ? '✕' : keyLetter) }),
          VEIL_JSX.jsx('span', { className: 'veil-w-opt-text', children: veilRichText(opt) }),
         ],
        }, oi);
       }),
      }),
      q.multi && !isAnswered ? VEIL_JSX.jsx('div', {
       style: { marginTop: '10px' },
       children: VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn veil-w-primary', disabled: draftMulti.size === 0, onClick: submitMulti, children: 'Check answer' }),
      }) : null,
      q.hint && !isAnswered ? VEIL_JSX.jsxs('div', {
       style: { marginTop: '10px' },
       children: [
        VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setShowHint((h) => !h), children: showHint ? 'Hide hint' : 'Show hint' }),
        showHint ? VEIL_JSX.jsx('div', { className: 'veil-w-expl', children: veilRichText(q.hint) }) : null,
       ],
      }) : null,
      isAnswered ? VEIL_JSX.jsxs('div', {
       className: 'veil-w-expl',
       'data-tone': curResult ? 'ok' : 'bad',
       children: [
        VEIL_JSX.jsx('div', { style: { fontWeight: 600, marginBottom: q.explanation ? '4px' : 0, color: curResult ? '#4ade80' : '#f87171' }, children: curResult ? 'Correct!' : ('Not quite — correct answer: ' + q.correct.map((c) => String.fromCharCode(65 + c)).join(', ')) }),
        q.explanation ? veilRichText(q.explanation) : null,
       ],
      }) : null,
      VEIL_JSX.jsxs('div', {
       className: 'veil-w-foot',
       children: [
        VEIL_JSX.jsx('div', {
         className: 'veil-w-dots',
         children: questions.map((_, qi) => {
          const res = isCorrectFn(qi);
          return VEIL_JSX.jsx('button', {
           type: 'button', className: 'veil-w-dot',
           'data-cur': String(qi === idx),
           'data-res': res === true ? 'ok' : (res === false ? 'bad' : ''),
           onClick: () => goTo(qi),
           children: String(qi + 1),
          }, qi);
         }),
        }),
        VEIL_JSX.jsxs('div', {
         style: { display: 'flex', gap: '6px' },
         children: [
          VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', disabled: idx === 0, onClick: () => goTo(idx - 1), children: 'Prev' }),
          idx < questions.length - 1
           ? VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn veil-w-primary', onClick: () => goTo(idx + 1), children: 'Next' })
           : VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn veil-w-primary', disabled: answeredCount === 0, onClick: () => setShowSummary(true), children: 'See results' }),
         ],
        }),
       ],
      }),
     ],
    })
   ),
  ],
 });
}

function veilNormalizeCardsData(parsed) {
 const rawList = Array.isArray(parsed) ? parsed : (Array.isArray(parsed?.cards) ? parsed.cards : (Array.isArray(parsed?.items) ? parsed.items : null));
 if (!rawList || !rawList.length) return null;
 const title = (typeof parsed?.title === 'string' && parsed.title.trim()) ? parsed.title.trim() : 'Flashcards';
 const cards = [];
 for (const item of rawList) {
  if (!item || typeof item !== 'object') continue;
  const front = String(item.front ?? item.question ?? item.term ?? item.q ?? '').trim();
  const back = String(item.back ?? item.answer ?? item.definition ?? item.a ?? '').trim();
  if (!front || !back) continue;
  cards.push({ front, back, hint: String(item.hint ?? '').trim(), tag: String(item.tag ?? '').trim() });
 }
 return cards.length ? { title, cards } : null;
}

function VeilFlashcardsWidget({ data, rawCode }) {
 const { title, cards } = data;
 const [order, setOrder] = VEIL_REACT.useState(() => cards.map((_, i) => i));
 const [pos, setPos] = VEIL_REACT.useState(0);
 const [flipped, setFlipped] = VEIL_REACT.useState(false);
 const [showHint, setShowHint] = VEIL_REACT.useState(false);
 const [mastered, setMastered] = VEIL_REACT.useState(() => new Set());
 const [showRaw, setShowRaw] = VEIL_REACT.useState(false);
 const [copied, setCopied] = VEIL_REACT.useState(false);

 const cardId = order[pos] ?? 0;
 const card = cards[cardId];
 const isMastered = mastered.has(cardId);
 const go = (nextPos) => { setPos(nextPos); setFlipped(false); setShowHint(false); };
 const shuffle = () => {
  const arr = [...order];
  for (let i = arr.length - 1; i > 0; i--) {
   const j = Math.floor(Math.random() * (i + 1));
   [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  setOrder(arr);
  go(0);
 };
 const resetDeck = () => { setOrder(cards.map((_, i) => i)); setMastered(new Set()); go(0); };
 const markCard = (ok) => {
  setMastered((prev) => {
   const next = new Set(prev);
   if (ok) next.add(cardId); else next.delete(cardId);
   return next;
  });
  if (pos < order.length - 1) go(pos + 1); else setFlipped(false);
 };

 return VEIL_JSX.jsxs('div', {
  className: 'veil-w-card',
  children: [
   VEIL_JSX.jsxs('div', {
    className: 'veil-w-head',
    children: [
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-title-wrap',
      children: [
       VEIL_JSX.jsx('span', { className: 'veil-w-title', children: title }),
       VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: `${pos + 1} / ${cards.length}` }),
       VEIL_JSX.jsx('span', { className: 'veil-w-pill', children: `Mastered ${mastered.size}/${cards.length}` }),
      ],
     }),
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-actions',
      children: [
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: shuffle, children: 'Shuffle' }),
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: resetDeck, children: 'Reset' }),
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', 'data-active': String(showRaw), onClick: () => setShowRaw((r) => !r), children: showRaw ? 'Cards' : 'JSON' }),
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => veilCopyText(rawCode, setCopied), children: copied ? 'Copied' : 'Copy' }),
      ],
     }),
    ],
   }),
   !showRaw ? VEIL_JSX.jsx('div', {
    className: 'veil-w-prog-track',
    children: VEIL_JSX.jsx('div', { className: 'veil-w-prog-fill', style: { width: Math.round((mastered.size / cards.length) * 100) + '%' } }),
   }) : null,
   showRaw ? VEIL_JSX.jsx('pre', { className: 'veil-w-code', children: rawCode }) : VEIL_JSX.jsxs('div', {
    className: 'veil-w-body',
    children: [
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-fc-stage',
      role: 'button',
      tabIndex: 0,
      'data-flipped': String(flipped),
      onClick: () => setFlipped((f) => !f),
      onKeyDown: (ev) => { if (ev.key === ' ' || ev.key === 'Enter') { ev.preventDefault(); setFlipped((f) => !f); } },
      children: [
       VEIL_JSX.jsx('span', { className: 'veil-w-fc-label', children: (flipped ? 'Answer' : 'Front') + (card.tag ? ' · ' + card.tag : '') + (isMastered ? ' · ✓' : '') }),
       VEIL_JSX.jsx('div', { className: 'veil-w-fc-content', children: veilRichText(flipped ? card.back : card.front) }),
       VEIL_JSX.jsx('span', { className: 'veil-w-fc-tap', children: flipped ? 'Click to see front' : 'Click to flip' }),
      ],
     }),
     card.hint && !flipped ? VEIL_JSX.jsxs('div', {
      style: { marginTop: '10px' },
      children: [
       VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setShowHint((h) => !h), children: showHint ? 'Hide hint' : 'Show hint' }),
       showHint ? VEIL_JSX.jsx('div', { className: 'veil-w-expl', children: veilRichText(card.hint) }) : null,
      ],
     }) : null,
     VEIL_JSX.jsxs('div', {
      className: 'veil-w-foot',
      children: [
       VEIL_JSX.jsxs('div', {
        style: { display: 'flex', gap: '6px' },
        children: [
         VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => markCard(false), children: 'Review again' }),
         VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', style: { borderColor: '#22c55e', color: '#4ade80' }, onClick: () => markCard(true), children: 'Got it ✓' }),
        ],
       }),
       VEIL_JSX.jsxs('div', {
        style: { display: 'flex', gap: '6px' },
        children: [
         VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', disabled: pos === 0, onClick: () => go(pos - 1), children: 'Prev' }),
         VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn', onClick: () => setFlipped((f) => !f), children: 'Flip' }),
         VEIL_JSX.jsx('button', { type: 'button', className: 'veil-w-btn veil-w-primary', disabled: pos >= cards.length - 1, onClick: () => go(pos + 1), children: 'Next' }),
        ],
       }),
      ],
     }),
    ],
   }),
  ],
 });
}

function veilRenderInteractiveBlock({ language, code, isStreaming, isIncomplete, source, theme }) {
 if (source === 'thinking') return null;
 const lang = String(language || '').trim().toLowerCase();
 if (!lang) return null;
 if (VEIL_SIM_LANGS.has(lang)) {
  if (isStreaming || isIncomplete) return VEIL_JSX.jsx(VeilStreamingCard, { label: 'Interactive simulation', code });
  return VEIL_JSX.jsx(VeilSimulationWidget, { code, theme });
 }
 if (VEIL_QUIZ_LANGS.has(lang)) {
  if (isStreaming || isIncomplete) return VEIL_JSX.jsx(VeilStreamingCard, { label: 'Interactive quiz', code });
  const data = veilNormalizeQuizData(veilParseLooseJson(code));
  return data ? VEIL_JSX.jsx(VeilQuizWidget, { data, rawCode: code }) : null;
 }
 if (VEIL_CARD_LANGS.has(lang)) {
  if (isStreaming || isIncomplete) return VEIL_JSX.jsx(VeilStreamingCard, { label: 'Flashcards', code });
  const data = veilNormalizeCardsData(veilParseLooseJson(code));
  return data ? VEIL_JSX.jsx(VeilFlashcardsWidget, { data, rawCode: code }) : null;
 }
 if (lang === 'svg' && /<svg\b/i.test(code)) {
  if (isStreaming || isIncomplete) return VEIL_JSX.jsx(VeilStreamingCard, { label: 'Vector diagram', code });
  return VEIL_JSX.jsx(VeilSvgWidget, { code, theme });
 }
 return null;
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

 // Forward trusted external link clicks (http/https/mailto) to the parent Tauri window's OS opener,
 // since Tauri does not inject window.__TAURI__ into cross-origin iframes and WebView2 is offline-locked.
 const parseAllowedExternalUrl = (raw) => {
  if (typeof raw !== 'string') return '';
  const trimmed = raw.trim();
  if (!/^(https?:|mailto:)/i.test(trimmed)) return '';
  try {
   const parsed = new URL(trimmed);
   if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:' && parsed.protocol !== 'mailto:') return '';
   if (parsed.origin === location.origin || (VEIL_TEMP_PARENT_ORIGIN && parsed.origin === VEIL_TEMP_PARENT_ORIGIN)) return '';
   return parsed.href;
  } catch {
   return '';
  }
 };
 const findAnchorInEvent = (ev) => {
  if (typeof ev.composedPath === 'function') {
   for (const node of ev.composedPath()) {
    if (node && node.nodeType === 1 && String(node.tagName || '').toUpperCase() === 'A' && node.hasAttribute('href')) {
     return node;
    }
   }
  }
  return ev.target?.closest?.('a[href]') || null;
 };
 const forwardExternalLinkEvent = (ev, isAux) => {
  if (!ev.isTrusted) return;
  if (isAux ? ev.button !== 1 : (ev.button !== 0 || ev.altKey)) return;
  const a = findAnchorInEvent(ev);
  if (!a || a.hasAttribute('download')) return;
  // Let unmodified left-clicks on in-app PR console openers stay in-app
  if (
   !isAux && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey &&
   (a.hasAttribute('data-web-shell-pr-link-open-console')
    || a.hasAttribute('data-web-shell-session-pr-open-console')
    || a.hasAttribute('data-web-shell-watch-open-console'))
  ) return;
  const safeUrl = parseAllowedExternalUrl(a.getAttribute('href') || '');
  if (!safeUrl) return;
  ev.preventDefault();
  ev.stopImmediatePropagation();
  postParent({ type: 'qtcOpenExternal', url: safeUrl });
 };
 // Capture phase on window runs BEFORE React's Yp() and Tauri's opener bubble listener,
 // both of which call preventDefault() and try broken child-iframe Tauri IPC.
 window.addEventListener('click', (ev) => forwardExternalLinkEvent(ev, false), true);
 window.addEventListener('auxclick', (ev) => forwardExternalLinkEvent(ev, true), true);
 try {
  const core = window.__TAURI__?.core;
  if (core && typeof core.invoke === 'function' && !core.__qtcOpenerWrapped) {
   const origInvoke = core.invoke.bind(core);
   core.__qtcOpenerWrapped = true;
   core.invoke = function(cmd, args, options) {
    if (cmd === 'plugin:opener|open_url') {
     const raw = typeof args?.url === 'string' ? args.url : (args?.url && typeof args.url.href === 'string' ? args.url.href : '');
     const safeUrl = parseAllowedExternalUrl(raw);
     const userActive = !navigator.userActivation || navigator.userActivation.isActive;
     if (safeUrl && userActive) {
      postParent({ type: 'qtcOpenExternal', url: safeUrl });
      return Promise.resolve();
     }
    }
    return origInvoke(cmd, args, options);
   };
  }
 } catch {}
 if (typeof window.open === 'function' && !window.__qtcWindowOpenWrapped) {
  window.__qtcWindowOpenWrapped = true;
  const origWindowOpen = window.open.bind(window);
  window.open = function(url, target, features) {
   const raw = typeof url === 'string' ? url : (url && typeof url.href === 'string' ? url.href : '');
   const safeUrl = parseAllowedExternalUrl(raw);
   const userActive = !navigator.userActivation || navigator.userActivation.isActive;
   if (safeUrl && userActive) {
    postParent({ type: 'qtcOpenExternal', url: safeUrl });
    return null;
   }
   return origWindowOpen(url, target, features);
  };
 }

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
  if (!state.frameOrigin || ev.origin !== state.frameOrigin || ev.source !== iframe.contentWindow) return;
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
  } else if (msg.type === 'qtcOpenExternal' && typeof msg.url === 'string') {
   const rawUrl = msg.url.trim();
   if (!/^(https?:|mailto:)/i.test(rawUrl)) return;
   let safeUrl = '';
   try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:' && parsed.protocol !== 'mailto:') return;
    if (parsed.origin === state.frameOrigin || parsed.origin === location.origin) return;
    safeUrl = parsed.href;
   } catch {
    return;
   }
   const invoke = typeof window.__TAURI__?.core?.invoke === 'function'
    ? window.__TAURI__.core.invoke.bind(window.__TAURI__.core)
    : (typeof window.__TAURI_INTERNALS__?.invoke === 'function'
     ? window.__TAURI_INTERNALS__.invoke.bind(window.__TAURI_INTERNALS__)
     : null);
   if (invoke) {
    invoke('plugin:opener|open_url', { url: safeUrl }).catch((err) => {
     showToast('Could not open link: ' + (err?.message || String(err || 'unknown error')));
    });
   } else {
    window.open(safeUrl, '_blank', 'noopener,noreferrer');
   }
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
