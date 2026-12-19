from mine import *
import tempfile
def deny(f):
    try:f()
    except RuntimeError:return
    raise AssertionError('fail open')
for t,c,w in [(0,1,1),(1,0,1),(1,1,-1)]:
    deny(lambda:Budget(t,c,w).reserve(1))
x=Budget(3,2,30)
x.reserve(2);deny(lambda:x.reserve(2));x.reserve(1);deny(lambda:x.reserve(1))
with tempfile.TemporaryDirectory() as temp:
    p=Path(temp);s=Client(p,2400,1,10,8099);s.limit=clock()+10
    s.test_stop.touch();assert s.stopped()
    proof=dict(epoch=time.time()-310,nonce='a',model=Q,live=True,cancelled=True,idle=True,code=digest(Path('broker.py').read_bytes()))
    deny(lambda:gate(proof,'a',Q))
    proof['epoch']=time.time();gate(proof,'a',Q);deny(lambda:gate(proof,'b',Q))
    log(s.audit,'reserve',job='once',tokens=2400)
    assert count(s.audit)==(2400,1)
    log(s.audit,'settle',job='once',tokens=500)
    assert count(s.audit)==(500,1)
    s.ledger=p/'test.jsonl'
    # visible zero locks before private, second perfect body must not replace a tied first
    rows=[dict(id=str(i),bad=0,sec=1,tokens=5,body=b) for i,b in enumerate(['a=a+x;if(n>13){a=0;}','a=a+x;'])]
    s.score('f00','test',rows)
    assert records(s.ledger)[-1]['chosen']=='0' and not records(s.ledger)[-1]['passed']
    for i in range(37):
        j=f'f{i:02}'
        assert not set(inputs(j,True))&set(inputs(j,False))
        assert probe(j,solution(i),p)['passed'] and not probe(j,solution(i)+'b=b^1;',p)['passed']
print('budgets, stop, stale gate, private trap and 37 calibration pairs passed')
