"""Watch only the disposable Brave browser. Never attach to the user's other browsers."""
import os,json,sys,time,subprocess,ctypes
from pathlib import Path
def _pid_alive(pid):
 try:
  k=ctypes.WinDLL('kernel32',use_last_error=True)
  k.OpenProcess.restype=ctypes.c_void_p
  h=k.OpenProcess(0x100000,0,int(pid))
  if not h:return False
  try:return k.WaitForSingleObject(ctypes.c_void_p(h),0)==258
  finally:k.CloseHandle(ctypes.c_void_p(h))
 except Exception:return False
def active(profile):
 try:
  data=json.loads((profile/'navigation-ready.json').read_text())
  if data['key']!=(profile/'DevToolsActivePort').read_text():return False
  return _pid_alive(data['pid'])
 except Exception:return False
def require(profile):
 if not active(profile):raise RuntimeError('Site guard unavailable. Restart Qwen Brave using Close and Start.')
def start(profile):
 child=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),str(profile)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
 for _ in range(120):
  if active(profile):return
  if child.poll() is not None:break
  time.sleep(.1)
 raise RuntimeError('Site guard did not start. Close and restart the dedicated browser.')
def stop(profile):
 marker=profile/'navigation-ready.json'
 if not marker.exists():return
 try:pid=int(json.loads(marker.read_text()).get('pid',0))
 except Exception:pid=0
 if pid and pid!=os.getpid():
  for _ in range(15):
   if not _pid_alive(pid):break
   time.sleep(.1)
  if _pid_alive(pid):
   try:
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.restype=ctypes.c_void_p
    h=k.OpenProcess(0x0001|0x100000,0,pid)
    if h:
     try:
      k.TerminateProcess(ctypes.c_void_p(h),0)
      k.WaitForSingleObject(ctypes.c_void_p(h),2000)
     finally:k.CloseHandle(ctypes.c_void_p(h))
   except Exception:pass
 marker.unlink(missing_ok=True)
def decide(x,main,policy):
 is_resp=('responseStatusCode' in x) or ('responseErrorReason' in x)
 if 'responseErrorReason' in x and 'responseStatusCode' not in x:return
 if main:
  url=x['request']['url']
  policy.site(url)
  method=x['request']['method']
  if not is_resp:
   if method!='GET':policy.submit(url,method)
   else:policy.sensitive(url)
 if 'responseStatusCode' in x and x['responseStatusCode'] not in (204,301,302,303,304,307,308):
  return policy.response(x['request']['url'],x.get('responseHeaders',[]),status=x['responseStatusCode'])
import base64,select,re,tempfile
from email.message import Message
from urllib.parse import urlsplit,unquote
def mode(profile):
 import navigation
 return 'autosave' if auto() else navigation.full_access_mode(profile)
def native(profile):
 return mode(profile) in ('persistent','session')
def marker(profile):
 import session_memory as sm
 key=(profile/'DevToolsActivePort').read_text()
 with sm._region(key,'outcome',True) as mem:return mem[544:560]
def note(policy,message):
 mem=getattr(policy,'outcome',None)
 if mem is not None:
  mem[544:560]=os.urandom(16)
  mem[32:544]=message.encode('utf8')[:511].ljust(512,b'\0')
def outcome(profile):
 import session_memory as sm
 key=(profile/'DevToolsActivePort').read_text()
 with sm._region(key,'outcome',True) as mem:
  if mem[:32]!=sm._digest(key,'outcome'):return ''
  return mem[32:544].rstrip(b'\0').decode('utf8','replace')
def failure(policy,err):
 if isinstance(err,PermissionError):msg='Permission denied, Save As cancelled, or mode changed.'
 elif isinstance(err,FileExistsError):msg='File already exists. Choose a new name.'
 elif isinstance(err,TimeoutError):msg='Transfer timed out.'
 elif isinstance(err,OSError):msg='Cannot write the file. Check the directory, disk space and NTFS support.'
 elif isinstance(err,ValueError):msg='File response incomplete or unsupported. Use a direct HTTPS link.'
 else:msg='Transfer interrupted. No complete file confirmed.'
 note(policy,'Download failed: '+msg)
def suggestion(x):
 h=Message()
 for header in x.get('responseHeaders',[]):
  if header['name'].lower()=='content-disposition':h['Content-Disposition']=header['value']
 name=h.get_filename() or unquote(urlsplit(x['request']['url']).path.split('/')[-1]) or 'download.bin'
 name=re.sub(r'[^\w .()-]','_',name).strip(' .')[-120:]
 if not name or os.path.isreserved(name) or name.casefold() in ('desktop.ini','autorun.inf'):return 'download.bin'
 return name
