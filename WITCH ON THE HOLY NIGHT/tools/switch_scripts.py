"""Scene archive reader, using the documented MZP/MZX formats from Knife.
Reference: https://github.com/AuroraWright/knife (MPL-2.0).
"""
import struct
from pathlib import Path


def mzp(data):
    if data[:6] != b'mrgd00': raise ValueError('Bad MZP')
    count = struct.unpack_from('<H', data, 6)[0]
    base = 8 + 8 * count
    out = []
    for i in range(count):
        sector, offset, sectors, low = struct.unpack_from('<4H', data, 8+8*i)
        start = base + (sector << 11) + (offset & 0xfff) + ((offset >> 12) << 27)
        size = low if sectors == 0 else ((sectors-1)//32)*0x10000+low
        out.append(data[start:start+size])
    return out


def mzx(data):
    if data[:4] != b'MZX0': return data
    size = struct.unpack_from('<I', data, 4)[0]
    out = bytearray(); ring = [b'\0\0']*64; rp = 0; last = b'\0\0'; clear = 0; pos = 8
    while len(out) < size:
        if clear <= 0: clear=0x1000;last=b'\0\0'
        c=data[pos];pos+=1;arg=c>>2;kind=c&3
        clear-=1 if kind==2 else arg+1
        if kind==0: out.extend(last*(arg+1))
        elif kind==1:
            distance=(data[pos]+1)*2;pos+=1
            for _ in range((arg+1)*2):out.append(out[-distance])
            last=out[-2:]
        elif kind==2:last=ring[arg];out.extend(last)
        else:
            for _ in range(arg+1):
                last=data[pos:pos+2];pos+=2;ring[rp]=last;rp=(rp+1)%64;out.extend(last)
    return bytes(x^255 for x in out[:size])


def scenes(path):
    entries=mzp(Path(path).read_bytes())
    names=[x.split(b'\0',1)[0].split(b'\r',1)[0].decode('ascii') for x in [entries[0][i:i+32] for i in range(0,len(entries[0]),32)]]
    return [(name,mzx(data)) for name,data in zip(names,entries[3:])]
