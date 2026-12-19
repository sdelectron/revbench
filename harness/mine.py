"""Local failure mining only. Never score or train on the confirmation split."""
import study,probes,develop,queuesize,shutil,traceback
from study import *
from report import report

def fingerprint():
    return {str(p):digest(p.read_bytes()) for p in [*sorted(Path('.').glob('*.py')),Path('Recover.java'),Path('devbuild.ps1')]}
def count(path):
    used={}
    for r in records(path):
        if r['event']=='reserve':
            require(r['job'] not in used,'duplicate charge')
            used[r['job']]=r['tokens']
        if r['event']=='settle':
            require(0<r['tokens']<=used[r['job']],'charge')
            used[r['job']]=r['tokens']
    return sum(used.values()),len(used)
class Night:
    def __init__(self,dry):
        self.dry=dry
        self.folder=live/('trial' if dry else 'night')
        self.folder.mkdir()
        self.caps=(18000,8,900) if dry else (500000,800,14400)
        self.stop=min(deadline-1800,time.time()+self.caps[2])
        self.end=clock()+self.stop-time.time()
        self.tok=self.calls=self.pairs=self.jobs=0
        self.active=None;self.state='preflight';self.job=None;self.done=threading.Event()
        self.seen={solution(i) for i in range(37)}
        self.file=self.folder/'ledger.jsonl'
        self.manifest=fingerprint()
    def check(self,margin=0):
        require(not Path('STOP').exists() and time.time()+margin<self.stop and clock()+margin<self.end,'stop')
    def beat(self):
        a,b=count(self.active.audit) if self.active else (0,0)
        put(self.folder/'heartbeat.json',dict(utc=now(),state=self.state,model=Q,target=self.job,pid=os.getpid(),
            charged=self.tok+a,calls=self.calls+b,verified_pairs=self.pairs,completed=self.jobs,caps=self.caps,
            stop_utc=datetime.fromtimestamp(self.stop,timezone.utc).isoformat(),operator='STOP'))
    def pulse(self):
        while not self.done.wait(5):
            try:self.beat()
            except (OSError,ValueError):pass
    def prepare(self,start,n):
        self.state='compile'
        d=self.folder/str(start)
        develop.generate(d,start,n)
        with (d/'build.log').open('wb') as output:
            sp.run(['powershell.exe','-NoProfile','-NonInteractive','-File','devbuild.ps1',str(d),str(n)],stdout=output,stderr=sp.STDOUT,timeout=200,check=True,creationflags=sp.CREATE_NO_WINDOW)
        self.check(90)
        probes.D=study.D=d
        return d
    def collect(self,j,ref,s):
        # Check the source-derived positive first, then independently grade the model.
        require(probe(j,ref,s.root)['passed'],'oracle drift')
        first=s.ask(j,0)
        rows=[first]
        for n in (1,2):
            if rows[-1]['bad']==0 or s.b.tokens<2400 or not s.b.calls:break
            self.check(70)
            rows.append(s.ask(j,n))
        s.score(j,'mine',rows)
        self.jobs+=1
        if not 0<first['bad']<99999:return
        # Keep one reproduced behavioral failure per source. No syntax-only negatives.
        fail=probe(j,first['body'],s.root)
        require(fail['ve']==first['bad'] and fail['ve']>0,'negative replay')
        r=random.Random('validation/'+j)
        fresh=[(r.getrandbits(32),i%2,r.randbytes(r.randint(1,64))) for i in range(1024)]
        def matches(body):
            return all(x[:2]==e for x,e in zip(execute(body,fresh,s.root),truth(j,fresh),strict=True))
        require(matches(ref),'positive replay')
        chosen=min(rows,key=lambda x:x['bad'])
        good=chosen['bad']==0 and probe(j,chosen['body'],s.root)['passed'] and matches(chosen['body'])
        log(self.folder/'pairs.jsonl','verified',split='development-only',target=j,family=int(j[1:])%16,
            packet=(s.root/(j+'.txt')).read_text(),rejected=first['body'],witness=first['witness'][0],
            accepted=chosen['body'] if good else ref,label='blind-recovery' if good else 'verified-reference',
            source_sha=digest(ref.encode()),checked=2144,first_id=first['id'],positive_id=chosen['id'] if good else None)
        self.pairs+=1
    def batch(self,start,n,d):
        self.state='gate';self.job=None
        a=min(self.caps[0]-self.tok,900000);b=min(self.caps[1]-self.calls,n*3+2)
        seconds=min(7200,self.end-clock())
        require(current()==Q and idle() and seconds>80,'preflight')
        s=Client(d,a,b,seconds,8099);s.model=Q;s.ctx=8192;s.ledger=d/'ledger.jsonl'
        s.limit=s.b.end=min(s.b.end,self.end);self.active=s
        log(s.audit,'caps',tokens=a,calls=b,seconds=seconds)
        s.test()
        gate(json.loads((d/'proof.json').read_bytes()),s.nonce,Q)
        self.state='mine'
        for i in range(start,start+n):
            if s.b.tokens<2400 or not s.b.calls or clock()+210>s.b.end:break
            self.check()
            require(shutil.disk_usage(d).free>3*1024**3,'disk')
            self.job='f'+str(i)
            ref=develop.body(i)
            if ref in self.seen:continue
            self.seen.add(ref)
            self.collect(self.job,ref,s)
        t,c=count(s.audit)
        require(t==a-s.b.tokens and c==b-s.b.calls,'reconcile')
        self.active=None;self.tok+=t;self.calls+=c
        log(self.file,'batch',start=start,charged=t,calls=c,pairs=self.pairs,completed=self.jobs)
    def run(self):
        self.check(420)
        require(current()==baseline and idle(),'baseline')
        if not self.dry:
            proof=json.loads((live/'trial/ok.json').read_bytes())
            require(proof['files']==self.manifest and 0<=time.time()-proof['epoch']<3600,'stale trial')
        sizing_src=live/'night' if (live/'night').exists() and self.folder!=live/'night' else live/'trial'
        sizing=queuesize.estimate(sizing_src,self.caps)
        print(queuesize.format_summary(sizing),flush=True)
        log(self.file,'begin',caps=self.caps,cutoff=self.stop,files=self.manifest,sizing=sizing)
        self.beat();pulse=threading.Thread(target=self.pulse,daemon=True);pulse.start()
        status='halted'
        try:
            for start in ([60000] if self.dry else range(1000,41000,128)):
                if min(self.stop-time.time(),self.end-clock())<420 or self.caps[0]-self.tok<5200 or self.caps[1]-self.calls<3:break
                self.check()
                n=2 if self.dry else 128
                d=self.prepare(start,n)
                if self.jobs==0:self.state='loading';swap(Q)
                self.batch(start,n,d)
                require(self.jobs,'empty batch')
            status='complete'
        except Exception as ex:
            log(self.file,'halt',error=type(ex).__name__,message=str(ex)[:125])
            if str(ex)=='stop':status='stopped'
            else:raise
        finally:
            self.state='restoring'
            try:
                restore()
                self.state=status
            except Exception:
                self.state='restore-error';raise
            finally:
                self.done.set();pulse.join(2);self.beat()
                log(self.file,'end',**json.loads((self.folder/'heartbeat.json').read_bytes()))
        if self.dry:
            require(status=='complete' and self.jobs==2 and self.calls>=3 and fingerprint()==self.manifest,'trial')
            put(self.folder/'ok.json',dict(files=self.manifest,epoch=time.time()))
if __name__=='__main__':
    cfg=json.loads((live/'machine.json').read_bytes())
    os.environ['GHIDRA_HOME']=cfg['ghidra']
    with (live/'mining.log').open('a',buffering=1) as f:
        sys.stdout=sys.stderr=f
        try:
            require(sys.argv[1] in ['trial','night'],'mode')
            Night(sys.argv[1]=='trial').run()
        except BaseException:traceback.print_exc();raise