def choose(name):
 import tkinter as tk
 from tkinter import filedialog
 root=tk.Tk()
 try:
  root.withdraw()
  root.attributes('-topmost',True)
  result=filedialog.asksaveasfilename(parent=root,title='Save approved download under a new name',initialfile=name,confirmoverwrite=False)
  if not result:raise PermissionError()
  dest=Path(result)
  if dest.exists() or not dest.is_absolute() or dest.drive.startswith('\\') or os.path.isreserved(str(dest)):raise PermissionError()
  return dest
 finally:root.destroy()
def save_stream(w,sid,x,dest,selected,reader=None,expected=None):
 request=x['requestId']
 def ensure():
  w.check()
  if mode(w.policy.profile)!=selected or sid not in w.frames:raise PermissionError()
 ensure()
 handle=None if reader else w.rpc('Fetch.takeResponseBodyAsStream',sid,requestId=request)['stream']
 tmp=None
 try:
  with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='.qwen-',suffix='.part',delete=False) as f:
   tmp=Path(f.name)
   with open(str(tmp)+':Zone.Identifier','wb') as zone:zone.write(b'[ZoneTransfer]\r\nZoneId=3\r\n')
   while True:
    ensure()
    r=reader(f.tell()) if reader else w.rpc('IO.read',sid,handle=handle,size=262144)
    data=r['data']
    f.write(base64.b64decode(data,validate=True) if r.get('base64Encoded') else data.encode())
    if expected is not None and f.tell()>expected:raise ValueError()
    if r.get('eof'):break
    if not data:raise ValueError()
   if expected is not None and f.tell()!=expected:raise ValueError()
  ensure()
  tmp.rename(dest)
  tmp=None
 finally:
  if tmp:tmp.unlink(missing_ok=True)
  if handle:w.send('IO.close',sid,handle=handle)

AUTO=Path(__file__).resolve().with_name('AUTO_SAVE')
def auto():
 try:return AUTO.read_bytes()==b'on\n'
 except OSError:return False
def default_folder():
 import winreg
 with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
  return os.path.expandvars(winreg.QueryValueEx(key,'{374DE290-123F-4565-9164-39C4925E467B}')[0].replace('%USERPROFILE%',os.environ.get('VEIL_WINDOWS_HOME',str(Path.home()))))
def folder(value):
 p=Path(value)
 if not p.is_absolute() or not re.fullmatch('[a-zA-Z]:',p.drive) or ':' in str(p)[2:] or '..' in p.parts:raise ValueError('Use an absolute local folder')
 if ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) not in (2,3):raise ValueError('Local drives only')
 for part in [*reversed(p.parents),p]:
  if part.is_symlink() or part.is_junction():raise ValueError('Select the actual local folder, not a link')
 if not p.is_dir():raise ValueError('Choose an existing folder')
 return p.resolve(strict=True)
def destination(profile,value=None):
 import session_memory as sm
 key=(profile/'DevToolsActivePort').read_text()
 with sm._region(key,'destination') as mem:
  if mem[:32]!=sm._digest(key,'destination'):raise PermissionError('Restart isolated Brave')
  if value is not None:
   if not auto():raise PermissionError('Enable Auto-save yourself first')
   data=b'' if value=='default' else str(folder(value)).encode()
   if len(data)>4000:raise ValueError('Folder name too long')
   mem[32:4032]=data.ljust(4000,b'\0')
  return folder(mem[32:4032].rstrip(b'\0').decode() or default_folder())
def automatic(policy,name):
 base=destination(policy.profile)
 proposed=base/name
 for i in range(10000):
  candidate=proposed if not i else base/f'{proposed.stem} ({i}){proposed.suffix}'
  if not os.path.lexists(candidate):return candidate
 raise FileExistsError()


