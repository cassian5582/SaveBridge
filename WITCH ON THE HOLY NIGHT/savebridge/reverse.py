"""Experimental Switch -> Steam snapshot reconstruction.

Uses compiled-script metadata and a neutral native-format structure. Advanced
effects/VM call stacks cannot be reconstructed fully from a Switch snapshot.
"""
import math
import re
import struct

from .forward import F_WORDS, F_BYTES, F_BITS, parse_layers
from .profile import basis


def read_f(page):
    values = {}
    for k, n in enumerate(F_WORDS):
        values[n] = struct.unpack_from('<h', page, 12826+2*k)[0]
    for k, n in enumerate(F_BYTES):
        values[n] = page[12961+k]
    for k, n in enumerate(F_BITS):
        values[n] = (page[12954+k//8] >> (k%8)) & 1
    return values


def layer_end(raw):
    pos = 0x135e8
    for _ in range(64):
        flag = raw[pos];pos += 1
        if flag not in (0, 1):
            raise ValueError('Invalid PC template layer')
        if flag:
            if raw[pos] != 0:
                raise ValueError('Unsupported PC template layer kind')
            pos = raw.index(0, pos+1)+1+161
    return pos


def reconstruct(page, profile, template=None):
    scene = struct.unpack_from('<H', page, 24)[0]
    if scene >= len(profile['scenes']):
        raise ValueError(f'Unknown Switch scene {scene}')
    scene_data = profile['scenes'][scene]
    name = scene_data['name']
    text = page[14016:14528].split(b'\0')[0]
    marker = text.split(b'@', 1)[0].decode('ascii')
    notes = []
    if marker:
        entry = scene_data['messages'].get(marker)
        if not entry or not entry[5]:
            raise ValueError(f'No unique PC script mapping for {name}:{marker}')
        # Reject mismatch instead of combining a marker and unrelated position.
        offset, next_offset = struct.unpack_from('<qq', page, 8)
        if (offset, next_offset) != tuple(entry[:2]):
            raise ValueError('Switch script offsets do not match the v0 compatibility profile')
        pc, pointer, args, line, preview_page = entry[5]
    else:
        if struct.unpack_from('<h', page, 36)[0] != 6:
            raise ValueError('Non-message save cannot be mapped safely to a PC message')
        pc, pointer, args, line, preview_page = 48, 0, [], 0, -1
        notes.append('Scene-start fallback; no exact text position')
    if template is not None and (not marker or struct.unpack_from('<I', template, 0x1010)[0] != pc):
        template = None
        notes.append('Template execution context differs; using neutral PC structure')
    if template is None:
        raw = bytearray(basis(profile, 'prefix'))
        tail = basis(profile, 'tail')
        attributes = {}
        notes.append('Neutral PC structure; complex effects, voice and looping sound effects omitted')
        # A base stack word plus the script's four immediate arguments and
        # absolute string pointer, ending at the pending message opcode.
        raw[12:0x100c] = bytes(0x1000)
        operands = [1]+args+[pointer] if marker else []
        for k, v in enumerate(operands):
            struct.pack_into('<I', raw, 12+4*k, v)
        struct.pack_into('<I', raw, 0x100c, len(operands))
    else:
        raw = bytearray(template[:0x135e8])
        tail = template[layer_end(template):]
        attributes = {n: a for n, _, a in parse_layers(template)}
        notes.append('Matched PC template retains its opaque state; motion differences may remain')
    struct.pack_into('<I', raw, 0x1010, pc)
    struct.pack_into('<I', raw, 0x135c8, line)
    filename = (name.lower()+'.chs').encode('ascii')
    raw[0x1352c:0x135ac] = bytes(128)
    raw[0x1352c:0x1352c+len(filename)] = filename
    for n, value in read_f(page).items():
        # Steam does not serialize its message layout into F799..869 like the
        # Switch. Copying those engine-owned words caused the original text bug.
        if not 799 <= n <= 880:
            if n == 23 and value >= 128:
                value -= 256  # Steam's negative chapter numbers wrap into u8.
            struct.pack_into('<i', raw, 0x11020+4*n, value)
    struct.pack_into('<i', raw, 0x11020+4*822, 0)
    stage = page[84:6420]
    layers = bytearray()
    mapped = []
    defaults = basis(profile, 'layer_defaults')
    for n in range(64):
        image = struct.unpack_from('<h', stage, 4+2*n)[0] if n < 40 else -1
        if image == -1:
            layers.append(0);continue
        if image < 0 or image >= len(profile['images']):
            raise ValueError(f'Invalid image id {image}')
        image_name, cx, cy = profile['images'][image]
        a = bytearray(attributes.get(n, defaults))
        def s(at, fmt, value):
            struct.pack_into('<'+fmt, a, at, value)
        def g(at, fmt):
            return struct.unpack_from('<'+fmt, stage, at)[0]
        x, y = g(164+4*n, 'f'), g(324+4*n, 'f')
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('Non-finite layer position')
        s(48, 'f', x*8/3);s(52, 'f', y*2)
        cx, cy = g(1044+4*n, 'f'), g(1204+4*n, 'f')
        s(76, 'i', int(cx));s(80, 'i', int(cy))
        s(56, 'f', -float(int(cx)));s(60, 'f', -float(int(cy)))
        for dst, src in [(84, 964), (88, 2564), (92, 2644)]:
            s(dst, 'f', g(src+2*n, 'h')/1000)
        s(96, 'f', g(804+4*n, 'i')/100)
        r = g(3524+2*n, 'h');s(100, 'i', -2147483648 if r == -32768 else r)
        s(104, 'I', max(0, min(65536, round(g(484+2*n, 'h')*65536/255))))
        s(108, 'i', g(724+2*n, 'h'));s(120, 'i', g(2764+2*n, 'h'))
        layers.extend(b'\x01\x00'+(image_name.lower()+'.mzp').encode('ascii')+b'\0'+a)
        mapped.append([n, image])
    bgm = struct.unpack_from('<h', page, 38)[0]
    target_bgm = f'M{bgm-1:02}.hw'.encode('ascii') if bgm > 0 else None
    native_bgms = re.findall(rb'(?<![A-Za-z0-9_])M\d{2,3}\.hw\0', tail)
    same_bgm = ((not native_bgms and target_bgm is None) or
                (native_bgms and native_bgms[-1][:-1] == target_bgm))
    if not same_bgm:
        tail = basis(profile, 'tail')
        notes.append('Post-layer effect state reset while reconstructing BGM')
    if target_bgm is not None and (template is None or not same_bgm):
        # Two serialized BGM players, two empty auxiliary players, then 20 SE
        # channels. This exact player layout is present in the native samples.
        pattern = struct.pack('<I', 2)+b'\0\0'+struct.pack('<I', 2)+b'\0\0'+struct.pack('<I', 20)
        at = tail.find(pattern)
        if at < 0:
            raise ValueError('Neutral PC BGM block missing')
        volume = max(0, min(100, round(struct.unpack_from('<h', page, 13276)[0]*100/255)))
        player = target_bgm+b'\0\0'+struct.pack('<III', volume, 64, 1)
        tail = tail[:at+5]+b'\x01'+player+tail[at+6:]
    raw.extend(layers);raw.extend(tail)
    return bytes(raw), {
        'scene': scene, 'scene_name': name, 'marker': marker,
        'pc': pc, 'read_idx': preview_page,
        'images': mapped, 'notes': notes,
    }
