from pathlib import Path
from urllib.parse import urlsplit
import ipaddress,os,sys,subprocess as sp,time,secrets,json,urllib.request as req,urllib.error,socket,threading
v=Path(__file__).resolve().parent
features=json.loads((v/'features.json').read_text('utf8'))
ui_path=v/'ui.json'
try:ui_cfg=json.loads(ui_path.read_text('utf8')) if ui_path.is_file() else {}
except (OSError,ValueError):ui_cfg={}
ui_pref=str(ui_cfg.get('browser','auto')).lower()
offline_lock=bool(ui_cfg.get('offlineLock',True))
engine_path=v/'engine.json'
try:engine_cfg=json.loads(engine_path.read_text('utf8')) if engine_path.is_file() else {}
except (OSError,ValueError):engine_cfg={}
engine_name=str(engine_cfg.get('engine','basalt-ada') or 'basalt-ada')
upstream=str(engine_cfg.get('upstream','http://127.0.0.1:18082') or 'http://127.0.0.1:18082').rstrip('/')
if upstream.endswith('/v1'):upstream=upstream[:-3]
profile=v/'Profile'
r=profile/'Qwen4-Local'
try:_bset=json.loads((r/'Basalt-Ada/settings.json').read_text('utf8'))
except (OSError,ValueError):_bset={}
api_key=str((_bset.get('env') or {}).get('QWEN_LOCAL_API_KEY') or 'local')
runtime=v/'App/qwen-code'
py=r/'venv/Scripts/python.exe'
bridge=profile/'.qwen/qwen-review-v4.py'
port=4187
strict_port=18083
strict_flag=r/'STRICT_TOOLS'
strict_script=r/'strict_proxy.py'
url=f'http://127.0.0.1:{port}'
token=secrets.token_urlsafe(32)
opener=req.build_opener(req.ProxyHandler({}))
_up_host=(urlsplit(upstream).hostname or '').lower()
def _is_direct_host(h):
 if h in ('127.0.0.1','localhost','::1'):return True
 try:
  ip=ipaddress.ip_address(h)
  return ip.is_loopback or ip.is_private or ip.is_link_local
 except ValueError:return False
_direct_up=_is_direct_host(_up_host)
upstream_opener=opener if _direct_up else req.build_opener()
_no_proxy=','.join(dict.fromkeys(['127.0.0.1','localhost']+([_up_host] if _direct_up and _up_host else [])))
def request(path,data=None):
 headers={'Authorization':'Bearer '+token,'Origin':url,'Sec-Fetch-Site':'same-origin','X-Temporary-Chat':'1','Content-Type':'application/json'}
 with opener.open(req.Request(url+path,data=None if data is None else json.dumps(data).encode(),headers=headers),timeout=5) as resp:return resp.read()
