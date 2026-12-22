# Browser-only adaptation of the installed Qwen v4 permission panel.
import os,sys
from pathlib import Path
_real_home=Path(os.environ.get('QWEN_REAL_USERPROFILE') or Path(__file__).resolve().parents[2])
root=_real_home/'.qwen'
folder=_real_home/'OneDrive/Desktop/qwen/Management'
if not folder.exists():folder=_real_home/'Desktop/qwen/Management'
def enabled():
    return (folder/'Notifications.enabled').is_file()

def sound():
    if not enabled():return
    import winsound
    path=root/'qwen-alert-chime.wav'
    try:
        if path.exists():
            winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
            return
    except RuntimeError: pass
    winsound.MessageBeep()
def gui():
    import tkinter as tk,ctypes.wintypes
    os.environ.update(TCL_LIBRARY=str(Path(sys.base_prefix)/'tcl/tcl8.6'),TK_LIBRARY=str(Path(sys.base_prefix)/'tcl/tk8.6'))
    ctypes.windll.user32.SetProcessDPIAware()
    return tk.Tk()

def popup(why,raw,session,demo,review):
    import tkinter as tk, ctypes.wintypes
    if not enabled():return False
    raw=''.join(c if c.isprintable() or c=='\n' else ascii(c)[1:-1] for c in raw)
    ok=not demo
    r=gui()
    r.withdraw()
    r.overrideredirect(True)
    r.attributes('-topmost',True)
    bg='#1b1c26'
    r.configure(bg=bg)
    def line(text,color,size,bold=False):
        tk.Label(r,text=text,fg=color,bg=bg,font=('Segoe UI',size,'bold' if bold else 'normal'),wraplength=r.winfo_fpixels('4.4i'),justify='left').pack(anchor='w',padx=18,pady=4)
    line('Qwen Veil   /   Brave   /   '+('Preview only' if demo else 'Permission requested'),'#b4aaff',10,True)
    line(why,'#f4f3ff',12,True)
    line('Request details   /   Check before approving','#b5b8cc',9)
    panel=tk.Frame(r,bg=bg)
    panel.pack(padx=16,fill='x')
    scroll=tk.Scrollbar(panel,orient='vertical')
    scroll.pack(side='right',fill='y')
    box=tk.Text(panel,width=66,height=13,font=('Consolas',10),bg='#11121a',fg='#ececf4',bd=0,wrap='char',padx=9,pady=7)
    box.insert('1.0',raw)
    box.configure(state='disabled')
    box.pack(side='left',fill='both',expand=True)
    scroll.configure(command=box.yview)
    hint=tk.Label(r,bg=bg,fg='#b4aaff',font=('Segoe UI',10),anchor='w')
    hint.pack(fill='x',padx=16,pady=(6,0))
    bar=tk.Frame(r,bg=bg)
    bar.pack(fill='x',padx=16,pady=15)
    result=[]
    def finish(value):
        if value and enabled(): result.append(value)
        r.destroy()
    def btn(label,value,color):
        b=tk.Button(bar,text=label,command=lambda:finish(value),font=('Segoe UI',10,'bold'),bg=color,fg='#ffffff',relief='flat',padx=10,pady=5,takefocus=False)
        b.pack(side='right',padx=4)
        return b
    allow=btn('Approve for session' if session else 'Approve once','allow','#6353bd')
    allow.configure(state='disabled')
    deny=btn('Reject','deny','#813948')
    deny.configure(state='disabled')
    btn('Defer',None,'#393a49')
    armed=False
    def refresh(first,last):
        scroll.set(first,last)
        ready=ok and armed and float(last)>=0.999
        allow.configure(state='normal' if ready else 'disabled')
        if not ok:msg='Preview only. No action will be taken.'
        elif float(last)<0.999:msg='Scroll to the end of the request to enable approval.'
        elif not armed:msg='Review the request before choosing.'
        elif session:msg='Only this site, until Brave closes. Downloads still require approval.'
        else:msg='Approve once applies only to this request.'
        hint.configure(text=msg)
    box.configure(yscrollcommand=refresh)
    def arm():
        nonlocal armed
        armed=True
        deny.configure(state='normal')
        refresh(*box.yview())
    r.after_idle(arm)
    r.update_idletasks()
    rect=ctypes.wintypes.RECT()
    u=ctypes.windll.user32
    u.SystemParametersInfoW(48,0,ctypes.byref(rect),0)
    r.geometry('+%d+%d'%(max(0,rect.right-r.winfo_reqwidth()-18),max(0,rect.bottom-r.winfo_reqheight()-18)))
    hwnd=ctypes.c_void_p(u.GetParent(r.winfo_id()))
    u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000000)
    r.bind('<Escape>',lambda e:finish(None))
    r.after(28000 if not demo else 6500,lambda:finish(None))
    def monitor():
        if not enabled() or (review and review.poll()):finish(None)
        else:r.after(150,monitor)
    if not enabled():r.destroy();return
    r.after(150,monitor)
    r.deiconify()
    sound()
    r.mainloop()
    return result[0] if result and not demo and enabled() else None


