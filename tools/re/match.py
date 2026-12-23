#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Name the stock firmware's functions by matching them with our own build of the same SDK example, and write an annotated
# listing, DIR/stock.ann. Usage: match.py DIR, where DIR holds app.bin and, from JieLi's q32s objdump:
#   stock.dis  objdump -d -address-mask=0x1ffffff stock.elf (see mkelf.py)
#   ours.dis   objdump -D -address-mask=0x1ffffff -print-dbg sdk.elf        ours.sym  objdump -t sdk.elf
import re,bisect,collections,sys
R=sys.argv[1].rstrip("/")+"/"
def dis(f):
    o={}
    for l in open(f,errors="replace"):
        m=re.match(r"\s*([0-9a-f]{5,8}):\s+((?:[0-9a-f]{2} )+)\s*(.*)",l)
        if m:
            a=int(m[1],16)
            if a>=0x1e00000: o[a]=(m[3].split("##")[0].strip(),len(m[2].split()))
    return o
def norm(t):
    t=re.sub(r"<.*?>","",t); t=re.sub(r"\b(call|goto)\b.*",r"\1",t); return re.sub(r"-?\b\d{4,}\b","N",t).strip()
O,Sx=dis(R+"ours.dis"),dis(R+"stock.dis"); oa,sa=sorted(O),sorted(Sx)
syms={}
for l in open(R+"ours.sym",errors="replace"):
    m=re.match(r"([0-9a-f]{8}) .{7} (\S+)\s+([0-9a-f]{8}) (?:\.hidden )?(\S+)$",l.rstrip())
    if m and m[2]==".text" and int(m[3],16)>0: syms.setdefault(int(m[1],16),(m[4],int(m[3],16)))
sn=[norm(Sx[a][0]) for a in sa]; K=6; idx=collections.defaultdict(list)
for i in range(len(sn)-K): idx[tuple(sn[i:i+K])].append(i)
names={}; amb=0
for a,(n,z) in sorted(syms.items()):
    i=bisect.bisect_left(oa,a); j=bisect.bisect_left(oa,a+z); f=[norm(O[x][0]) for x in oa[i:j]]
    if len(f)<K or oa[i]!=a: continue
    best=[]
    for c in idx.get(tuple(f[:K]),[]):
        g=sn[c:c+len(f)]; r=sum(x==y for x,y in zip(f,g))/len(f)
        if r>0.85: best.append((r,sa[c]))
    best.sort(reverse=True)
    if best and (len(best)==1 or best[0][0]>best[1][0]): names[best[0][1]]=(n,round(best[0][0],2))
    elif best: amb+=1
print(len(syms),"symbols,",len(names),"named,",amb,"ambiguous")
def ct(a,t):    # call target
    m=re.match(r"call (-?\d+)",t); 
    if m: v=int(m[1]); return a+Sx[a][1]+v
d=open(R+"app.bin","rb").read(); B=0x1e00120
def s_at(v):
    if B<=v<B+len(d):
        e=d.find(b"\0",v-B); s=d[v-B:e]
        if 3<=len(s)<200 and all(9<=c<127 for c in s): return s.decode()
with open(R+"stock.ann","w") as w:
    for a in sa:
        t=Sx[a][0]; x=""
        if a in names: w.write("\n%s:   (%.2f)\n"%names[a])
        c=ct(a,t)
        if c: x=" -> %x %s"%(c,names.get(c,("",))[0])
        m=re.search(r"= (\d{6,})$",t)
        if m:
            v=int(m[1]); q=s_at(v); x=" ; %#x%s"%(v,(" "+repr(q)) if q else "")
        w.write("%x: %s%s\n"%(a,t,x))
