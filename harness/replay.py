"""Verify every protocol-valid answer against rebuilt C and independent edge probes."""
from probes import *
from report import report
import tempfile,sys
def edges(j):
    r=random.Random('after-lock/'+j)
    out=[(a,b,bytes([x,x^255,0,x])) for a in (0,1,7,255,2**31,2**32-1) for b in (0,1) for x in range(256)]
    return out+[(r.getrandbits(32),i%2,r.randbytes(70)) for i in range(1024)]
def verify(root,d,model):
    scores=report(root)
    require(model in scores,'no scores')
    checks={};surprises=[];invalid=0
    for phase in ('rank','sample','repair'):
        path=root/(phase+'-'+model)
        bills=records(path/'cost.jsonl')
        if not bills:continue
        require(bills[-1]['event']=='done','incomplete phase')
        for e in records(path/'ledger.jsonl'):
            if e['event']=='sample':
                if not e['body']:
                    invalid+=1;require(e['bad']==99999,'invalid count');continue
                j=e['target']
                g=probe(j,e['body'],d)
                require(g['ve']==e['bad'] and g['witnesses']==e['witness'],'witness mismatch')
                checks[e['id']]=g['passed']
                if g['passed']:
                    arr=edges(j)
                    misses=sum(x[:2]!=v for x,v in zip(execute(e['body'],arr,d),truth(j,arr),strict=True))
                    if misses:surprises.append([j,e['id'],misses])
            if e['event']=='terminal':require(e['passed']==checks.get(e['chosen'],False),'pass mismatch')
    print(json.dumps(dict(model=model,replayed=len(checks),invalid=invalid,original_pass=sum(checks.values()),edge_failures=surprises)))
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        for model in sys.argv[2:]:verify(Path(sys.argv[1]),Path(tmp),model)