import ctypes,json,time,msvcrt
from ctypes import wintypes as wt
_pipe=r'\\.\pipe\qwen-veil-brave-v1-local'
_k=ctypes.WinDLL('kernel32',use_last_error=True)
_k.CreateFileW.restype=wt.HANDLE
_k.OpenProcess.restype=wt.HANDLE
class Review:
    def __init__(self,title,details,session):
        self.answer=None
        self.data=b''
        self.sent=False
        h=_k.CreateFileW(_pipe,0xc0000000,0,None,3,0x100000,None)
        if h in (None,ctypes.c_void_p(-1).value):raise OSError('No chat')
        h=wt.HANDLE(h)
        try:
            pid=wt.DWORD()
            if not _k.GetNamedPipeServerProcessId(h,ctypes.byref(pid)):raise OSError()
            proc=wt.HANDLE(_k.OpenProcess(0x1000,False,pid))
            if not proc.value:raise OSError()
            try:
                buf=ctypes.create_unicode_buffer(32768)
                length=wt.DWORD(len(buf))
                if not _k.QueryFullProcessImageNameW(proc,0,buf,ctypes.byref(length)):raise OSError()
                runtime=Path(__file__).resolve().parents[3]/'App/qwen-code/node/node.exe'
                if Path(buf.value).resolve()!=runtime.resolve():raise OSError('Unexpected server')
            finally:_k.CloseHandle(proc)
            fd=msvcrt.open_osfhandle(h.value,os.O_BINARY|os.O_RDWR)
        except Exception:
            _k.CloseHandle(h)
            raise
        self.f=os.fdopen(fd,'r+b',buffering=0)
        self.handle=h
        try:self.f.write((json.dumps(dict(title=title,details=details,session=session),ensure_ascii=False)+'\n').encode())
        except Exception:
            self.f.close()
            raise
    def poll(self):
        if self.answer is not None:return self.answer
        n=wt.DWORD()
        if not _k.PeekNamedPipe(self.handle,None,0,None,ctypes.byref(n),None):return 'expired'
        if n.value:
            self.data+=self.f.read(min(32,n.value))
            if b'\n' in self.data or len(self.data)>20:
                self.answer={b'allow\n':'allow',b'deny\n':'deny'}.get(self.data,'expired')
        return self.answer
    def wait(self,seconds):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if self.poll():return self.answer=='allow'
            time.sleep(.05)
        return False

def request(why,raw,session=False,demo=False):
    raw=''.join(c if c.isprintable() or c=='\n' else ascii(c)[1:-1] for c in raw)
    if demo:return popup(why,raw,session,True,None)
    try:review=Review(why,raw,session)
    except OSError:
        if not enabled():raise PermissionError('No desktop chat available. Open Qwen Veil or enable notifications.')
        return popup(why,raw,session,False,None)=='allow'
    try:
        start=time.monotonic()
        choice=None
        if enabled():
            try:choice=popup(why,raw,session,False,review)
            except Exception:pass
        if choice in ('allow','deny') and enabled() and not review.poll():
            review.f.write((choice+'\n').encode())
        return review.wait(max(0,47-(time.monotonic()-start)))
    finally:review.f.close()