CAPTURE=r'''(()=>{
 if(window!==top||location.protocol!=='https:'||window.__qwenReadLocalFile)return;
 const files=new Map(),seen=new WeakSet();let next=0,total=0;
 const release=id=>{const v=files.get(id);if(v){files.delete(id);total-=v.size}};
 Object.defineProperty(window,'__qwenReadLocalFile',{value:async(id,pos)=>{
  const v=files.get(id);
  if(pos<0){release(id);return true}
  if(!v)throw Error('Expired');
  const data=new Uint8Array(await v.slice(pos,pos+196608).arrayBuffer());
  let str='';for(let i=0;i<data.length;i+=8192)str+=String.fromCharCode(...data.subarray(i,i+8192));
  return {base64Encoded:true,data:btoa(str),eof:pos+data.length>=v.size};
 }});
 async function observe(a){
  if(!a||!a.hasAttribute('download')||seen.has(a)||!/^(blob:|data:)/i.test(a.href))return;
  seen.add(a);queueMicrotask(()=>seen.delete(a));
  const name=a.download,id=++next;
  try{
   const blob=await (await fetch(a.href)).blob();
   if(files.size>=4||total+blob.size>134217728)throw Error();
   files.set(id,blob);total+=blob.size;setTimeout(()=>release(id),120000);
   window.__qwenGenerated(JSON.stringify({id,name,size:blob.size}));
  }catch{release(id);window.__qwenGenerated(JSON.stringify({id,name,size:-1}))}
 }
 addEventListener('click',e=>{if(!e.defaultPrevented)observe(e.composedPath().find(x=>x instanceof HTMLAnchorElement))},false);
 const click=HTMLAnchorElement.prototype.click;
 HTMLAnchorElement.prototype.click=function(){if(!this.isConnected)observe(this);return click.call(this)};
})();'''
class Watch:
 def __init__(self,ws,policy,ready,check):
  self.ws,self.policy,self.ready,self.check=ws,policy,ready,check
  self.seq=0;self.pending={};self.frames={};self.targets={};self.enabled=set();self.loaded=set();self.primary=None;self.started=False;self.downloads={}
 def send(self,method,sid=None,**params):
  self.seq+=1
  v=dict(id=self.seq,method=method,params=params)
  if sid:v['sessionId']=sid
  self.pending[self.seq]=(method,sid)
  self.ws.send(json.dumps(v))
 def begin(self):
  self.behavior=None
  self.queue=[];self.contexts={}
  self.sync()
 def sync(self):
  target='default' if native(self.policy.profile) else 'deny'
  if self.behavior!=target:
   self.behavior=target
   self.send('Browser.setDownloadBehavior',behavior=target,eventsEnabled=True)
 def rpc(self,method,sid,**params):
  self.send(method,sid,**params)
  ident=self.seq
  old=self.ws.gettimeout()
  try:
   self.ws.settimeout(45)
   while True:
    e=json.loads(self.ws.recv())
    if e.get('id')==ident:
     if 'error' in e:raise RuntimeError('Download interrupted')
     return e['result']
    if e.get('method') in ('Runtime.consoleAPICalled','Runtime.exceptionThrown'):continue
    if len(self.queue)>4096:raise RuntimeError('Browser busy')
    self.queue.append(e)
  finally:
   self.pending.pop(ident,None)
   self.ws.settimeout(old)
 def generated(self,sid,x):
  import navigation
  if native(self.policy.profile) or sid not in self.frames:return
  ctx=x['executionContextId']
  info=json.loads(x['payload'])
  idx=info['id']
  if type(idx)!=int or idx<1 or idx>2147483647:raise ValueError()
  frame=self.rpc('Page.getFrameTree',sid)['frameTree']['frame']
  source=navigation.origin(frame['url'])
  if self.contexts.get((sid,ctx))!=(frame['id'],source):raise PermissionError()
  self.policy.site(frame['url'])
  def read(pos):
   v=self.rpc('Runtime.evaluate',sid,contextId=ctx,expression='globalThis.__qwenReadLocalFile('+str(idx)+','+str(pos)+')',awaitPromise=True,returnByValue=True,timeout=15000)
   return v['result']['value']
  try:
   size=info['size']
   if type(size)!=int or not 0<=size<=134217728:raise ValueError()
   title=re.sub(r'[^\w .()-]','_',str(info['name']))[:120] or 'download.bin'
   self.download(sid,dict(requestId='',request=dict(url=source+'/'),responseStatusCode=200,responseHeaders=[dict(name='content-disposition',value='attachment; filename="'+title+'"')]),read,size)
  finally:
   try:read(-1)
   except Exception:pass
 def download(self,sid,x,reader=None,expected=None):
  if native(self.policy.profile):return
  note(self.policy,'Download pending.')
  try:
   result=self.transfer(sid,x,reader,expected)
   if result:note(self.policy,'Download saved. Verify the destination.')
   return result
  except Exception as err:
   failure(self.policy,err)
   raise
 def transfer(self,sid,x,reader,expected):
  import navigation
  profile=self.policy.profile
  selected=mode(profile)
  if selected in ('session','persistent'):return
  url=x['request']['url']
  source=navigation.origin(url)
  headers={h['name'].lower():h['value'] for h in x.get('responseHeaders',[])}
  if x.get('responseStatusCode')==206:
   match=re.fullmatch(r'bytes 0-(\d+)/(\d+)',headers.get('content-range',''),re.I)
   if not match or int(match[1])+1!=int(match[2]):raise ValueError()
   expected=int(match[2])
  elif x.get('responseStatusCode')!=200:raise ValueError()
  if headers.get('content-encoding','identity').lower()=='identity' and 'content-length' in headers:
   length=int(headers['content-length'])
   if expected is not None and length!=expected:raise ValueError()
   expected=length
  name=suggestion(x)
  if not reader:self.policy.site(url)
  if selected=='autosave':
   dest=automatic(self.policy,name)
  else:
   navigation.approve('Allow this download?',f'File: {name}\nFrom: {source}\n\nOnly this response. Choose a new filename in Save As.')
   dest=choose(name)
  save_stream(self,sid,x,dest,selected,reader,expected)
  if not reader:self.send('Fetch.failRequest',sid,requestId=x['requestId'],errorReason='Aborted')
  return True

 def attach(self):
  self.send('Target.setAutoAttach',autoAttach=True,flatten=True,waitForDebuggerOnStart=True,filter=[{'type':'page','exclude':False},{'exclude':True}])
 def _drop(self,sid):
  self.frames.pop(sid,None);self.targets.pop(sid,None);self.enabled.discard(sid);self.loaded.discard(sid)
  if self.primary==sid:self.primary=next(iter(self.frames),None)
 def process(self,e):
  sid=e.get('sessionId')
  if 'id' in e:
   method,sid=self.pending.pop(e['id'],('',None))
   if 'error' in e:
    if method=='Browser.cancelDownload' and self.behavior=='deny':return
    if method in ('Browser.setDownloadBehavior','Browser.cancelDownload','Target.setAutoAttach') or (not self.started and method in ('Fetch.enable','Page.getFrameTree','Runtime.runIfWaitingForDebugger')):
     raise RuntimeError('Cannot start navigation checks')
    if sid in self.frames and method in ('Fetch.enable','Page.getFrameTree','Runtime.runIfWaitingForDebugger'):
     msg=str(e['error'])
     tid=self.targets.get(sid)
     self._drop(sid)
     if tid and 'not found' not in msg.lower() and '-32001' not in msg:
      self.send('Target.closeTarget',targetId=tid)
    return
   if method=='Browser.setDownloadBehavior' and not getattr(self,'attached',False):
    self.attached=True;self.attach()
   if method=='Page.getFrameTree' and sid in self.frames:
    self.frames[sid]=e['result']['frameTree']['frame']['id']
    self.send('Runtime.enable',sid)
    self.send('Runtime.addBinding',sid,name='__qwenGenerated')
    self.send('Page.addScriptToEvaluateOnNewDocument',sid,source=CAPTURE)
    self.send('Fetch.enable',sid,patterns=[dict(resourceType='Document',requestStage=v) for v in ('Request','Response')])
   elif method=='Fetch.enable' and sid in self.frames:
    self.enabled.add(sid)
    self.send('Runtime.runIfWaitingForDebugger',sid)
   elif method=='Runtime.runIfWaitingForDebugger' and sid in self.enabled and not self.started:
    self.started=True;self.ready()
   return
  x=e.get('params',{})
  if e['method']=='Runtime.executionContextCreated':
   c=x['context'];aux=c.get('auxData',{})
   if aux.get('isDefault'):self.contexts[(sid,c['id'])]=(aux.get('frameId'),c.get('origin'))
   return
  if e['method']=='Runtime.executionContextDestroyed':
   self.contexts.pop((sid,x.get('executionContextId')),None);return
  if e['method'] in ('Runtime.executionContextsCleared','Target.detachedFromTarget'):
   old=x.get('sessionId',sid)
   self.contexts={k:v for k,v in self.contexts.items() if k[0]!=old}
  if e['method']=='Runtime.bindingCalled' and x.get('name')=='__qwenGenerated':
   try:self.generated(sid,x)
   except Exception as err:failure(self.policy,err)
   return
  if e['method']=='Browser.downloadWillBegin':
   if not native(self.policy.profile):
    self.send('Browser.cancelDownload',guid=x['guid'])
    if not x.get('url','').startswith(('blob:','data:')):note(self.policy,'Native download blocked. Use a direct HTTPS file link.')
   else:note(self.policy,'Brave Save As requested. Completion is not confirmed.')
   return
  if e['method']=='Target.attachedToTarget':
   s=x['sessionId']
   tid=x['targetInfo']['targetId']
   self.targets[s]=tid
   self.frames[s]=tid
   if self.primary is None:self.primary=s
   self.send('Page.getFrameTree',s)
  elif e['method']=='Target.detachedFromTarget':
   self._drop(x['sessionId'])
  elif e['method']=='Fetch.requestPaused':
   is_resp=('responseStatusCode' in x) or ('responseErrorReason' in x)
   main=sid in self.frames and x.get('frameId') in (None,self.frames[sid])
   try:
    self.check()
    if sid not in self.frames:raise PermissionError()
    if decide(x,main,self.policy) and self.download(sid,x):return
    self.check()
   except Exception:
    self.send('Fetch.failRequest',sid,requestId=x['requestId'],errorReason='BlockedByClient')
    if main and sid!=self.primary and sid not in self.loaded and len(self.frames)>1 and self.targets.get(sid):
     self.send('Target.closeTarget',targetId=self.targets[sid])
   else:
    if main and x['request']['url']!='about:blank' and 'responseErrorReason' not in x:self.loaded.add(sid)
    if is_resp:self.send('Fetch.continueResponse',sid,requestId=x['requestId'])
    else:
     args={}
     headers=x['request'].get('headers',{})
     if main and not native(self.policy.profile) and x['request']['method']=='GET' and any(k.lower()=='range' for k in headers):
      args['headers']=[dict(name=k,value=v) for k,v in headers.items() if k.lower() not in ('range','if-range')]
     self.send('Fetch.continueRequest',sid,requestId=x['requestId'],**args)
