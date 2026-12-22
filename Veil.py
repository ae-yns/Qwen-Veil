from pathlib import Path
from urllib.parse import urlsplit
import ctypes,ipaddress,os,re,shutil,sys,subprocess as sp,time,secrets,json,urllib.request as req,urllib.error,socket,threading
from ctypes import wintypes
v=Path(__file__).resolve().parent
features=json.loads((v/'features.json').read_text('utf8'))
ui_path=v/'ui.json'
try:ui_cfg=json.loads(ui_path.read_text('utf8')) if ui_path.is_file() else {}
except (OSError,ValueError):ui_cfg={}
ui_pref=str(ui_cfg.get('browser','webview2')).lower()
offline_lock=bool(ui_cfg.get('offlineLock',True))
desktop_exe=v/'App/qwen-code-desktop.exe'
engine_path=v/'engine.json'
try:engine_cfg=json.loads(engine_path.read_text('utf8')) if engine_path.is_file() else {}
except (OSError,ValueError):engine_cfg={}
engine_name=str(engine_cfg.get('engine','basalt-ada') or 'basalt-ada')
upstream=str(engine_cfg.get('upstream','http://127.0.0.1:18082') or 'http://127.0.0.1:18082').rstrip('/')
if upstream.endswith('/v1'):upstream=upstream[:-3]
auto_sync_models=bool(engine_cfg.get('autoSyncModels',True))
profile=v/'Profile'
r=profile/'Qwen4-Local'
basalt_settings_path=r/'Basalt-Ada/settings.json'
basalt_defaults_path=r/'Basalt-Ada/defaults.json'
qwen_settings_path=profile/'.qwen/settings.json'
_MODEL_ID_RE=re.compile(r'^[A-Za-z0-9._:/+@ -]{1,160}$')
try:_bset=json.loads(basalt_settings_path.read_text('utf8'))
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
_kill_job=None
def _init_kill_job():
 global _kill_job
 if _kill_job or os.name!='nt':return _kill_job
 try:
  class _IO(ctypes.Structure):
   _fields_=[(n,ctypes.c_uint64) for n in ('r','w','o','rt','wt','ot')]
  class _BASIC(ctypes.Structure):
   _fields_=[('ut',ctypes.c_int64),('jt',ctypes.c_int64),('flags',wintypes.DWORD),('minw',ctypes.c_size_t),('maxw',ctypes.c_size_t),('apl',wintypes.DWORD),('aff',ctypes.c_size_t),('pc',wintypes.DWORD),('sc',wintypes.DWORD)]
  class _EXT(ctypes.Structure):
   _fields_=[('basic',_BASIC),('io',_IO),('pm',ctypes.c_size_t),('jm',ctypes.c_size_t),('ppm',ctypes.c_size_t),('pjm',ctypes.c_size_t)]
  k32=ctypes.WinDLL('kernel32',use_last_error=True)
  k32.CreateJobObjectW.restype=wintypes.HANDLE
  k32.CreateJobObjectW.argtypes=[wintypes.LPVOID,wintypes.LPCWSTR]
  k32.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,wintypes.LPVOID,wintypes.DWORD]
  job=k32.CreateJobObjectW(None,None)
  if not job:return None
  info=_EXT()
  info.basic.flags=0x2000 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
  if k32.SetInformationJobObject(job,9,ctypes.byref(info),ctypes.sizeof(info)):_kill_job=job
 except Exception:pass
 return _kill_job
def _track_child(proc):
 job=_init_kill_job()
 if not job or not proc or not getattr(proc,'_handle',None):return
 try:
  k32=ctypes.WinDLL('kernel32',use_last_error=True)
  k32.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
  k32.AssignProcessToJobObject(job,int(proc._handle))
 except Exception:pass
