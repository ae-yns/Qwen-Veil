@echo off
rem = r"""
"%USERPROFILE%\Qwen4-Local\venv\Scripts\python.exe" -x "%~f0" %*
if "%~1"=="" pause
exit /b %errorlevel%
"""
import sys,os,json,subprocess,shutil,time,tempfile
from pathlib import Path
home=Path(__file__).resolve().parents[1]
root=Path(__file__).resolve().parent if Path(__file__).name=='qwen-review-v4.py' else home/'.qwen'
python=home/'Qwen4-Local/venv/Scripts/python.exe'
mode=sys.argv[1] if len(sys.argv)>1 else 'probe'
def classify(event):
    if event.get('hook_event_name')=='Stop':
        return 'complete'
    kind=event.get('notification_type','')
    if kind in ('elicitation_dialog','question_prompt','idle_prompt'): return 'question'
    if kind=='permission_prompt':
        return 'question' if any(t in event.get('message','').lower().replace('_','') for t in ('askuserquestion','exitplanmode')) else 'approval'
def enabled():
    return mode=='selftest' or (folder/'Notifications.enabled').is_file()
def toggle():
    flag=folder/"Notifications.enabled"
    if enabled():flag.unlink()
    else:flag.touch()
    popup("on" if enabled() else "off")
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
def details(e):
    import re
    t=e.get('tool_name','')
    a=e.get('tool_input',{})
    if not isinstance(a,dict): return None
    if t in ('ask_user_question','AskUserQuestion','exit_plan_mode','ExitPlanMode'):return None
    verb={'skill':'Load a skill','run_shell_command':'Run a command','Bash':'Run a command','read_file':'Read a file','write_file':'Write a file','edit':'Edit a file','list_directory':'List a folder','glob':'Find files','grep_search':'Search file contents','web_fetch':'Fetch a web page'}
    reason=next((a[k].strip() for k in ('description','reason','justification','explanation') if isinstance(a.get(k),str) and a[k].strip()),'')
    clean=lambda x:' '.join(''.join(c if c.isprintable() else ' ' for c in x).split())
    why='Qwen says: '+clean(reason)[:280] if reason else verb.get(t,'Use '+clean(t))+'  -  no reason supplied'
    raw=json.dumps({'tool':t,'cwd':e.get('cwd'),'input':a},ensure_ascii=True,indent=2)
    private=re.search(r'(?i)(password|token|authorization|api[_-]?key|secret|bearer |private key|sk-[\w-]{12})',raw)
    known=t in verb or (t=='tool_call' and a.get('name') in verb and isinstance(a.get('arguments'),dict))
    ok=known and len(raw)<1400 and not private and not re.search(r'\\u(?:20[02]|feff)',raw)
    if private: return 'Sensitive request','Review the details in Qwen.',False
    if len(raw)>=1400:return why,'Full request exceeds the popup limit. Review in Qwen.',False
    if not known:return why,'This tool needs review in Qwen.\n'+raw,False
    if not ok:return why,'Hidden characters detected. Review in Qwen.\n'+raw,False
    return why,raw,True
def decision(action):
    return {'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':{'behavior':action}}}
def ask(e,demo=False):
    import tkinter as tk, ctypes.wintypes
    d=details(e)
    if not d:
        spawn('question',e)
        return
    why,raw,ok=d
    r=gui()
    r.withdraw()
    r.overrideredirect(True)
    r.attributes('-topmost',True)
    bg='#1b1c26'
    r.configure(bg=bg)
    def line(text,color,size,bold=False):
        tk.Label(r,text=text,fg=color,bg=bg,font=('Segoe UI',size,'bold' if bold else 'normal'),wraplength=r.winfo_fpixels('4.4i'),justify='left').pack(anchor='w',padx=18,pady=4)
    line('Qwen Veil   /   '+('Preview only' if demo else 'Permission requested'),'#b4aaff',10,True)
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
        if value: result.append(value)
        r.destroy()
    def btn(label,value,color):
        b=tk.Button(bar,text=label,command=lambda:finish(value),font=('Segoe UI',10,'bold'),bg=color,fg='#ffffff',relief='flat',padx=10,pady=5,takefocus=False)
        b.pack(side='right',padx=4)
        return b
    allow=btn('Approve once','allow','#6353bd')
    allow.configure(state='disabled')
    deny=btn('Reject','deny','#813948')
    deny.configure(state='disabled')
    btn('Use chat' if mode=='desktop-review' else 'Defer to Qwen',None,'#393a49')
    armed=False
    def refresh(first,last):
        scroll.set(first,last)
        ready=ok and armed and float(last)>=0.999
        allow.configure(state='normal' if ready else 'disabled')
        if not ok:msg='Use Qwen to review and approve this request.'
        elif float(last)<0.999:msg='Scroll to the end of the request to enable approval.'
        elif not armed:msg='Review the request before choosing.'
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
        if not enabled():finish(None)
        else:r.after(150,monitor)
    if not enabled():r.destroy();return
    r.after(150,monitor)
    r.deiconify()
    sound()
    r.mainloop()
    if result and not demo and enabled():print(json.dumps(decision(result[0])),flush=True)
