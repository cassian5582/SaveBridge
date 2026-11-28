# SPDX-License-Identifier: MPL-2.0
"""Experimental Steam -> Switch Witch on the Holy Night save conversion.

This converts manual/quick snapshots, not the complete engine or global data.
All source files are read-only; a separate output directory is required.
Switch byte layout and variable lists reference AuroraWright/knife (MPL-2.0):
https://github.com/AuroraWright/knife/blob/main/knife/src/savedata.rs
https://github.com/AuroraWright/knife/blob/main/knife/src/save_tables.rs
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import re
import struct
import zipfile

from .codec import decode_sdc, decode_dcfs, decode_state


F_WORDS = [0,1,2,3,4,5,6,7,8,9,991,985,954,10,1122,966,965,964,931,932,933,934,935,936,937,938,939,161,162,163,164,165,166,167,168]
F_BITS = [998,997,996,994,993,991,992,988,987,986,984,822,1104,929,983,975,500]
F_BYTES = [
    298,1100,989,982,10,963,962,1101,981,799,800,801,802,803,804,805,806,807,808,809,
    810,811,812,813,814,815,816,817,818,819,820,821,823,824,825,826,827,828,829,830,
    831,832,833,834,835,836,837,838,839,840,841,842,843,844,845,846,847,848,849,850,
    851,852,853,854,855,856,857,858,859,860,861,862,863,864,865,866,867,868,869,10,
    11,12,13,14,15,16,17,18,20,21,22,23,31,32,1105,1106,1107,1108,1109,24,
    25,26,1103,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,
    68,69,80,98,100,101,33,102,103,105,106,107,104,110,111,112,113,114,115,116,
    117,118,119,120,121,122,130,131,132,133,134,135,136,137,138,139,140,141,142,143,
    144,145,146,147,148,149,151,152,153,154,155,156,157,158,170,171,180,1098,190,191,
    201,202,203,204,205,206,207,208,209,210,211,212,213,214,215,216,217,218,219,220,
    221,222,223,231,232,233,234,235,236,237,238,239,240,241,242,243,244,245,246,247,
    248,249,250,251,252,253,261,262,263,264,265,266,267,268,269,270,271,272,273,274,
    275,276,277,278,279,280,281,282,283,291,292,293,294,295,296,297,299,300,301,302,
    303,304,305,306,307,308,309,310,311,312,313,321,322,323,324,325,326,327,328,329,
    330,331,332,333,334,335,336,199,200,995,459,
]


def i16(b, o, x): struct.pack_into('<h', b, o, max(-32768, min(32767, round(x))))
def i32(b, o, x): struct.pack_into('<i', b, o, int(x))
def f32(b, o, x): struct.pack_into('<f', b, o, float(x))
def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def s32(b, o): return struct.unpack_from('<i', b, o)[0]
def fl(b, o): return struct.unpack_from('<f', b, o)[0]
def sha(b): return hashlib.sha256(b).hexdigest()


def empty_stage(scene):
    s = bytearray(0x18c0)
    i16(s, 0, -1)
    for n in range(40):
        for at in [4,2484,2764,2844]: i16(s,at+2*n,-1)
        s[124+n]=255
        for at in [964,1684,2564,2644]: i16(s,at+2*n,1000)
        f32(s,4844+16*n,1); f32(s,4848+16*n,1)
        s[5484+18*n+6:5484+18*n+9]=b'\xff'*3
    s[6244]=0x78
    dark = scene in [*range(6,12),0x3b,0x42,0x49,0x4a,*range(0x81,0x88),0x89,0x8a,0xa3,0xbb,0xc0,0xc5,0xd0,0xd2,0xd5,0xd8,0xf7]
    i16(s,6204,0 if dark else 1)
    for delta,value in [(6,1000),(8,320),(10,224),(18,1000)]: i16(s,6204+delta,value)
    return s


def parse_layers(raw):
    # Fixed prefix of the supplied Windows build, validated on all 39 saves.
    if len(raw)<0x135e8 or u32(raw,0x135e4)!=64 or u32(raw,0x1101c)!=1280:
        raise ValueError('Unsupported Steam snapshot layout')
    pos=0x135e8
    result=[]
    for n in range(64):
        present=raw[pos];pos+=1
        if present not in (0,1): raise ValueError('Bad layer presence')
        if not present: continue
        kind=raw[pos];pos+=1
        if kind!=0: raise ValueError(f'Unsupported layer kind {kind}')
        end=raw.index(0,pos)
        name=raw[pos:end].decode('ascii');pos=end+1
        attr=raw[pos:pos+161];pos+=161
        if len(attr)!=161: raise ValueError('Truncated layer')
        result.append((n,name,attr))
    return result


class ForwardConverter:
    def __init__(self, profile):
        self.profile = profile
        self.images = {item[0].upper(): i for i, item in enumerate(profile['images'])}
        self.scenes = {name.upper(): (i, scene) for i, scene in enumerate(profile['scenes']) for name in [scene['name']]}

    def stage(self, raw, scene):
        stage=empty_stage(scene);notes=[];mapped=[]
        for n,name,a in parse_layers(raw):
            if n>=40:
                notes.append(f'Windows-only layer {n} omitted');continue
            key=name.rsplit('.',1)[0].upper()
            if key not in self.images: raise ValueError(f'Unknown image: {name}')
            image=self.images[key];mapped.append({'layer':n,'name':name,'id':image})
            i16(stage,4+2*n,image)
            # Position conversion is calibrated against the supplied scene-1
            # saves; Steam rounds positions to its 640x362 render units.
            f32(stage,164+4*n,round(fl(a,48)*0.75)*0.5)
            f32(stage,324+4*n,round(fl(a,52)*0.75)*(2/3))
            i16(stage,484+2*n,u32(a,104)*255/65536)
            i16(stage,724+2*n,s32(a,108))
            i32(stage,804+4*n,round(fl(a,96)*100))
            for dst,src in [(964,84),(2564,88),(2644,92)]:
                v=fl(a,src)
                if not math.isfinite(v) or abs(v)>30: raise ValueError('Unsupported scale')
                i16(stage,dst+2*n,v*1000)
            for dst,src,info_at in [(1044,76,52),(1204,80,56)]:
                center=self.profile['images'][image][1 if info_at==52 else 2]
                # Preserve explicit custom pivots; use the exact Switch center
                # when the PC stores its integer truncation.
                if s32(a,src)!=math.trunc(center): center=float(s32(a,src))
                f32(stage,dst+4*n,center)
            i16(stage,2764+2*n,s32(a,120))
            i16(stage,3524+2*n,-32768 if s32(a,100)==-2147483648 else s32(a,100))
            i16(stage,5484+18*n+2,s32(a,76)*-1)
            i16(stage,5484+18*n+4,s32(a,80)*-1)
            alpha=struct.unpack_from('<h',stage,484+2*n)[0]
            i16(stage,2244+2*n,alpha);i16(stage,2324+2*n,alpha)
            # Motion/fade clocks, complex clipping, and rendering effects are
            # intentionally not reconstructed by this experimental converter.
        return stage,mapped,notes

    def page(self, raw, marker):
        name=raw[0x1352c:].split(b'\0')[0].decode('ascii').rsplit('.',1)[0].upper()
        if name not in self.scenes: raise ValueError(f'Unknown scene: {name}')
        scene, scene_data = self.scenes[name]
        fallback = not marker
        if marker:
            key=marker.decode('ascii').split('@',1)[0]
            if key not in scene_data['messages']:
                raise ValueError(f'Marker {key} missing from profile scene {name}')
            entry=scene_data['messages'][key]
            offset,next_offset,read_idx,read_sub=entry[:4]
            text=entry[4].encode('ascii')
        else:
            offset=next_offset=read_idx=read_sub=0;text=b''
        page=bytearray(14528)
        i32(page,0,max(1,s32(raw,0)));i32(page,4,max(1,s32(raw,0)))
        struct.pack_into('<qqHHH',page,8,offset,next_offset,scene,read_idx,read_sub)
        i16(page,36,6 if fallback else 0)
        bgms=re.findall(rb'(?<![A-Za-z0-9_])M(\d{2,3})\.hw\0',raw)
        i16(page,38,int(bgms[-1])+1 if bgms else -1)
        i16(page,13276,255 if bgms else 0)
        for ch in range(20):
            i16(page,40+2*ch,-1);page[13282+ch]=100
            page[13424+20*ch:13424+20*(ch+1)]=bytes([0,0,255,255,255,255,255,255,0,255,255,255,255,255,255,255,0,0,0,0])
        stage,images,notes=self.stage(raw,scene)
        page[84:84+6336]=stage;page[6420:6420+6336]=stage
        def f(n): return s32(raw,0x11020+4*n)
        for k,n in enumerate(F_WORDS): i16(page,12826+2*k,f(n))
        for k,n in enumerate(F_BITS):
            if f(n):page[12954+k//8]|=1<<(k%8)
        # The Steam snapshots do not carry Switch's F822 page-mode state:
        # all supplied PC samples have 0, whereas native Switch samples and
        # START_SCRIPT/TEATIME initializers set 1. Restoring 0 selects the
        # alternative message layout and shifts the text to the right.
        page[12954+F_BITS.index(822)//8] |= 1 << (F_BITS.index(822)%8)
        for k,n in enumerate(F_BYTES):page[12961+k]=f(n)&255
        i32(page,13264,-1)
        if len(text)>=512:raise ValueError('Text argument too long')
        page[14016:14016+len(text)]=text
        return page,{'scene':scene,'scene_name':name,'marker':marker.decode('ascii'),'offset':offset,'next_offset':next_offset,'scene_restart_fallback':fallback,'images':images,'notes':notes}
