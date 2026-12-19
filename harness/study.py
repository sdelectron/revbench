from exchange import *
from probes import *
from prompt import SYS
from formats import grammar
from bytecode3 import emit
import re
Q,G,O=aliases
temps=[0,.4,.85,.7,.25,.95,.55,.8]
deadline=datetime.fromisoformat('2026-12-19T21:30:00-05:00').timestamp()
clock=time.monotonic
class Client(Server):
    def stopped(self):return super().stopped() or time.time()>=deadline or clock()>=self.limit
    def ask(self,j,n,repair=None):
        uid=uuid.uuid4().hex
        start=clock();self.limit=start+60
        require(not self.busy() and current()==self.model,'wrong slot')
        msg=[dict(role='system',content=SYS),dict(role='user',content=(D/(j+'.txt')).read_text())]
        if repair:
            msg.extend([dict(role='assistant',content=json.dumps(dict(confidence=repair['confidence'],body=repair['body']))),dict(role='user',content='Fix general behavior. Each shows inputs, expected and actual [a,b]. Return confidence and body. '+json.dumps(repair['witness']))])
        seed=10171+int(j[1:])*13+n
        params=dict(temperature=temps[n],seed=seed)
        think=self.model==O
        template=dict(messages=msg,chat_template_kwargs=({'enable_thinking':True,'reasoning_effort':'low'} if think else {'enable_thinking':False}))
        prompt=self.api('/apply-template',template)['prompt']
        ids=self.api('/tokenize',dict(content=prompt,add_special=True,parse_special=True))['tokens']
        require(0<len(ids)<2300,'input ceiling')
        maximum=min(1024,2400-len(ids)-(64 if think else 0))
        amount=2400 if think else maximum+len(ids)
        self.b.reserve(amount)
        log(self.audit,'reserve',job=uid,target=j,index=n,repair=bool(repair),tokens=amount,maximum=maximum,thinking=think,**params)
        reason=0
        if think:
            schema=dict(type='object',properties=dict(confidence=dict(type='number'),body=dict(type='string')),required=['confidence','body'],additionalProperties=False)
            req=dict(model=self.model,messages=msg,reasoning_effort='low',max_tokens=maximum,response_format=dict(type='json_schema',json_schema=dict(name='translation',strict=True,schema=schema)),**params)
            ans=self.api('/v1/chat/completions',req)
            m=ans['choices'][0]['message'];reason=len(m.get('reasoning_content') or '')
            raw=m.get('content') or '';used=ans['usage']['total_tokens'];gen=ans['usage']['completion_tokens']
        else:
            ans=self.api('/completion',dict(prompt=ids,grammar=grammar('cell-first'),n_predict=maximum,cache_prompt=False,**params))
            raw=ans['content'];gen=ans['tokens_predicted'];used=ans['tokens_evaluated']+gen
        require(0<used<=amount and gen<=maximum,'charge')
        log(self.audit,'settle',job=uid,tokens=used,generated=gen,reason_chars=reason)
        self.b.tokens+=amount-used
        self.limit=self.b.end
        try:
            o=json.loads(raw);p=o['confidence'];b=o['body']
            if type(p) not in (float,int) or not 0<=p<=1 or not isinstance(b,str):raise ValueError()
            if re.search(r'\bh\b',b):raise ValueError()
            emit(b)
        except (ValueError,KeyError,TypeError):p=b=None
        log(self.ledger,'lock',id=uid,target=j,body=b,confidence=p,raw=raw,reason_chars=reason)
        bad=99999;w=[]
        if b:
            v=inputs(j,False);correct=truth(j,v);got=execute(b,v,self.root)
            diff=[dict(a=a,b=m,bytes=list(xs),expected=e,actual=x[:2]) for (a,m,xs),e,x in zip(v,correct,got,strict=True) if x[:2]!=e]
            bad=len(diff);w=diff[:3]
        r=dict(id=uid,target=j,n=n,repair=bool(repair),tokens=used,sec=clock()-start,body=b,confidence=p,bad=bad,witness=w)
        log(self.ledger,'sample',**r)
        return r
    def score(self,j,arm,rows):
        best=min(rows,key=lambda r:r['bad'])
        log(self.ledger,'select',target=j,arm=arm,chosen=best['id'],ids=[r['id'] for r in rows])
        t=clock();errors=None
        if best['bad']==0:
            h=inputs(j,True)
            errors=sum(x[:2]!=e for x,e in zip(execute(best['body'],h,self.root),truth(j,h),strict=True))
        log(self.ledger,'terminal',target=j,arm=arm,passed=errors==0,private_errors=errors,chosen=best['id'],tokens=sum(r['tokens'] for r in rows),seconds=sum(r['sec'] for r in rows)+clock()-t)
def restore():
    for _ in range(60):
        if idle():break
        time.sleep(1)
    if current()!=baseline:swap(baseline)
    require(current()==baseline and idle(),'not restored')
    log(live/'servers.jsonl','restored',alias=baseline)
def stage(folder,name,phase,count=36):
    root=folder/(phase+'-'+name)
    root.mkdir()
    cap={'rank':37,'sample':253 if name==G else 109,'repair':37,'dry':2}[phase]
    s=Client(root,cap*2400,cap,{'rank':2700,'sample':5400,'repair':2700,'dry':300}[phase],8099)
    s.limit=s.b.end;s.model=name;s.ctx=8192;s.ledger=root/'ledger.jsonl'
    log(s.audit,'caps',calls=cap,tokens=cap*2400)
    require(not s.stopped() and current()==name and idle(),'preflight')
    s.test()
    gate(json.loads((root/'proof.json').read_bytes()),s.nonce,name)
    if phase=='dry':
        r=s.ask('f00',0);s.score('f00','dry',[r])
        require(records(s.ledger)[-1]['passed'],'smoke failure')
        if name==O:require(records(s.ledger)[0]['reason_chars']>0,'no reasoning')
    else:
        saved=[]
        for key in ('rank','sample'):
            saved+=records(folder/(key+'-'+name)/'ledger.jsonl')
        for i in range(1,count+1):
            j=f'f{i:02}'
            require(not s.stopped(),'stop')
            put(folder/'progress.json',dict(utc=now(),target=j,phase=phase,model=name))
            rows=[e for e in saved if e['event']=='sample' and e['target']==j]
            if phase=='rank':
                s.score(j,'k1',[s.ask(j,0)])
            elif phase=='sample':
                for n in range(1,8 if name==G else 4):
                    if min(r['bad'] for r in rows)==0:break
                    rows.append(s.ask(j,n))
                for k in ([3,4,8] if name==G else [3,4]):s.score(j,'k'+str(k),rows[:k])
            else:
                rows=rows[:3];best=min(rows,key=lambda x:x['bad'])
                if 0<best['bad']<99999:rows.append(s.ask(j,3,best))
                s.score(j,'repair',rows)
    log(s.audit,'done',tokens=cap*2400-s.b.tokens,calls=cap-s.b.calls)
def main():
    folder=live/'study';folder.mkdir()
    require(current()==baseline and idle(),'expected idle baseline')
    try:
        for phase,order in [('rank',[Q,G,O]),('sample',[O,G,Q]),('repair',[Q,G,O])]:
            for name in order:
                require(time.time()<deadline-600 and not Path('STOP').exists(),'stop')
                print(now(),phase,name,flush=True)
                swap(name)
                if phase=='rank':stage(folder,name,'dry')
                stage(folder,name,phase)
    finally:restore()
if __name__=='__main__':main()


