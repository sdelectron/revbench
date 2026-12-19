"""Local-only inference broker. A new directory and live stop proof per launch."""
import http.client,json,os,sys,time,threading,socket,uuid,hashlib
from pathlib import Path
from datetime import datetime,timezone

def now():return datetime.now(timezone.utc).isoformat()
def digest(data):return hashlib.sha256(data).hexdigest()
def put(p,obj):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=True),encoding='utf8')
    tmp.replace(p)
def log(p,kind,**fields):
    with p.open('a',encoding='utf8') as stream:
        stream.write(json.dumps(dict(time=now(),event=kind,**fields))+'\n')
        stream.flush();os.fsync(stream.fileno())
def records(p):
    return [json.loads(s) for s in p.read_text(encoding='utf8').splitlines()] if p.exists() else []
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def gate(proof,nonce,model,age=300):
    elapsed=time.time()-proof['epoch']
    require(0<=elapsed<=age and proof['nonce']==nonce and proof['model']==model
            and all(proof.get(k) is True for k in ('live','cancelled','idle'))
            and proof['code']==digest(Path(__file__).read_bytes()),'invalid or stale stop test')

class Budget:
    def __init__(self,tokens,calls,seconds):
        self.tokens=tokens;self.calls=calls;self.end=time.monotonic()+seconds
    def reserve(self,n):
        require(0<n<=self.tokens and self.calls>0 and time.monotonic()<self.end,'budget')
        self.tokens-=n;self.calls-=1

class Server:
    def __init__(self,root,tokens,calls,seconds,port):
        self.root=root;self.audit=root/'cost.jsonl';self.port=port
        self.b=Budget(tokens,calls,seconds)
        self.nonce=uuid.uuid4().hex
        self.test_stop=root/'STOP'
    def stopped(self):
        return Path('STOP').exists() or self.test_stop.exists() or time.monotonic()>=self.b.end
    def api(self,path,data=None):
        require(not self.stopped(),'stopped')
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=4)
        end=min(self.b.end,time.monotonic()+220)
        done=threading.Event()
        def monitor():
            while not done.wait(.04):
                if self.stopped() or time.monotonic()>=end:
                    if c.sock:
                        try:c.sock.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
                    return
        try:
            c.connect();c.sock.settimeout(max(.05,end-time.monotonic()))
            threading.Thread(target=monitor,daemon=True).start()
            c.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),{'Content-Type':'application/json'})
            r=c.getresponse()
            require(r.status==200,'local HTTP '+str(r.status))
            return json.loads(r.read(2000000))
        finally:done.set();c.close()
    def busy(self):return any(s['is_processing'] for s in self.api('/slots'))
    def infer(self,messages,job,limit,mode=None):
        require(0<limit<=256 and len(json.dumps(messages))<16000,'request exceeds cap')
        prompt=('\n'.join(m['content'] for m in messages)+'\nAnswer: ' if self.model=='specialist' else self.api('/apply-template',dict(messages=messages,chat_template_kwargs={'enable_thinking':False}))['prompt'])
        ids=self.api('/tokenize',dict(content=prompt,add_special=True,parse_special=True))['tokens']
        require(0<len(ids)<=3200 and len(ids)+limit<=self.ctx,'context')
        while self.busy():
            require(not self.stopped(),'busy deadline');time.sleep(.4)
        # Reserve actual prompt IDs plus the entire generation allowance before dispatch.
        reserve=len(ids)+limit
        self.b.reserve(reserve)
        log(self.audit,'reserve',job=job,tokens=reserve,prompt=len(ids),maximum=limit)
        t=time.monotonic()
        from formats import grammar
        opts={'grammar':grammar(mode)} if mode else {}
        if job=='stop-test':self.started.set()
        r=self.api('/completion',dict(prompt=ids,n_predict=limit,temperature=float(os.environ.get('REV_TEMP','0')),seed=int(os.environ.get('REV_SEED','41')),cache_prompt=False,**opts))
        used=r['tokens_evaluated']+r['tokens_predicted']
        require(0<used<=reserve and not r.get('truncated'),'accounting mismatch')
        self.b.tokens+=reserve-used
        cost=dict(tokens=used,seconds=round(time.monotonic()-t,3),generated=r['tokens_predicted'])
        log(self.audit,'settle',job=job,**cost)
        return dict(text=r['content'],**cost)
    def test(self):
        live=[];self.started=threading.Event()
        def cancel():
            if not self.started.wait(60):return
            time.sleep(.25)
            if self.busy():
                live.append(True)
                log(self.audit,'stop-signal',nonce=self.nonce)
                self.test_stop.touch(exist_ok=False)
        t=threading.Thread(target=cancel,daemon=True);t.start()
        try:self.infer([dict(role='user',content='List integers from 1 to 500 one per line.')],'stop-test',192)
        except (OSError,http.client.HTTPException):
            require(live and self.test_stop.exists(),'unrelated disconnect')
        else:raise RuntimeError('stop did not interrupt inference')
        t.join();self.test_stop.unlink()
        for _ in range(60):
            if not self.busy():break
            time.sleep(.5)
        proof=dict(live=True,cancelled=True,idle=not self.busy(),nonce=self.nonce,model=self.model,
                   code=digest(Path(__file__).read_bytes()),epoch=time.time(),utc=now())
        gate(proof,self.nonce,self.model)
        log(self.audit,'stop-proof',**proof)
        put(self.root/'proof.json',proof)
