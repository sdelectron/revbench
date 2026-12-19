"""Disjoint development-only code generator. Ground truth never supplied to model."""
from pathlib import Path
import random,sys,json,hashlib
def body(i):
    r=random.Random(738290+i)
    p,q,u,v=r.sample(range(1,253),4)
    m=r.choice([3,7,15,31,127])
    n=r.randrange(1,8)
    op=r.choice(['+','-','^'])
    mix=r.choice(['a+x','a^x','a*3+x','(a<<2)^x','(a>>1)+x'])
    cases=[
    f'if(x=={p}){{b=1;continue;}}if(b==1){{a=a{op}{u};b=0;}}else{{a={mix};}}',
    f'if(x=={q}){{break;}}a=a{op}(x+b);if((a&{m})==0){{b=b^1;}}',
    f'if(x<{q}){{a=a+{v};}}else{{a=a-x;}}if(a<{u}){{b=1;}}',
    f'if((x&{m})=={p&m}){{b=b^1;}}if(b==0){{a=(a<<{n})|x;}}else{{a=(a>>{n})^x;}}',
    f'if(b==1){{a={mix};b=x>{p};}}else{{b=x<{q};a=a+{v};}}',
    f'if((a&255)==x){{a=a+{u};b=b^1;}}else{{a=a{op}(x*{v});}}',
    f'if(x=={q}){{a={p};b=0;}}else{{if(x=={u}){{b=1;}}else{{a=a+(x<<b);}}}}',
    f'if(b==0){{a=a+x;}}else{{a=a-x;}}b=((a>>{n})&1);if(x=={p}){{break;}}',
    f'if((x&{m})==0){{continue;}}if(x>{u}){{a=a^({v}+x);}}else{{a=a+{p};}}b=a&1;',
    f'if(a>{p}){{a=(a>>{n})+x;}}else{{a=(a<<1)+{u};}}if(x=={q}){{b=b^1;}}',
    f'if(b==0){{if(x<{u}){{a=a*{p}+x;}}else{{b=1;}}}}else{{a=a-x;b=x!={v};}}',
    f'if(x<{q}){{b=x<{p};}}else{{a=a{op}(x+{v});}}if(b==1){{a=a^({u}*x);}}',
    f'if((x&1)==b){{a=a*{u}+x;}}else{{a=(a>>{n})^{q};}}b=(x>>{n})&1;',
    f'if(x=={u}){{b=1;}}if(x=={q}){{b=0;}}if(b==1){{a=(a+{p})^x;}}',
    f'if((a&{m})==(x&{m})){{a=a^({v}+x);}}if(x>{q}){{b=1;}}else{{b=(a>>{n})&1;}}',
    f'if(b==1){{if(x=={v}){{break;}}a=a*{p}+x;}}else{{a={mix};}}b=x=={u};']
    return cases[i%len(cases)]
def generate(d,start,count):
    d.mkdir(parents=True,exist_ok=False)
    rows=[]
    for i in range(start,start+count):
        rows.append(f'__declspec(dllexport) void f{i}(const unsigned char*p,unsigned n,unsigned*s){{unsigned a=s[0],b=s[1];while(n--){{unsigned x=*p++;{body(i)}}}s[0]=a;s[1]=b;}}')
    (d/'night.c').write_text('\n'.join(rows))
    (d/'Recover.java').write_text(Path('Recover.java').read_text().replace('f[0-9][0-9]','f[0-9]+'))
