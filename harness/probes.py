import ctypes as C,random,subprocess
from broker import *
from bytecode3 import execute,emit
from fixtures import D,solution
class Pair(C.Structure):_fields_=[('value',C.c_uint32),('mode',C.c_uint32)]
def inputs(job,private,mode=None):
    rng=random.Random((91933 if private else 71290)+int(job[1:]))
    def val():return rng.getrandbits(32)
    if mode is not None:return [(val(),mode,bytes([x])) for x in range(256)]
    if not private:
        # Exhaust the single-byte alphabet with both incoming modes.
        return [(val(),m,bytes([x])) for x in range(256) for m in [0,1]]+[(val(),i%2,rng.randbytes(i%13)) for i in range(96)]
    out=[]
    for i in range(512):
        xs=bytearray(rng.randbytes(rng.randrange(3,41)))
        if i<256:xs[0]=i
        if i%5==0:xs[-1]=0
        out.append((val(),i%2,bytes(xs)))
    return out
def truth(job,arr):
    dll=C.CDLL(str((D/'night.dll').resolve()))
    f=getattr(dll,job);f.argtypes=[C.c_char_p,C.c_uint32,C.POINTER(Pair)];f.restype=None
    ans=[]
    for a,b,x in arr:
        p=Pair(a,b);f(x,len(x),C.byref(p));ans.append([p.value,p.mode])
    return ans
def probe(job,body,root,part=None):
    v=inputs(job,False,part[0] if part else None)
    h=inputs(job,True,part[0] if part else None)
    require(not set(v)&set(h),'probe overlap')
    inp=v+h
    got=execute(body,inp,root)
    correct=truth(job,inp)
    diffs=[];bad_h=0
    for i,(g,e) in enumerate(zip(got,correct,strict=True)):
        if not g or (g[part[1]]!=e[part[1]] if part else g[:2]!=e):
            if i>=len(v):bad_h+=1;continue
            a,b,x=inp[i];diffs.append(dict(a=a,b=b,bytes=list(x),expected=e,actual=g[:2]))
    return dict(visible=len(v),private=len(h),ve=len(diffs),he=bad_h,passed=not diffs and not bad_h,witnesses=diffs[:3])

