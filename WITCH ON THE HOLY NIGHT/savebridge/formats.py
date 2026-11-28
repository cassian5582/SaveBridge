"""File containers only; all output stays separate from source saves."""
from datetime import datetime
from pathlib import Path, PurePosixPath
import re
import struct
import zipfile

from .codec import decode_sdc, decode_dcfs, decode_state, encode_dcfs, encode_sdc

SIZE = 0x3FB800
BASE = 7168
STRIDE = 30208
PAGE_SIZE = 14528
SUD_DATA = 0x198e4
SUD_NAME = re.compile(r'WitchOnTheHolyNight(\d{3})\.sud', re.IGNORECASE)


def switch_records(data):
    if len(data) != SIZE:
        raise ValueError(f'Switch savedata000 must be {SIZE} bytes')
    records = {}
    for n in range(138):
        at = BASE + n*STRIDE
        magic, used, history = struct.unpack_from('<HHI', data, at)
        if not used:
            continue
        if magic != 1000 or used != 1:
            raise ValueError(f'Unsupported Switch record header: {n}')
        records[n] = data[at:at+STRIDE]
    return records


def page(record):
    return record[8:8+PAGE_SIZE]


def record_date(record):
    return tuple(struct.unpack_from('<H5B', record, 28040))


def sud_date(data):
    y, mo, _, d, h, mi, s, ms = struct.unpack_from('<8H', data, 4)
    return y, mo, d, h, mi, s


def pc_files(path):
    """Accept UserData.zip, UserData folder, or one .sud without extracting ZIP paths."""
    path = Path(path)
    entries = []
    if path.is_dir():
        entries = [(p.name, p.read_bytes()) for p in sorted(path.iterdir())
                   if p.is_file() and SUD_NAME.fullmatch(p.name)]
    elif path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                name = PurePosixPath(info.filename.replace('\\', '/')).name
                if not SUD_NAME.fullmatch(name):
                    continue
                if info.file_size > 128_000_000:
                    raise ValueError('PC save exceeds supported size')
                entries.append((name, z.read(info)))
    elif path.is_file() and SUD_NAME.fullmatch(path.name):
        entries = [(path.name, path.read_bytes())]
    else:
        raise ValueError('Select UserData.zip, a UserData folder, or a named .sud file')
    result = {}
    for name, data in entries:
        n = int(SUD_NAME.fullmatch(name)[1])
        if n in result:
            raise ValueError(f'Duplicate PC save slot {n}')
        if len(data) <= SUD_DATA or data[:4] != b'\0\0\x01\0':
            raise ValueError(f'Unsupported PC save header: {name}')
        result[n] = data
    if not result:
        raise ValueError('No supported PC save files found')
    return result


def decode_sud(data):
    size = struct.unpack_from('<I', data, SUD_DATA-4)[0]
    if size < 32 or size > len(data)-SUD_DATA-516:
        raise ValueError('PC save compressed-block size mismatch')
    trailer = SUD_DATA+size
    backup_size = struct.unpack_from('<I', data, trailer)[0]
    if trailer+4+backup_size+512 != len(data):
        raise ValueError('PC save backup/footer size mismatch')
    states = decode_dcfs(decode_sdc(data[SUD_DATA:trailer]))
    if backup_size:
        decode_dcfs(decode_sdc(data[trailer+4:trailer+4+backup_size]))
    raw = decode_state(states[-1])
    if len(raw) < 0x135e8 or struct.unpack_from('<I', raw, 0x1101c)[0] != 1280:
        raise ValueError('Unsupported PC snapshot layout')
    return raw, len(states)


def encode_sud(raw, marker, scene_name, scene_id, pc, read_idx, date, slot):
    header = bytearray(512)
    struct.pack_into('<I', header, 0, 0x10000)
    y, mo, d, h, mi, s = date
    weekday = (datetime(y, mo, d).weekday()+1) % 7
    struct.pack_into('<8H', header, 4, y, mo, weekday, d, h, mi, s, 0)
    # This field is the chapter F023, not the numbered .sud file slot.
    chapter = struct.unpack_from('<i', raw, 0x11020+4*23)[0]
    struct.pack_into('<I', header, 20, (chapter+256 if chapter < 0 else chapter))
    if len(marker) >= 256:
        raise ValueError('PC preview marker too long')
    header[24:24+len(marker)] = marker
    # Native saves keep the window/preview kind here, not the scene index.
    window = struct.unpack_from('<i', raw, 0x11020+4*1105)[0] if marker else 0
    struct.pack_into('<I', header, 0x118, window)
    scene = (scene_name.lower()+'.chs').encode('ascii')
    if len(scene) >= 128:
        raise ValueError('Scene filename too long')
    header[0x11c:0x11c+len(scene)] = scene
    replay = struct.unpack_from('<i', raw, 0x11020+4*24)[0]
    struct.pack_into('<4I', header, 0x19c, pc, scene_id, read_idx & 0xffffffff, replay)
    compressed = encode_sdc(encode_dcfs(raw))
    # Black preview: the converter does not contain an image renderer.
    return (bytes(header) + bytes(248*140*3) + struct.pack('<I', len(compressed))
            + compressed + bytes(4+512))  # No scene-backup ring; neutral footer.


def write_output(destination, files, report):
    import json
    destination = Path(destination)
    if destination.exists():
        raise ValueError('Output directory already exists; choose a new directory')
    if not files:
        raise ValueError('No records converted; no output written')
    destination.mkdir(parents=True)
    for name, data in files.items():
        if Path(name).name != name:
            raise ValueError('Invalid output filename')
        (destination/name).write_bytes(data)
    (destination/'conversion_report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
