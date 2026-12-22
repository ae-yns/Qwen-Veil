const ws=new WebSocket(process.argv[2])
ws.onopen=()=>ws.send(JSON.stringify({id:1,method:'Browser.close'}))
ws.onclose=()=>process.exit(0)
setTimeout(()=>process.exit(1),6000)
