"""Set only this disposable profile's search engines using Brave Settings."""
import json,time
from navigation import websocket
from urllib.request import ProxyHandler,Request,build_opener
_local_open=build_opener(ProxyHandler({})).open
def configure(port):
    base='http://127.0.0.1:'+str(int(port))
    tab=json.load(_local_open(Request(base+'/json/new?brave://settings/search',method='PUT'),timeout=4))
    if not tab['url'].startswith('chrome://settings/search'):raise RuntimeError('Unexpected settings page')
    ws=websocket.create_connection(tab['webSocketDebuggerUrl'],suppress_origin=True,timeout=16,http_no_proxy=['127.0.0.1'])
    try:
        script="""(async()=>{
        const deep=(s,r=document)=>[...r.querySelectorAll(s),...[...r.querySelectorAll('*')].filter(x=>x.shadowRoot).flatMap(x=>deep(s,x.shadowRoot))];
        const wait=async fn=>{for(let i=0;i<55;i++){let v=fn();if(v)return v;await new Promise(r=>setTimeout(r,85))}throw Error("Search settings unavailable")};
        const visible=x=>x.getBoundingClientRect().width>0;
        for(const id of ['#openDialogButton','#openPrivateDialogButton']){
            const get=()=>deep(id).find(visible);
            const button=await wait(get);
            if(button.parentElement.innerText.includes('DuckDuckGo'))continue;
            button.click();
            const radio=await wait(()=>deep('cr-radio-button').find(x=>visible(x)&&x.innerText.trim()==='DuckDuckGo'));
            radio.click();
            await wait(()=>radio.checked);
            (await wait(()=>deep('#setAsDefaultButton').find(x=>visible(x)&&!x.disabled))).click();
            await wait(()=>get()?.parentElement.innerText.includes('DuckDuckGo')&&!deep('#setAsDefaultButton').some(visible));
        }
        return true})()"""
        ws.send(json.dumps(dict(id=1,method='Runtime.evaluate',params=dict(expression=script,awaitPromise=True,returnByValue=True))))
        while True:
            msg=json.loads(ws.recv())
            if msg.get('id')==1:
                if msg.get('result',{}).get('result',{}).get('value') is not True:raise RuntimeError('Brave could not confirm DuckDuckGo')
                return
    finally:
        ws.close()
        _local_open(base+'/json/close/'+tab['id'],timeout=3).close()

