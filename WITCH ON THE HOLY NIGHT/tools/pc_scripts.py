from pathlib import Path
import heapq, struct

def lenzu(data):
    if not data.startswith(b'LenZuCompressor\0'): return data
    size=struct.unpack_from('<I',data,32)[0]
    _,raw,minimum,upper,low,base=data[48:54]
    bits=max(raw,minimum);n=1<<bits;pos=54
    count=data[pos] or n;pos+=1
    weights=[]
    if n*4 < (1+4)*count:
        for i in range(n):
            w=struct.unpack_from('<I',data,pos)[0];pos+=4
            if w:weights.append((w,i,i))
    else:
        for _ in range(count):
            i=data[pos];w=struct.unpack_from('<I',data,pos+1)[0];pos+=5
            if w:weights.append((w,i,i))
    heapq.heapify(weights);serial=n
    while len(weights)>1:
        w0,_,a=heapq.heappop(weights);w1,_,b=heapq.heappop(weights)
        heapq.heappush(weights,(w0+w1,serial,(b,a)));serial+=1
    tree=weights[0][2];bitpos=pos*8
    def read(n):
        nonlocal bitpos
        v=0
        for _ in range(n):
            v=(v<<1)|((data[bitpos//8]>>(7-bitpos%8))&1);bitpos+=1
        return v
    def symbol():
        node=tree
        while isinstance(node,tuple):node=node[read(1)]
        return node
    out=bytearray()
    while len(out)<size:
        match=read(1);length=symbol()
        if match:
            length+=base;distance=(symbol()<<low)+read(low)+base
            if distance>len(out):raise ValueError('Bad distance')
            for _ in range(length):out.append(out[-distance])
        else:
            for _ in range(length+1):out.append(read(8))
    return bytes(out[:size])

def hfa(path):
    with Path(path).open('rb') as f:
        h=f.read(16)
        if h[:12]!=b'HUNEXGGEFA10':raise ValueError('Bad HFA')
        count=struct.unpack_from('<I',h,12)[0];table=f.read(count*128);base=16+count*128
        for i in range(count):
            e=table[128*i:128*(i+1)];name=e[:96].split(b'\0')[0].decode('ascii')
            off,size=struct.unpack_from('<II',e,96);f.seek(base+off)
            yield name,lenzu(f.read(size))
