from pathlib import Path
import struct

from .formats import (BASE, STRIDE, SIZE, switch_records, page, record_date,
                      pc_files, decode_sud, sud_date, encode_sud, write_output)
from .forward import ForwardConverter, parse_layers
from .profile import load_profile, digest
from .reverse import reconstruct
from .automatic import detect_source, default_output
from .defaults import new_switch_save

LIMITATIONS = [
    'Experimental snapshot conversion; reverse direction has not been loaded in the game.',
    'Global CG/read/unlock progress is not transferred between platforms.',
    'Rewind history, complex effects, VM call stacks, voice and looping audio are not fully mapped.',
    'Bundled profile targets Switch title 0100751018DBA000 v0 and the supplied Steam build.',
]


def to_switch(source, base=None, destination=None, profile_path=None, progress=None):
    profile = load_profile(profile_path)
    data = Path(base).read_bytes() if base else new_switch_save()
    switch_records(data)
    destination = destination if destination is not None else default_output(source, 'pc-to-switch')
    original = pc_files(source)
    converted = {};failures = []
    converter = ForwardConverter(profile)
    for n, sud in sorted(original.items()):
        try:
            raw, count = decode_sud(sud)
            marker = sud[24:280].split(b'\0')[0]
            p, details = converter.page(raw, marker)
            record = bytearray(STRIDE)
            struct.pack_into('<HHI', record, 0, 1000, 1, 0)
            record[8:8+len(p)] = p
            date = sud_date(sud)
            struct.pack_into('<H5B', record, 28040, *date)
            converted[n] = (record, {**details, 'source_slot': n, 'states_decoded': count})
            if progress:progress(f'PC {n:03}: {details["scene_name"]} {details["marker"]}')
        except (ValueError, IndexError, struct.error, UnicodeError) as e:
            failures.append({'source_slot': n, 'reason': str(e)})
    output = bytearray(data)
    output[BASE:] = bytes(len(output)-BASE)
    report = {'direction': 'pc-to-switch', 'profile': profile['id'],
              'converted': [], 'failed': failures, 'limitations': LIMITATIONS,
              'switch_base_sha256': digest(data),
              'system_settings': 'supplied-base' if base else 'built-in-defaults',
              'output_directory': str(Path(destination).resolve())}
    selected = {n: n for n in converted if n < 120}
    if 120 in converted:selected[120] = 120
    # Resume the newest actual save/autosave, excluding old quick comparison.
    candidates = [n for n in converted if n < 120 or 130 <= n <= 139]
    if not candidates and 120 in converted:
        candidates = [120]
    if candidates:
        selected[122] = max(candidates, key=lambda n: (sud_date(original[n]), -n))
    for slot, src in sorted(selected.items()):
        record, details = converted[src]
        output[BASE+slot*STRIDE:BASE+(slot+1)*STRIDE] = record
        report['converted'].append({**details, 'switch_slot': slot})
    manual = [n for n in selected if n < 120]
    if manual:
        latest = max(manual, key=lambda n: (sud_date(original[n]), -n))
        struct.pack_into('<HH', output, 5528, latest//20, latest%20)
    if selected:
        struct.pack_into('<h', output, 344, 1)  # G010: normal title, not first boot.
    report['output_sha256'] = digest(output)
    report['converted_records'] = len(selected)
    if not selected:raise ValueError(f'No supported records: {failures}')
    switch_records(output)
    write_output(destination, {'savedata000': bytes(output)}, report)
    return report


def to_pc(source, destination=None, profile_path=None, template_path=None, progress=None):
    profile = load_profile(profile_path)
    destination = destination if destination is not None else default_output(source, 'switch-to-pc')
    original = Path(source).read_bytes()
    records = switch_records(original)
    templates = {}
    if template_path:
        for _, sud in pc_files(template_path).items():
            raw, _ = decode_sud(sud)
            name = raw[0x1352c:].split(b'\0')[0].decode('ascii').rsplit('.', 1)[0].upper()
            marker = sud[24:280].split(b'\0')[0].split(b'@', 1)[0].decode('ascii')
            templates[(name, marker)] = raw
    report = {'direction': 'switch-to-pc', 'profile': profile['id'],
              'source_sha256': digest(original), 'converted': [], 'failed': [],
              'output_directory': str(Path(destination).resolve()),
              'limitations': LIMITATIONS + ['PC previews are black placeholders; converted .sud files contain one state.']}
    files = {}
    slots = {n: n for n in records if n < 120}
    if 120 in records:slots[120] = 120
    if 122 in records:slots[130] = 122
    for target, src in sorted(slots.items()):
        try:
            rec = records[src];p = page(rec)
            scene = struct.unpack_from('<H', p, 24)[0]
            if scene >= len(profile['scenes']):raise ValueError('Unsupported scene')
            name = profile['scenes'][scene]['name'].upper()
            marker = p[14016:14528].split(b'\0')[0].split(b'@', 1)[0].decode('ascii')
            template = templates.get((name, marker))
            raw, details = reconstruct(p, profile, template)
            sud = encode_sud(raw, marker.encode('ascii'), details['scene_name'],
                             scene, details['pc'], details['read_idx'], record_date(rec), target)
            verify, _ = decode_sud(sud)
            if verify != raw:raise ValueError('PC output state failed verification')
            filename = f'WitchOnTheHolyNight{target:03}.sud'
            files[filename] = sud
            report['converted'].append({**details, 'source_slot': src, 'pc_slot': target,
                                        'sha256': digest(sud), 'matched_template': template is not None})
            if progress:progress(f'Switch {src}: {name} {marker}')
        except (ValueError, IndexError, struct.error, UnicodeError) as e:
            report['failed'].append({'source_slot': src, 'reason': str(e)})
    report['converted_records'] = len(files)
    write_output(destination, files, report)
    return report


def convert(source, destination=None, profile_path=None, progress=None):
    source, direction = detect_source(source)
    if direction == 'pc-to-switch':
        return to_switch(source, destination=destination, profile_path=profile_path, progress=progress)
    return to_pc(source, destination=destination, profile_path=profile_path, progress=progress)