def _build_base_env():
 env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QWEN_','OPENAI_','ANTHROPIC_','GEMINI_','NODE_OPTIONS'))}
 env.update(VEIL_WINDOWS_HOME=str(Path.home()),USERPROFILE=str(profile),HOME=str(profile),APPDATA=str(profile/'AppData/Roaming'),LOCALAPPDATA=str(profile/'AppData/Local'),TEMP=str(profile/'AppData/Local/Temp'),TMP=str(profile/'AppData/Local/Temp'),QWEN_CODE_SYSTEM_SETTINGS_PATH=str(r/'Basalt-Ada/settings.json'),QWEN_CODE_SYSTEM_DEFAULTS_PATH=str(r/'Basalt-Ada/defaults.json'),QWEN_LOCAL_API_KEY=api_key,OPENAI_API_KEY=api_key,VEIL_UPSTREAM=upstream,QWEN_USAGE_STATISTICS_ENABLED='false',QWEN_TELEMETRY_ENABLED='false',BASALT_DESKTOP_DUAL_REVIEW='1',QWEN_DESKTOP_DISABLE_UPDATES='1',DO_NOT_TRACK='1',DISABLE_TELEMETRY='1',NO_PROXY=_no_proxy,no_proxy=_no_proxy)
 env.update(VEIL_BROWSER=str(int('browser' in features)),VEIL_TEMP=str(int('temp' in features)),VEIL_STRICT=str(int(strict_script.is_file())))
 if 'alerts' not in features:env.pop('BASALT_DESKTOP_DUAL_REVIEW',None)
 env['PATH']=str(r/'DocumentTools/qwen-bin')+';'+env.get('PATH','')
 return env
def _webview2_flags():
 flags=[
  '--disable-background-mode',
  '--disable-sync',
  '--disable-features=msImplicitSignin,MediaRouter,OptimizationHints,Translate',
 ]
 if offline_lock:
  flags+=[
   '--disable-background-networking',
   '--disable-component-update',
   '--disable-domain-reliability',
   '--disable-client-side-phishing-detection',
   '--disable-breakpad',
   '--disable-crash-reporter',
   '--disable-quic',
   '--no-pings',
   '--proxy-server=http://127.0.0.1:1',
   '--proxy-bypass-list=127.0.0.1;localhost;*.localhost',
  ]
 return ' '.join(flags)