def main():
 import browser as b,navigation as n
 profile=Path(sys.argv[1]) if len(sys.argv)>1 else b.profile
 port=b.endpoint(profile)
 if not port:raise RuntimeError('Browser endpoint not found')
 policy=n.Policy(profile)
 import session_memory
 session_memory.serve(policy)
 policy.outcome=session_memory._region(policy.key,'outcome')
 policy.outcome[:32]=session_memory._digest(policy.key,'outcome')
 note(policy,'No download handled in this session.')
 policy.dest=session_memory._region(policy.key,'destination')
 policy.dest[:32]=session_memory._digest(policy.key,'destination')
 policy.dest[32:4032]=bytes(4000)
 marker=profile/'navigation-ready.json'
 path=policy.key.splitlines()[1]
 ws=n.websocket.create_connection('ws://127.0.0.1:'+port+path,suppress_origin=True,timeout=8,http_no_proxy=['127.0.0.1'])
 def check():
  b.check()
  if policy.marker.read_text()!=policy.key:raise RuntimeError('Session changed')
 def ready():
  check()
  marker.write_text(json.dumps({'pid':os.getpid(),'key':policy.key}))
 w=Watch(ws,policy,ready,check)
 try:
  w.begin()
  ws.settimeout(None)
  while True:
   current=auto()
   if not current and policy.dest[32]:policy.dest[32:4032]=bytes(4000)
   w.sync()
   if w.queue:
    w.process(w.queue.pop(0))
    continue
   if not select.select([ws.sock],[],[],.15)[0]:continue
   raw=ws.recv()
   if not raw:break
   w.process(json.loads(raw))
 except Exception:
  try:ws.send(json.dumps(dict(id=99999999,method='Browser.close')))
  except Exception:pass
  raise
 finally:
  try:ws.close()
  except Exception:pass
  try:
   if marker.exists() and json.loads(marker.read_text()).get('pid')==os.getpid():marker.unlink(missing_ok=True)
  except Exception:pass
  try:
   gone=False
   for _ in range(20):
    if not b.endpoint(profile):gone=True;break
    time.sleep(.5)
   if gone and b.profile==profile:
    for _ in range(3):
     try:
      b.wipe();break
     except Exception:
      time.sleep(1)
  except Exception:pass
if __name__=='__main__':main()