def popup(kind):
    import ctypes.wintypes,winsound,ctypes
    # Desktop and the hook can announce the same event concurrently.
    if kind in ('question','complete','approval') and len(sys.argv)>3:
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.restype=ctypes.c_void_p
        handle=kernel.CreateMutexW(None,False,'Local\\QwenVeil-'+kind+'-'+sys.argv[3])
        if handle and ctypes.get_last_error()==183:return
    indicator=kind in ('on','off')
    if not indicator and not enabled():return
    title={'on':'Notifications [ON]','off':'Notifications [OFF]','complete':'Turn finished','question':'Waiting for your answer','approval':'Approve or reject in Qwen','test':'Alerts are ready'}[kind]
    import tkinter as tk
    lib=Path(sys.base_prefix)/'tcl'
    os.environ.update(TCL_LIBRARY=str(lib/'tcl8.6'),TK_LIBRARY=str(lib/'tk8.6'))
    u=ctypes.windll.user32
    u.SetProcessDPIAware()
    r=tk.Tk()
    r.withdraw()
    r.overrideredirect(True)
    r.attributes('-topmost',True)
    rect=ctypes.wintypes.RECT()
    u.SystemParametersInfoW(48,0,ctypes.byref(rect),0)
    scale=r.winfo_fpixels('1i')/96
    px=lambda v:round(v*scale)
    w,h=px(354),px(96)
    r.geometry(f'{w}x{h}+{rect.right-w-px(18)}+{rect.bottom-h-px(18)}')
    c=tk.Canvas(r,width=w,height=h,bg='#1c1d26',highlightthickness=0,cursor='hand2')
    c.pack()
    color='#78dfb1' if kind in ('complete','on') else '#f8ad82' if kind=='off' else '#b3a4ff'
    def label(x,y,t,size,col,bold=False):
        c.create_text(px(x),px(y),anchor='w',text=t,font=('Segoe UI',-px(size),'bold' if bold else 'normal'),fill=col)
    c.create_oval(px(19),px(17),px(29),px(27),fill=color,outline='')
    label(38,22,'Qwen Veil',13,color,True)
    label(18,54,title,18,'#f6f6fc',True)
    label(19,77,'Qwen is waiting for your decision' if kind=='approval' else 'Click to dismiss',12,'#aaaebe')
    label(321,21,'\u00d7',20,'#babcc9')
    r.update_idletasks()
    hwnd=ctypes.c_void_p(u.GetParent(r.winfo_id()))
    u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|0x08000000)
    corner=ctypes.c_int(2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,33,ctypes.byref(corner),4)
    c.bind('<Button-1>',lambda e:r.destroy())
    r.deiconify()
    r.update()
    if mode=='popup' or kind=='on': sound()
    duration=1800 if indicator else 7000 if kind in ('test','complete') else 30000
    bar=c.create_rectangle(0,h-px(2),w,h,fill=color,outline='')
    start=time.monotonic()
    def tick():
        left=1-(time.monotonic()-start)*1000/duration
        if left<=0 or enabled()!=(kind!='off'): r.destroy()
        else:
            c.coords(bar,0,h-px(2),w*left,h)
            r.after(50,tick)
    tick()
    r.mainloop()
def spawn(kind,e):
    session=hashlib.sha256(str(e.get('session_id','')).encode()).hexdigest()[:24]
    subprocess.Popen([str(python),'-x',str(target),'popup',kind,session],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
import datetime,zipfile,hashlib
folder=home/'Desktop/qwen/Management'
target=root/'qwen-review-v4.py'
cfg=root/'settings.json'
def direct():
    return {'type':'command','command':str(python),'args':['-x',str(target),'hook'],'timeout':35}
def installed(name):
    return [h for g in json.loads(cfg.read_text(encoding='utf-8-sig')).get('hooks',{}).get(name,[]) for h in g.get('hooks',[]) if h==direct()]
def test():
    if not enabled():
        print('Notifications OFF. Preview skipped. Qwen handles permissions.')
        return
    h=installed('PermissionRequest')
    if len(h)!=1:raise RuntimeError('Run Repair Notifications first.')
    cmd=h[0]
    demo={'hook_event_name':'PermissionRequest','review_preview':True,'tool_name':'read_file','cwd':'Example','tool_input':{'file_path':'README.md','description':'Check the setup instructions before making changes.'}}
    out=subprocess.run([cmd['command'],*cmd['args']],input=json.dumps(demo),text=True,capture_output=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    if out.returncode or out.stdout.strip():raise RuntimeError(out.stderr or 'Unexpected preview output')
    print('Preview finished. No file was read or approved.')
if mode=='toggle':
    try:toggle()
    except Exception as error:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(error),'Qwen notification toggle',16)
elif mode in ('hook','desktop-review'):
    try:
        e=json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
        n=e.get('hook_event_name')
        if not enabled():sys.exit(0)
        dual=mode=='hook' and os.environ.get('BASALT_DESKTOP_DUAL_REVIEW')=='1' and os.environ.get('QWEN_PROJECT_DIR')
        if dual and (n=='PermissionRequest' or (n=='Notification' and classify(e)=='approval')):sys.exit(0)
        if n=='PermissionRequest':ask(e,bool(e.get('review_preview')))
        elif classify(e):spawn(classify(e),e)
    except Exception:raise
elif mode=='popup':popup(sys.argv[2])
elif mode=='test':test()
elif mode=='probe':
    assert all(len(installed(n))==1 for n in ('Notification','PermissionRequest','Stop'))
    assert (root/'qwen-alert-chime.wav').is_file()
    assert classify({'hook_event_name':'Stop'})=='complete'
    assert classify({'notification_type':'question_prompt'})=='question'
    assert details({'tool_name':'read_file','tool_input':{'file_path':'demo.txt'}})
    print('Veil alert wiring verified. Alerts', 'ON' if enabled() else 'OFF')