def _launch_native_desktop():
 env=_build_base_env()
 wv_dir=v/'Window-WV2'
 wv_dir.mkdir(parents=True,exist_ok=True)
 env.update(
  QWEN_DESKTOP_RUNTIME_DIR=str(runtime),
  QWEN_DESKTOP_WORKSPACE=str(v/'Workspace'),
  QWEN_DEFAULT_WORKSPACE_DIR=str(v/'Workspace'),
  WEBVIEW2_USER_DATA_FOLDER=str(wv_dir),
  WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=_webview2_flags(),
 )
 proc=sp.Popen([str(desktop_exe)],cwd=str(v/'Workspace'),env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
 _track_child(proc)
 return proc
def _ensure_safe_omni_setting():
 data=_read_basalt_settings()
 if not data:return
 want=bool((data.get('omni') or {}).get('enabled'))
 if want and not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
  data.setdefault('omni',{})['enabled']=False
  _write_json_atomic(basalt_settings_path,data)
def _supervise_native():
 _ensure_safe_omni_setting()
 if auto_sync_models:
  _sync_models_from_upstream(quiet=True)
 sproc=start_strict_proxy(reuse_existing=True)
 dproc=None
 try:
  dproc=_launch_native_desktop()
  dproc.wait()
 finally:
  if dproc and dproc.poll()==None:
   try:dproc.terminate();dproc.wait(timeout=5)
   except Exception:pass
  if sproc and sproc.poll()==None:
   try:sproc.terminate();sproc.wait(timeout=5)
   except Exception:pass
def start():
 with socket.socket() as sock:sock.bind(('127.0.0.1',port))
 env=_build_base_env()
 env['QWEN_SERVER_TOKEN']=token
 proc=sp.Popen([runtime/'node/node.exe',runtime/'lib/cli-entry.js','serve','--hostname','127.0.0.1','--port',str(port),'--web','--require-auth','--no-token-qr','--workspace',v/'Workspace','--conversations-dir',v/'Conversations'],cwd=v/'Workspace',env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
 _track_child(proc)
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
  # Hard-block all non-loopback network traffic from the UI viewer window without triggering Chromium's unsupported-flag infobar.
  flags+=[
   '--disable-background-networking',
   '--disable-component-update',
   '--disable-domain-reliability',
   '--disable-client-side-phishing-detection',
   '--disable-breakpad',
   '--disable-crash-reporter',
   '--disable-quic',
   '--no-pings',
   '--proxy-server=http://127.0.0.1:1',
   '--proxy-bypass-list=127.0.0.1;localhost',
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
def _base_pythonw():
 cfg=r/'venv/pyvenv.cfg'
 if cfg.is_file():
  try:
   for line in cfg.read_text('utf8',errors='ignore').splitlines():
    if line.lower().startswith('home') and '=' in line:
     cand=Path(line.split('=',1)[1].strip())/'pythonw.exe'
     if cand.is_file():return cand
  except OSError:pass
 cand=Path(sys.base_prefix)/'pythonw.exe'
 return cand if cand.is_file() else None
def start_strict_proxy(reuse_existing=False):
 if not strict_script.is_file():return None
 if reuse_existing:
  try:
   opener.open(f'http://127.0.0.1:{strict_port}/__strict/status',timeout=0.5).close()
   return None
  except OSError:pass
 pyw=_base_pythonw()
 if pyw:
  proc=sp.Popen([str(pyw),'-B',str(strict_script),'--host','127.0.0.1','--port',str(strict_port),'--upstream',upstream,'--flag-file',str(strict_flag)],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,close_fds=True)
 else:
  proc=sp.Popen([py,'-B',str(strict_script),'--host','127.0.0.1','--port',str(strict_port),'--upstream',upstream,'--flag-file',str(strict_flag)],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,close_fds=True,creationflags=sp.CREATE_NO_WINDOW)
 _track_child(proc)
 for _ in range(40):
  if proc.poll()!=None:raise RuntimeError('Strict tools proxy stopped during startup.')
  try:
   opener.open(f'http://127.0.0.1:{strict_port}/__strict/status',timeout=1).close()
   return proc
  except OSError:time.sleep(.1)
 proc.terminate()
 raise RuntimeError('Strict tools proxy did not start.')
def _provider_base_url():
 return f'http://127.0.0.1:{strict_port}/v1' if strict_script.is_file() else f'{upstream}/v1'
def _read_basalt_settings():
 try:return json.loads(basalt_settings_path.read_text('utf8'))
 except (OSError,ValueError):return {}
def _write_json_atomic(path,data):
 tmp=path.with_name(path.name+'.tmp')
 tmp.write_text(json.dumps(data,indent=2),'utf8')
 tmp.replace(path)
def _fetch_upstream_models(timeout=1.5):
 hdrs={'Accept':'application/json'}
 if api_key:hdrs['Authorization']='Bearer '+api_key
 found=[]
 try:
  with upstream_opener.open(req.Request(upstream+'/v1/models',headers=hdrs),timeout=timeout) as resp:
   data=json.loads(resp.read(2_000_000).decode('utf8',errors='replace'))
   for item in data.get('data') or []:
    mid=item.get('id').strip() if isinstance(item,dict) and isinstance(item.get('id'),str) else ''
    if mid and _MODEL_ID_RE.fullmatch(mid) and mid not in found:found.append(mid)
   return True,found
 except urllib.error.HTTPError as e:
  if e.code in (401,403):return True,[]
 except (OSError,ValueError):pass
 try:
  with upstream_opener.open(req.Request(upstream+'/health',headers=hdrs),timeout=timeout) as resp:
   raw=resp.read(256_000).decode('utf8',errors='replace')
   try:
    info=json.loads(raw)
    mid=info.get('model').strip() if isinstance(info,dict) and isinstance(info.get('model'),str) else ''
    if mid and _MODEL_ID_RE.fullmatch(mid):found.append(mid)
   except ValueError:pass
   return True,found
 except urllib.error.HTTPError as e:
  if e.code in (401,403):return True,[]
 except OSError:pass
 return False,[]
def _make_provider_entry(mid,base_url):
 return {'id':mid,'name':mid,'baseUrl':base_url,'envKey':'QWEN_LOCAL_API_KEY','generationConfig':{'contextWindowSize':131072,'timeout':600000,'streamIdleTimeoutMs':120000,'maxRetries':3,'modalities':{'image':True}}}
def _sync_models_from_upstream(quiet=True):
 online,live=_fetch_upstream_models(timeout=1.5)
 if not online:return False,[]
 if not live:return True,[]
 data=_read_basalt_settings()
 provs=list((data.get('modelProviders') or {}).get('openai') or [])
 existing={p.get('id') for p in provs if isinstance(p,dict) and p.get('id')}
 base_url=provs[0].get('baseUrl') if provs and isinstance(provs[0],dict) and provs[0].get('baseUrl') else _provider_base_url()
 added=[]
 for mid in live:
  if mid not in existing:
   provs.append(_make_provider_entry(mid,base_url))
   existing.add(mid)
   added.append(mid)
 if added:
  data.setdefault('modelProviders',{})['openai']=provs
  _write_json_atomic(basalt_settings_path,data)
  if not quiet:print(f'Synced {len(added)} new model(s) from server: {", ".join(added)}',flush=True)
 return True,added
def _set_default_model(mid):
 try:
  d=json.loads(basalt_defaults_path.read_text('utf8')) if basalt_defaults_path.is_file() else {'$version':4}
 except (OSError,ValueError):d={'$version':4}
 d.setdefault('model',{})['name']=mid
 _write_json_atomic(basalt_defaults_path,d)
 try:
  q=json.loads(qwen_settings_path.read_text('utf8')) if qwen_settings_path.is_file() else {'$version':4}
  q.setdefault('model',{})['name']=mid
  _write_json_atomic(qwen_settings_path,q)
 except (OSError,ValueError):pass
def _manage_models():
 data=_read_basalt_settings()
 provs=list((data.get('modelProviders') or {}).get('openai') or [])
 base_url=provs[0].get('baseUrl') if provs and isinstance(provs[0],dict) and provs[0].get('baseUrl') else _provider_base_url()
 try:cur_def=json.loads(basalt_defaults_path.read_text('utf8')).get('model',{}).get('name','')
 except (OSError,ValueError):cur_def=''
 print('\nConfigured models:')
 for i,p in enumerate(provs,1):
  mid=p.get('id','')
  tag=' (default)' if mid==cur_def else ''
  print(f'  {i}  {mid}{tag}')
 act=input('[1] Sync from server  [2] Add model(s)  [3] Set default  [4] Remove  [Enter] Back\n> ').strip()
 if act=='1':
  ok,added=_sync_models_from_upstream(quiet=False)
  if not ok:print(f'Server ({upstream}) did not respond.')
  elif not added:print('All server models are already listed.')
  else:print('Temporary Chat sees new models right away; restart Veil to refresh Normal Chat.')
 elif act=='2':
  raw=input('Enter model ID(s) (comma-separated): ').strip()
  added=[]
  existing={p.get('id') for p in provs if isinstance(p,dict)}
  for part in raw.split(','):
   mid=part.strip()
   if not mid:continue
   if not _MODEL_ID_RE.fullmatch(mid):print(f'Skipped invalid model ID: {mid}');continue
   if mid not in existing:
    provs.append(_make_provider_entry(mid,base_url));existing.add(mid);added.append(mid)
  if added:
   data.setdefault('modelProviders',{})['openai']=provs
   _write_json_atomic(basalt_settings_path,data)
   print('Added:',', '.join(added))
   print('Temporary Chat sees new models right away; restart Veil to refresh Normal Chat.')
 elif act=='3' and provs:
  pick=input(f'Choose 1-{len(provs)} as default: ').strip()
  if pick.isdigit() and 1<=int(pick)<=len(provs):
   idx=int(pick)-1
   chosen=provs.pop(idx)
   provs.insert(0,chosen)
   data.setdefault('modelProviders',{})['openai']=provs
   _write_json_atomic(basalt_settings_path,data)
   _set_default_model(chosen['id'])
   print('Default model set to:',chosen['id'],'(restart Veil to apply to Normal Chat).')
 elif act=='4' and len(provs)>1:
  pick=input(f'Choose 1-{len(provs)} to remove: ').strip()
  if pick.isdigit() and 1<=int(pick)<=len(provs):
   removed=provs.pop(int(pick)-1)
   data.setdefault('modelProviders',{})['openai']=provs
   _write_json_atomic(basalt_settings_path,data)
   if removed.get('id')==cur_def and provs:_set_default_model(provs[0]['id'])
   print('Removed:',removed.get('id'))
 elif act=='4':
  print('Keep at least one configured model.')
def _upstream_online():
 ok,_=_fetch_upstream_models(timeout=2)
 return ok
def main():
 if '--models' in sys.argv:
  _manage_models()
  return
 if '--supervise-native' in sys.argv:
  _supervise_native()
  return
 use_native=(ui_pref=='webview2' and desktop_exe.is_file() and '--check' not in sys.argv and '--console' not in sys.argv)
 if use_native:
  pyw=_base_pythonw()
  if pyw:
   sp.Popen([str(pyw),'-B',str(Path(__file__).resolve()),'--supervise-native'],cwd=str(v),stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,close_fds=True,creationflags=getattr(sp,'CREATE_NEW_PROCESS_GROUP',0))
  else:
   sp.Popen([py,'-B',str(Path(__file__).resolve()),'--supervise-native'],cwd=str(v),stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,close_fds=True,creationflags=sp.CREATE_NO_WINDOW)
  return
 print(f'Starting Qwen Veil (engine: {engine_name} @ {upstream})...',flush=True)
 _ensure_safe_omni_setting()
 server_online=None
 if auto_sync_models:
  server_online,added=_sync_models_from_upstream(quiet=False)
 sproc=start_strict_proxy()
 proc=start()
 try:
  if '--check' in sys.argv:return check()
  print('Keep this window open while using Veil.')
  if server_online is False or (server_online is None and not _upstream_online()):
   print(f'Model server ({engine_name} @ {upstream}) appears offline. Start it before sending a message.')
  show()
  while proc.poll()==None:
   prompt='[O] Reopen Veil   [M] Models   '
   if strict_script.is_file():prompt+='[S] Toggle strict tools   '
   if 'alerts' in features:prompt+='[T] Test alert   [A] Toggle alerts   '
   try:choice=input(prompt+'[Q] Quit Veil\n> ').lower().strip()
   except (EOFError,KeyboardInterrupt):break
   if choice=='q':break
   if choice=='o':show()
   if choice=='m':_manage_models()
   if strict_script.is_file() and choice=='s':
    cur=not (strict_flag.is_file() and strict_flag.read_text('utf8').strip().lower()=='off')
    if cur:strict_flag.write_text('off\n','utf8');print('Strict tools (anyOf): OFF')
    else:strict_flag.write_text('on\n','utf8');print('Strict tools (anyOf): ON')
   if 'alerts' in features and choice in ('a','t'):sp.run([py,'-B','-x',bridge,'toggle' if choice=='a' else 'test'])
 finally:
  if proc.poll()==None:proc.terminate();proc.wait(timeout=8)
  if sproc and sproc.poll()==None:sproc.terminate();sproc.wait(timeout=5)
if __name__=='__main__':main()
