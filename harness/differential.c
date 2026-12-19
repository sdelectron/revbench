#include "lzio.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
void orig_init(lua_State*,ZIO*,lua_Reader,void*);
int orig_fill(ZIO*);
size_t orig_read(ZIO*,void*,size_t);
typedef struct { unsigned i,step,end,kind,calls; } Context;
static char buf[256];
static const char *next(lua_State *L,void *ctx,size_t *n){
 Context *s=ctx; unsigned start=s->i;
 ++s->calls;
 if(start==s->end){*n=0;return s->kind ? buf : NULL;}
 *n=s->step<s->end-start?s->step:s->end-start;
 s->i+=*n;return buf+start;
}
int main(void){
 unsigned runs=0,ops=0;
 for(unsigned i=0;i<256;i++)buf[i]=(char)i;
 for(unsigned end=0;end<=256;end++)for(unsigned step=1;step<=17;step++)for(unsigned kind=0;kind<2;kind++){
  Context x={0,step,end,kind,0},y=x;
  ZIO a,b;
  orig_init(NULL,&a,next,&x);luaZ_init(NULL,&b,next,&y);
  assert(a.n==b.n && a.p==b.p && b.reader==next && b.data==&y && !b.L);
  for(unsigned j=0;j<48;j++){
   char u[32]={0},v[32]={0}; size_t n=(j*13+step)%33;
   if(!a.n && j%3==0){assert(orig_fill(&a)==luaZ_fill(&b));}
   else {assert(orig_read(&a,u,n)==luaZ_read(&b,v,n));assert(!memcmp(u,v,32));}
   assert(a.n==b.n && a.p==b.p && x.i==y.i && x.calls==y.calls);
   ops++;
  }runs++;
 }
 printf("%u stream pairs / %u operations matched\n",runs,ops);
}
