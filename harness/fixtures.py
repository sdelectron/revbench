from pathlib import Path
import random,sys
D=Path('work/build')
def solution(i):
    if not i:return 'a=a+x;'
    r=random.Random(873465+i)
    c,d,e,f=r.sample(range(5,244),4)
    p,q=r.sample(range(2,16),2)
    op=r.choice(['+','-','^'])
    y=r.choice(['a+x','a^x','a-x','a*3+x'])
    if i%3==1:
        return f'if(b==0){{if(x=={c}){{a=a+{p};b=1;}}else{{a={y};}}}}else{{if(x<{d}){{a=a{op}x;b=0;}}else{{a=a+{q};}}}}'
    if i%3==2:
        return f'if(x=={c}){{b=b^1;}}else{{if(x=={d}){{a=a+{q};b=0;}}else{{if(b==1){{a=a{op}{p};}}else{{a={y};}}}}}}'
    return f'if((a&{r.choice([3,7,15])})=={r.randrange(4)}){{b=b^1;}}if(b==1){{a=a{op}x;}}else{{a=a+{p};}}if(x=={e}){{b=0;}}'
def generate(start,count):
    D.mkdir(parents=True,exist_ok=True)
    src=[]
    for i in range(start,start+count):
        body=solution(i)
        src.append(f'__declspec(dllexport) void f{i:02}(const unsigned char *p,unsigned n,unsigned *s){{unsigned a=s[0],b=s[1];while(n--){{unsigned x=*p++;{body}}}s[0]=a;s[1]=b;}}')
    (D/'night.c').write_text('\n'.join(src))
if __name__=='__main__':generate(0,37)
