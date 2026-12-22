"""Anonymous session-scoped Windows shared memory. No backing activity file."""
import mmap,hashlib
SIZE=32768*32
def _region(key,kind,read=False):
 name='Local\\QwenBrave-'+hashlib.sha256((kind+key).encode()).hexdigest()
 return mmap.mmap(-1,SIZE,tagname=name,access=mmap.ACCESS_READ if read else mmap.ACCESS_WRITE)
def _digest(key,value):
 return hashlib.sha256((key+'\0'+value).encode()).digest()
def _has(buf,h):
 i=buf.find(h,32)
 while i>=0:
  if i%32==0:return True
  i=buf.find(h,i+1)
 return False
def _remember(buf,h):
 start=32*(1+int.from_bytes(h[:2],'big')%(SIZE//32-1))
 for j in range(SIZE//32-1):
  i=32+(start-32+j*32)%(SIZE-32)
  if buf[i:i+32] in (bytes(32),h):
   buf[i:i+32]=h
   return
 raise RuntimeError('Session capacity reached. Restart Qwen Brave.')
def serve(policy):
 policy._memory={k:_region(policy.key,k) for k in ('approved','denied')}
 for k,buf in policy._memory.items():
  buf[:]=bytes(SIZE)
  buf[:32]=_digest(policy.key,k)
def grant(policy,site):
 _remember(policy._memory['approved'],_digest(policy.key,site))
def query(profile,op,value):
 key=(profile/'DevToolsActivePort').read_text()
 kind={'approved':'approved','denied':'denied','deny':'denied'}[op]
 with _region(key,kind,op!='deny') as buf:
  if buf[:32]!=_digest(key,kind):raise RuntimeError('Restart Qwen Brave to initialize session memory.')
  digest=_digest(key,value)
  if op=='deny':_remember(buf,digest)
  return _has(buf,digest) and (profile/'DevToolsActivePort').read_text()==key
