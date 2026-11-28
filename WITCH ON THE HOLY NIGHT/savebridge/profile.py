import base64
import gzip
import hashlib
import json
from pathlib import Path

DEFAULT_PROFILE = Path(__file__).resolve().parents[1] / 'profiles' / 'woh-v0.json.gz'


def load_profile(path=None):
    path = Path(path) if path else DEFAULT_PROFILE
    with gzip.open(path, 'rt', encoding='utf8') as f:
        data = json.load(f)
    if data.get('format') != 1 or len(data.get('scenes', [])) != 249:
        raise ValueError('Unsupported compatibility profile')
    if len(data.get('images', [])) != 10821:
        raise ValueError('Invalid image index in profile')
    return data


def basis(profile, key):
    return base64.b64decode(profile['pc_basis'][key], validate=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()
