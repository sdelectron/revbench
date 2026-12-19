"""Graceful exchange on loopback only. No forced process termination."""
import ctypes as c,os,sys,subprocess as sp,time,json,http.client
from pathlib import Path
from broker import require,log
port=8099
baseline='qwen3.8-27b-local'
aliases=['qwen4a3b','gemma4','gptoss20b']
live=Path('live')
def read(path):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
    try:
        conn.request('GET',path);r=conn.getresponse()
        require(r.status==200,'not ready')
        return json.loads(r.read())
    finally:conn.close()
def current():return read('/v1/models')['data'][0]['id']
def idle():
    s=read('/slots')
    return len(s)==1 and not s[0]['is_processing']
def profile(name):
    cfg=json.loads((live/'machine.json').read_text())
    if name==baseline:return cfg['original']
    require(name in aliases,'bad alias')
    args=json.loads((Path(cfg['home'])/(name+'-cmd.json')).read_text())
    require(args[0]==cfg['original'][0] and args[args.index('--alias')+1]==name and args[args.index('--host')+1]=='127.0.0.1','profile')
    if name=='gptoss20b':
        args[args.index('--reasoning-budget')+1]='768'
        args+=['--reasoning','on','--reasoning-effort','low']
    return args
def interrupt(pid):
    k=c.windll.kernel32
    k.FreeConsole()
    require(k.AttachConsole(pid),'no dedicated console')
    try:
        a=(c.c_uint*4)()
        require(k.GetConsoleProcessList(a,4)==2 and set(a[:2])=={pid,os.getpid()},'shared console')
        require(k.SetConsoleCtrlHandler(None,True),'handler')
        require(k.GenerateConsoleCtrlEvent(0,0),'ctrl-c')
        time.sleep(.4)
    finally:k.FreeConsole()
def pidcheck(name):
    cmd="""$p=Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 -LocalPort 8099 -ErrorAction Stop
    Get-CimInstance Win32_Process -Filter ("ProcessId="+$p.OwningProcess) | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"""
    d=json.loads(sp.check_output(['powershell.exe','-NoProfile','-Command',cmd],creationflags=sp.CREATE_NO_WINDOW))
    args=profile(name)
    require(all(x.lower() in d['CommandLine'].lower() for x in (args[0],args[2],name)),'identity')
    return d['ProcessId']
def start(name):
    with (live/(name+'.log')).open('ab') as logstream:
        p=sp.Popen(profile(name),stdin=sp.DEVNULL,stdout=logstream,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
    log(live/'servers.jsonl','launch',alias=name,pid=p.pid)
    for _ in range(300):
        require(p.poll() is None,'server exited')
        try:
            if current()==name and idle():
                log(live/'servers.jsonl','ready',alias=name,pid=p.pid);return
        except Exception:pass
        time.sleep(1)
    raise RuntimeError('startup timeout')
def swap(name):
    old=current()
    require(old in aliases+[baseline] and idle(),'slot unavailable')
    if old==name:return
    pid=pidcheck(old)
    require(current()==old and idle(),'race')
    log(live/'servers.jsonl','interrupt',alias=old,pid=pid)
    sp.run([sys.executable,'-B','exchange.py','ctrl',str(pid)],check=True)
    for _ in range(90):
        h=c.windll.kernel32.OpenProcess(0x100000,False,pid)
        if not h:break
        rc=c.windll.kernel32.WaitForSingleObject(h,1000);c.windll.kernel32.CloseHandle(h)
        if rc==0:break
    else:raise RuntimeError('interrupt timed out')
    try:start(name)
    except Exception:
        if name!=baseline:
            import socket
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1',port))!=0:start(baseline)
        raise
if __name__=='__main__':interrupt(int(sys.argv[2]))
