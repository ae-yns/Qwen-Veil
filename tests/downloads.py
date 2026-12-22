import sys,os,threading,subprocess,json,time,select,http.server,tempfile
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'browser'
sys.path.extend([str(base),str(base/'lib')])
import site_guard as g,navigation as n,session_memory as sm
import websocket
class Server(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  self.send_response(200)
  self.send_header('Content-Type','application/octet-stream')
  self.send_header('Content-Disposition','attachment; filename="fixture.bin"')
  self.send_header('Content-Length',str(len(payload)))
  self.end_headers();self.wfile.write(payload)
payload=bytes(range(256))*2500

folder=Path(tempfile.mkdtemp(dir=Path.cwd()))
profile=folder/'brave';profile.mkdir()
(profile/'DevToolsActivePort').write_text(folder.name)
g.AUTO=folder/'AUTO_SAVE'
n.FULL_FLAG=folder/'FULL_ACCESS'
n.FULL_FLAG.write_text('downloads')
p=n.Policy(profile)
p.dest=sm._region(p.key,'destination')
p.dest[:32]=sm._digest(p.key,'destination')
payload=bytes(range(256))*2500
calls=[]
def ask(*args):
 calls.append(True)
 if not consent:raise PermissionError()
n.approve=ask
g.choose=lambda name:folder/name
class WS:
 def send(self,d):self.sent=json.loads(d)
 def gettimeout(self):return 10
 def settimeout(self,t):pass
 def recv(self):
  if self.sent['method']=='Fetch.takeResponseBodyAsStream':r={'stream':'a'}
  else:
   if interrupt:g.AUTO.unlink(missing_ok=True)
   r=dict(data=g.base64.b64encode(payload).decode(),base64Encoded=True,eof=True)
  return json.dumps(dict(id=self.sent['id'],result=r))
ws=WS()
w=g.Watch(ws,p,lambda:None,lambda:None)
w.begin()
w.frames['tab']='frame'
interrupt=False
def run():
 w.sync()
 w.process(dict(method='Fetch.requestPaused',sessionId='tab',params=dict(requestId='test',request=dict(url='https://example.org/file',method='GET'),responseStatusCode=200,responseHeaders=[dict(name='Content-Disposition',value='attachment; filename="fixture.bin"')])))
consent=False
run()
assert len(calls)==1 and not (folder/'fixture.bin').exists()
consent=True
run()
assert len(calls)==2 and (folder/'fixture.bin').read_bytes()==payload
consent=False
run()
assert len(calls)==3
g.AUTO.write_bytes(b'on\n')
print('Default',g.destination(profile))
g.destination(profile,str(folder))
run()
assert (folder/'fixture (1).bin').read_bytes()==payload and len(calls)==3
assert b'ZoneId=3' in Path(str(folder/'fixture (1).bin')+':Zone.Identifier').read_bytes()
interrupt=True
run()
assert not (folder/'fixture (2).bin').exists() and not list(folder.glob('*.part'))
run()
assert len(calls)==4
n.FULL_FLAG.write_text('enabled')
run()
assert w.behavior=='default' and ws.sent['method']=='Fetch.continueResponse'
print('PASS simulated browser, real writes: deny, approve, deny, auto, duplicate, zone, midstream off, native')

g.AUTO.write_bytes(b'on\n')
interrupt=False
g.destination(profile,str(folder))
p.outcome=sm._region(p.key,'outcome')
p.outcome[:32]=sm._digest(p.key,'outcome')
def resp(status,headers):
 return dict(requestId='partial',request=dict(url='https://example.org/something',method='GET'),responseStatusCode=status,responseHeaders=[dict(name='Content-Disposition',value='attachment; filename="range.bin"')]+headers)
def checkrange(spec):
 w.process(dict(method='Fetch.requestPaused',sessionId='tab',params=resp(206,[dict(name='Content-Range',value=spec)])))
checkrange('bytes 100-199/200')
assert not (folder/'range.bin').exists() and 'incomplete' in g.outcome(profile)
checkrange('bytes 0-639999/640000')
assert (folder/'range.bin').read_bytes()==payload
w.process(dict(method='Fetch.requestPaused',sessionId='tab',params=dict(requestId='req',request=dict(url='https://example.org/abc',method='GET',headers={'Range':'bytes=0-5','Accept':'*/*'}))))
assert ws.sent['params']['headers']==[dict(name='Accept',value='*/*')]
w.process(dict(method='Runtime.executionContextCreated',sessionId='tab',params=dict(context=dict(id=12,origin='https://example.org',auxData=dict(isDefault=True,frameId='frame')))))
def rpc(method,sid,**kw):
 if method=='Page.getFrameTree':return dict(frameTree=dict(frame=dict(id='frame',url='https://example.org/')))
 if method=='Runtime.evaluate':return dict(result=dict(value=dict(data='YWJj',base64Encoded=True,eof=True)))
 raise RuntimeError()
w.rpc=rpc
def generated():
 w.process(dict(method='Runtime.bindingCalled',sessionId='tab',params=dict(name='__qwenGenerated',executionContextId=12,payload=json.dumps(dict(id=5,size=3,name='generated.txt')))))
generated()
assert (folder/'generated.txt').read_bytes()==b'abc',g.outcome(profile)
g.AUTO.unlink();n.FULL_FLAG.write_text('downloads')
consent=False
generated()
assert 'denied' in g.outcome(profile) and len(calls)==5
consent=True
g.choose=lambda name:folder/'approved.txt'
generated()
assert (folder/'approved.txt').read_bytes()==b'abc'
print('PASS range handling, failure status, generated files auto, deny and approve')
import shutil
shutil.rmtree(folder)
