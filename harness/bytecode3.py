"""Bounded byte loop language -> safe generated Rust. No model text is compiled directly."""
import re,subprocess
from pathlib import Path
OP={'||':1,'&&':2,'|':3,'^':4,'&':5,'==':6,'!=':6,'<':7,'>':7,'<=':7,'>=':7,'<<':8,'>>':8,'+':9,'-':9,'*':10}
WRAP={'+':'add','-':'sub','*':'mul','<<':'shl','>>':'shr'}
def check(ok):
    if not ok:raise ValueError('loop syntax')
def emit(body):
    check(isinstance(body,str) and len(body)<=4800)
    ts=re.findall(r'0x[0-9a-fA-F]+|[0-9]+|[A-Za-z_]+|==|!=|<=|>=|<<|>>|&&|\|\||\S',body)
    check(0<len(ts)<=1000)
    ts.reverse()
    def peek():return ts[-1] if ts else ''
    def take(k=None):
        check(ts and (not k or peek()==k))
        return ts.pop()
    def expr(low=1,d=0):
        check(d<20)
        x=take()
        if x=='(':
            x=expr(1,d+1);take(')')
        elif x=='o':
            take('[');idx=expr(1,d+1);take(']')
            x='read(&o,'+idx+')'
        elif x not in ('a','b','s','t','h','x','i','n'):
            check(re.fullmatch(r'0x[\da-fA-F]+|[0-9]+',x))
            v=int(x,16 if x.startswith('0x') else 10);check(v<2**32)
            x=str(v)+'u32'
        while OP.get(peek(),0)>=low:
            op=take();y=expr(OP[op]+1,d+1)
            if op in WRAP:x=f'({x}).wrapping_{WRAP[op]}({y})'
            elif op in ('&&','||'):x=f'((({x})!=0 {op} ({y})!=0) as u32)'
            elif OP[op] in (6,7):x=f'(({x} {op} {y}) as u32)'
            else:x=f'({x} {op} {y})'
        return x
    def block(d=0):
        check(d<12)
        out=''
        while ts and peek()!='}':
            k=take()
            if k=='if':
                take('(');cond=expr();take(')');take('{')
                out+='if ('+cond+')!=0 {'+block(d+1)+'}';take('}')
                if peek()=='else':
                    take();take('{');out+='else {'+block(d+1)+'}';take('}')
            elif k in ('continue','break'):
                take(';');out+=k+';'
            elif k=='o':
                take('[');idx=expr();take(']');take('=');val=expr();take(';')
                out+='{let idx='+idx+';let value='+val+';if idx>=65 {invalid=true;break;} o[idx as usize]=value&255;}'
            else:
                check(k in ('a','b','s','t'));take('=');out+=k+'='+expr()+';';take(';')
        return out
    code=block();check(not ts and code)
    return code

RUST="""use std::io::{self,BufRead};
fn read(o:&[u32;65],j:u32)->u32{*o.get(j as usize).unwrap_or(&0)}
fn main(){for line in io::stdin().lock().lines(){
let line=line.unwrap();let mut it=line.split_whitespace().map(|z|z.parse::<u32>().unwrap());
let mut a=it.next().unwrap();let mut b=it.next().unwrap();
let bytes=it.collect::<Vec<_>>();let n=bytes.len() as u32;
let (mut s,mut t)=(0u32,0u32);let mut o=[0u32;65];let mut invalid=false;
for i in 0..n {let x=bytes[i as usize];let h=(x as u8 as char).to_digit(16).unwrap_or(u32::MAX);
BODY
}
if invalid {println!("bad");continue;}
print!("{} {}",a,b);for v in o {print!(" {}",v);}println!();
}}"""
def execute(body,inputs,root):
    src=root/'byte.rs';exe=root/'byte.exe'
    src.write_text(RUST.replace('BODY',emit(body)))
    subprocess.run(['rustc','-Awarnings',str(src),'-o',str(exe)],timeout=18,capture_output=True,check=True)
    stream=''.join(' '.join(map(str,[a,b,*xs]))+'\n' for a,b,xs in inputs)
    p=subprocess.run([str(exe)],input=stream,capture_output=True,text=True,check=True,timeout=4)
    lines=p.stdout.splitlines()
    check(len(lines)==len(inputs))
    return [list(map(int,l.split())) if l!='bad' else [] for l in lines]
