"""Detect the original save platform and choose a separate, unused output path."""
from pathlib import Path
import zipfile

from .formats import SIZE, SUD_NAME, switch_records


def detect_source(source):
    path = Path(source).expanduser().resolve()
    if path.is_dir():
        has_pc = any(p.is_file() and SUD_NAME.fullmatch(p.name) for p in path.iterdir())
        switch = path/'savedata000'
        if has_pc and switch.is_file():
            raise ValueError('Folder contains both platforms; select the original save file directly')
        if has_pc:
            return path, 'pc-to-switch'
        if switch.is_file():
            return detect_source(switch)
        raise ValueError('No supported saves found in this folder')
    if not path.is_file():
        raise ValueError('Original save does not exist')
    with path.open('rb') as f:
        magic = f.read(4)
    if magic == b'\0\0\x01\0' and SUD_NAME.fullmatch(path.name):
        return path, 'pc-to-switch'
    if zipfile.is_zipfile(path):
        return path, 'pc-to-switch'
    if path.stat().st_size == SIZE:
        switch_records(path.read_bytes())
        return path, 'switch-to-pc'
    raise ValueError('Unsupported original save; choose UserData.zip, a UserData folder, .sud, or savedata000')


def default_output(source, direction):
    path = Path(source).expanduser().resolve()
    name = path.name if path.is_dir() else path.stem
    suffix = 'Switch' if direction == 'pc-to-switch' else 'Windows'
    base = path.parent/f'{name}-to-{suffix}'
    candidate = base
    index = 2
    while candidate.exists():
        candidate = base.with_name(f'{base.name}-{index}')
        index += 1
    return candidate
