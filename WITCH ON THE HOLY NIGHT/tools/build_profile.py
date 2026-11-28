"""Build a local compatibility index from the user's own game files.

The index contains identifiers/offsets and neutral save structures, not dialogue,
images, executable instructions, encryption keys, or full scripts.
"""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from savebridge.codec import decode_sdc, decode_dcfs, decode_state
from savebridge.forward import parse_layers
from pc_scripts import hfa
from switch_scripts import scenes


def pc_index(data):
    result = {}
    preview_page = -1
    # Message opcode 0x140 preceded by four immediate pushes and a string.
    for pc in range(104, len(data) - 3, 4):
        if struct.unpack_from('<I', data, pc)[0] == 0x12a and struct.unpack_from('<I', data, pc-8)[0] == 0:
            preview_page = struct.unpack_from('<i', data, pc-4)[0]
        if struct.unpack_from('<I', data, pc)[0] != 0x140:
            continue
        packet = struct.unpack_from('<15I', data, pc - 56)
        if packet[:2] != (0x7b, 0x12345678):
            continue
        if any(packet[k] != 0 for k in (4, 6, 8, 10)) or packet[12] != 3:
            continue
        pointer = packet[13] + 48
        if pointer >= len(data) or data[pointer:pointer+1] != b'$':
            continue
        text = data[pointer:data.index(0, pointer)].decode('ascii')
        if not re.fullmatch(r'\$\d{6}(?:@[^\x00]*)?', text):
            continue
        line = struct.unpack_from('<I', data, pc - 60)[0]
        entry = [pc, pointer, [packet[k] for k in (5, 7, 9, 11)], line, preview_page]
        key = text.split('@', 1)[0]
        if key in result:
            result[key] = None  # Do not guess between distinct call sites.
        else:
            result[key] = entry
    return result


def build(main_path, scripts_path, pc_game, pc_template, destination):
    main = Path(main_path).read_bytes()
    image_base = 0x4039a0
    info_base = 0x2f0068
    if main[image_base:image_base + 6] != b'BLACK\0':
        raise ValueError('Unsupported Switch executable build; expected v0')
    images = []
    for i in range(10821):
        name = main[image_base + 32*i:image_base + 32*(i+1)].split(b'\0')[0].decode('ascii')
        cx, cy = struct.unpack_from('<ff', main, info_base + 72*i + 52)
        images.append([name, cx, cy])
    pcs = {}
    for n in range(1000, 1401, 100):
        for name, data in hfa(Path(pc_game) / f'data{n:05}.hfa'):
            pcs[name.rsplit('.', 1)[0].upper()] = pc_index(data)
    scene_data = []
    matches = 0
    for name, data in scenes(scripts_path):
        messages = {}; ambiguous = set()
        for m in re.finditer(rb'_ZM([0-9a-fA-F]{3})([0-9a-fA-F]{2})\((\$\d{6}[^)]*)\);', data):
            text = m[3].decode('ascii');key = text.split('@', 1)[0]
            pc = pcs.get(name.upper(), {}).get(key)
            if pc:
                matches += 1
            if key in messages:
                ambiguous.add(key)
            messages[key] = [m.start()-1, m.end(), int(m[1], 16), int(m[2], 16), text, pc]
        for key in ambiguous:
            del messages[key]
        scene_data.append({'name': name, 'messages': messages, 'ambiguous': sorted(ambiguous)})
    sud = Path(pc_template).read_bytes()
    raw = decode_state(decode_dcfs(decode_sdc(sud[0x198e4:]))[-1])
    layers = parse_layers(raw)
    pos = 0x135e8
    for _ in range(64):
        present = raw[pos];pos += 1
        if present:
            pos = raw.index(0, pos+1) + 1 + 161
    tail = raw[pos:]
    if re.search(rb'\w+\.hw\0', tail):
        raise ValueError('Use an initial PC save without music for the neutral template')
    prefix = bytearray(raw[:0x135e8])
    prefix[12:0x100c] = bytes(0x1000)
    prefix[0x11020:0x12420] = bytes(1280*4)
    prefix[0x1352c:0x135ac] = bytes(128)
    struct.pack_into('<I', prefix, 0x100c, 0)
    struct.pack_into('<I', prefix, 0x1010, 48)
    result = {
        'format': 1, 'id': 'woh-switch-v0-steam-2023',
        'switch_title_id': '0100751018DBA000',
        'switch_main_sha256': hashlib.sha256(main).hexdigest(),
        'switch_scripts_sha256': hashlib.sha256(Path(scripts_path).read_bytes()).hexdigest(),
        'scenes': scene_data, 'images': images,
        'pc_basis': {
            'prefix': base64.b64encode(prefix).decode(),
            'tail': base64.b64encode(tail).decode(),
            'layer_defaults': base64.b64encode(layers[0][2]).decode(),
        },
    }
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(destination, 'wt', encoding='utf8') as f:
        json.dump(result, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(scene_data)} scenes, {matches} bidirectional message mappings')
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ['switch-main', 'scripts', 'pc-game', 'pc-template', 'output']:
        ap.add_argument('--'+name, required=True)
    a = ap.parse_args()
    build(a.switch_main, a.scripts, a.pc_game, a.pc_template, a.output)