def start():
 with socket.socket() as sock:sock.bind(('127.0.0.1',port))
 env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QWEN_','OPENAI_','ANTHROPIC_','GEMINI_','NODE_OPTIONS'))}
 env.update(VEIL_WINDOWS_HOME=str(Path.home()),USERPROFILE=str(profile),HOME=str(profile),APPDATA=str(profile/'AppData/Roaming'),LOCALAPPDATA=str(profile/'AppData/Local'),TEMP=str(profile/'AppData/Local/Temp'),TMP=str(profile/'AppData/Local/Temp'),QWEN_CODE_SYSTEM_SETTINGS_PATH=str(r/'Basalt-Ada/settings.json'),QWEN_CODE_SYSTEM_DEFAULTS_PATH=str(r/'Basalt-Ada/defaults.json'),QWEN_LOCAL_API_KEY=api_key,VEIL_UPSTREAM=upstream,QWEN_SERVER_TOKEN=token,QWEN_USAGE_STATISTICS_ENABLED='false',QWEN_TELEMETRY_ENABLED='false',BASALT_DESKTOP_DUAL_REVIEW='1',QWEN_DESKTOP_DISABLE_UPDATES='1',DO_NOT_TRACK='1',DISABLE_TELEMETRY='1',NO_PROXY=_no_proxy)
 env.update(VEIL_BROWSER=str(int('browser' in features)),VEIL_TEMP=str(int('temp' in features)))
 if 'alerts' not in features:env.pop('BASALT_DESKTOP_DUAL_REVIEW',None)
 env['PATH']=str(r/'DocumentTools/qwen-bin')+';'+env.get('PATH','')
 proc=sp.Popen([runtime/'node/node.exe',runtime/'lib/cli-entry.js','serve','--hostname','127.0.0.1','--port',str(port),'--web','--require-auth','--no-token-qr','--workspace',v/'Workspace','--conversations-dir',v/'Conversations'],cwd=v/'Workspace',env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
 errors=[]
 def drain():
  for line in proc.stderr:
   if b'error' in line.lower():errors[:]=[line.decode(errors='replace').replace(token,'[hidden]')[:220]]
 threading.Thread(target=drain,daemon=True).start()
 try:
  for i in range(150):
   if proc.poll()!=None:raise RuntimeError('Veil stopped during startup. '+''.join(errors))
   try:
    request('/health');return proc
   except OSError:time.sleep(.2)
  raise RuntimeError('Local Veil server did not start. '+''.join(errors))
 except BaseException:
  if proc.poll()==None:proc.terminate()
  raise
def check():
 print('Health:',json.loads(request('/health')).get('status'))
 assert b'Qwen Veil' in request('/')
 if 'temp' in features:
  data=json.loads(request('/local-temporary-chat',dict(catalog=True)))
  print('Catalog:',[m['id'] for m in data['models']])
 if 'browser' in features:print('Brave:',json.loads(request('/local-temporary-chat',dict(browserFullAccess='status'))))
 if strict_script.is_file():
  print('Strict:',json.loads(request('/local-temporary-chat',dict(strictTools='status'))))
  assert json.loads(opener.open(f'http://127.0.0.1:{strict_port}/__strict/status',timeout=2).read())['enabled'] in (True,False)
 try:opener.open(url+'/health',timeout=2)
 except urllib.error.HTTPError as err:assert err.code in (401,403)
 else:raise RuntimeError('Unauthenticated request unexpectedly accepted')
 if 'alerts' in features:sp.run([py,'-B','-x',bridge,'probe'],check=True)
 print('PASS')
def _find_ui_browser(pref=None):
 choice=(pref or ui_pref or 'auto').lower()
 edge=Path(os.environ.get('ProgramFiles(x86)',''))/'Microsoft/Edge/Application/msedge.exe'
 if choice=='edge':return ('edge',edge)
 home=Path.home()
 brave_cands=[
  Path(os.environ.get('ProgramFiles',''))/'BraveSoftware/Brave-Browser/Application/brave.exe',
  Path(os.environ.get('LOCALAPPDATA',''))/'BraveSoftware/Brave-Browser/Application/brave.exe',
  home/'AppData/Local/BraveSoftware/Brave-Browser/Application/brave.exe',
  Path(os.environ.get('ProgramFiles(x86)',''))/'BraveSoftware/Brave-Browser/Application/brave.exe',
 ]
 for p in brave_cands:
  if p.is_file():return ('brave',p)
 if choice=='brave':print('Brave not found; falling back to Edge.')
 return ('edge',edge)
def _seed_offline_ui_profile(ui_dir,kind):
 default_dir=ui_dir/'Default'
 default_dir.mkdir(parents=True,exist_ok=True)
 prefs_path=default_dir/'Preferences'
 try:prefs=json.loads(prefs_path.read_text('utf8')) if prefs_path.is_file() else {}
 except (OSError,ValueError):prefs={}
 prefs['credentials_enable_service']=False
 prefs.setdefault('profile',{}).update({'password_manager_enabled':False,'exit_type':'Normal'})
 prefs.setdefault('safebrowsing',{}).update({'enabled':False,'enhanced':False})
 prefs.setdefault('spellcheck',{})['use_spelling_service']=False
 prefs.setdefault('alternate_error_pages',{})['enabled']=False
 prefs.setdefault('search',{})['suggest_enabled']=False
 prefs.setdefault('sync',{})['requested']=False
 prefs.setdefault('browser',{}).setdefault('clear_data',{}).update({'browsing_history_on_exit':True,'download_history_on_exit':True,'form_data_on_exit':True,'brave_leo_on_exit':True})
 prefs_path.write_text(json.dumps(prefs),'utf8')
 state_path=ui_dir/'Local State'
 try:state=json.loads(state_path.read_text('utf8')) if state_path.is_file() else {}
 except (OSError,ValueError):state={}
 state.setdefault('user_experience_metrics',{})['reporting_enabled']=False
 if kind=='brave':
  state.setdefault('brave',{}).setdefault('p3a',{})['enabled']=False
  state['brave'].setdefault('stats',{})['reporting_enabled']=False
 state_path.write_text(json.dumps(state),'utf8')
def _ui_flags(kind,ui_dir,lock=None):
 use_lock=offline_lock if lock is None else bool(lock)
 flags=[
  '--no-first-run',
  '--no-default-browser-check',
  '--disable-background-mode',
  '--disable-sync',
  '--disable-features='+('BraveRewards,BraveNews,BraveWallet,BraveAIChat,BraveVPN,BraveSpeedreader,MediaRouter,OptimizationHints,Translate' if kind=='brave' else 'msImplicitSignin,MediaRouter,OptimizationHints,Translate'),
 ]
 if use_lock:
  # Hard-block all non-loopback network/DNS traffic from the UI viewer window.
  flags+=[
   '--disable-background-networking',
   '--disable-component-update',
   '--disable-domain-reliability',
   '--disable-client-side-phishing-detection',
   '--disable-breakpad',
   '--disable-crash-reporter',
   '--no-pings',
   '--proxy-server=http://127.0.0.1:1',
   '--proxy-bypass-list=127.0.0.1;localhost',
   '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost',
  ]
 flags+=[
  '--user-data-dir='+str(ui_dir),
  '--app='+url+'/#token='+token,
 ]
 return flags
def show():
 kind,exe=_find_ui_browser()
 ui_dir=v/('Window-UI' if kind=='brave' else 'Window')
 _seed_offline_ui_profile(ui_dir,kind)
 sp.Popen([str(exe),*_ui_flags(kind,ui_dir)],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
def start_strict_proxy():
 if not strict_script.is_file():return None
 proc=sp.Popen([py,'-B',str(strict_script),'--host','127.0.0.1','--port',str(strict_port),'--upstream',upstream,'--flag-file',str(strict_flag)],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
 for _ in range(40):
  if proc.poll()!=None:raise RuntimeError('Strict tools proxy stopped during startup.')
  try:
   opener.open(f'http://127.0.0.1:{strict_port}/__strict/status',timeout=1).close()
   return proc
  except OSError:time.sleep(.1)
 proc.terminate()
 raise RuntimeError('Strict tools proxy did not start.')
def _upstream_online():
 hdrs={'Authorization':'Bearer '+api_key} if api_key else {}
 for ep in ('/v1/models','/health'):
  try:
   with upstream_opener.open(req.Request(upstream+ep,headers=hdrs),timeout=2):return True
  except urllib.error.HTTPError as e:
   if e.code in (200,401,403):return True
  except OSError:pass
 return False
def main():
 print(f'Starting Qwen Veil (engine: {engine_name} @ {upstream})...',flush=True)
 sproc=start_strict_proxy()
 proc=start()
 try:
  if '--check' in sys.argv:return check()
  print('Keep this window open while using Veil.')
  if not _upstream_online():print(f'Model server ({engine_name} @ {upstream}) appears offline. Start it before sending a message.')
  show()
  while proc.poll()==None:
   prompt='[O] Reopen Veil   '
   if strict_script.is_file():prompt+='[S] Toggle strict tools   '
   if 'alerts' in features:prompt+='[T] Test alert   [A] Toggle alerts   '
   choice=input(prompt+'[Q] Quit Veil\n> ').lower().strip()
   if choice=='q':break
   if choice=='o':show()
   if strict_script.is_file() and choice=='s':
    cur=not (strict_flag.is_file() and strict_flag.read_text('utf8').strip().lower()=='off')
    if cur:strict_flag.write_text('off\n','utf8');print('Strict tools (anyOf): OFF')
    else:strict_flag.write_text('on\n','utf8');print('Strict tools (anyOf): ON')
   if 'alerts' in features and choice in ('a','t'):sp.run([py,'-B','-x',bridge,'toggle' if choice=='a' else 'test'])
 finally:
  if proc.poll()==None:proc.terminate();proc.wait(timeout=8)
  if sproc and sproc.poll()==None:sproc.terminate();sproc.wait(timeout=5)
if __name__=='__main__':main()
