"""SDC 1.00 decoder, derived from WoH.steam.exe RVA 0x10bd70.

The header stores a PRNG seed, packed and unpacked lengths, and the sum/xor
of the encrypted bytes. Payload encryption adds the high byte of a Delphi
LCG word; the compression is a byte LZ with 128-byte literal runs.
"""
import struct


def _uleb(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return out


def encode_state(raw):
    """Zero/literal state encoding; deliberately avoids native engine dependencies."""
    payload = bytearray(_uleb(len(raw)))
    pos = 0
    while pos < len(raw):
        end = pos
        while end < len(raw) and raw[end] == 0:
            end += 1
        payload.extend(_uleb(end - pos));pos = end
        if pos == len(raw):
            break
        end = pos
        while end < len(raw) and raw[end] != 0:
            end += 1
        payload.extend(_uleb(end - pos));payload.extend(raw[pos:end]);pos = end
    return struct.pack('<III', 1, len(raw), len(payload)) + payload


def encode_dcfs(raw):
    state = encode_state(raw)
    return b'DCFS FORMAT 1.00' + struct.pack('<II', 1, len(state)) + state


def encode_sdc(data, seed=0x13579BDF):
    """Valid literal-only SDC stream with the native checksum/encryption."""
    packed = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i+128]
        packed.append(len(chunk)-1);packed.extend(chunk)
    initial_seed = seed
    enc = bytearray();xor = 0
    for b in packed:
        product = (seed * 0x015A4E35) & 0xffffffff
        value = (b + ((product >> 16) & 255)) & 255
        enc.append(value);xor ^= value
        seed = (product+1) & 0xffffffff
    checksum = (sum(enc) & 0xffff) | (xor << 16)
    return b'SDC FORMAT 1.00\0' + struct.pack(
        '<IIII', initial_seed, len(enc), len(data), checksum) + enc


def decode_sdc(data: bytes) -> bytes:
    if data[:16] != b'SDC FORMAT 1.00\0':
        raise ValueError('Bad SDC signature')
    seed, packed, unpacked, checksum = struct.unpack_from('<4I', data, 16)
    if packed > len(data) - 32 or unpacked > 100_000_000:
        raise ValueError('Invalid SDC sizes')
    enc = data[32:32 + packed]
    xor = 0
    for b in enc:
        xor ^= b
    if (sum(enc) & 0xffff) != (checksum & 0xffff) or xor != checksum >> 16:
        raise ValueError('SDC encrypted checksum mismatch')
    buf = bytearray()
    for b in enc:
        product = (seed * 0x015A4E35) & 0xffffffff
        # The x86 routine takes the high word BEFORE the low-word +1 carry.
        buf.append((b - ((product >> 16) & 0xff)) & 0xff)
        seed = (product + 1) & 0xffffffff
    out = bytearray()
    pos = 0
    while pos < len(buf):
        c = buf[pos]
        pos += 1
        if c & 0x80:
            if pos >= len(buf):
                raise ValueError('Truncated SDC reference')
            length = ((c >> 3) & 15) + 2
            distance = ((c & 7) << 8) + buf[pos] + 2
            pos += 1
            if distance > len(out):
                raise ValueError('SDC reference out of bounds')
            for _ in range(length):
                out.append(out[-distance])
        else:
            length = c + 1
            if pos + length > len(buf):
                raise ValueError('Truncated SDC literals')
            out.extend(buf[pos:pos+length])
            pos += length
        if len(out) > unpacked:
            raise ValueError('SDC output exceeds declared size')
    if len(out) != unpacked:
        raise ValueError(f'SDC length mismatch: {len(out)} != {unpacked}')
    return bytes(out)


def decode_dcfs(data: bytes) -> list[bytes]:
    """Unpack sequential state deltas (WoH.steam.exe RVA 0x62700)."""
    if data[:16] != b'DCFS FORMAT 1.00':
        raise ValueError('Bad DCFS signature')
    count = struct.unpack_from('<I', data, 16)[0]
    if count < 1 or count > 10000:
        raise ValueError('Invalid DCFS count')
    lengths = struct.unpack_from('<' + 'I' * count, data, 20)
    if not lengths[0] or sum(lengths) > 128_000_000:
        raise ValueError('Invalid DCFS expanded size')
    pos = 20 + 4 * count
    first = data[pos:pos + lengths[0]]
    if len(first) != lengths[0]:
        raise ValueError('Truncated first DCFS state')
    pos += lengths[0]
    states = [first]
    output = bytearray(first)
    distance = lengths[0]
    for size in lengths[1:]:
        current = bytearray()
        literal = False
        while len(current) < size:
            length = 0
            shift = 0
            while True:
                if pos >= len(data) or shift > 28:
                    raise ValueError('Bad DCFS delta length')
                b = data[pos]
                pos += 1
                length |= (b & 0x7f) << shift
                if not b & 0x80:
                    break
                shift += 7
            if len(current) + length > size:
                raise ValueError('DCFS delta exceeds state length')
            if literal:
                chunk = data[pos:pos + length]
                pos += length
                output.extend(chunk)
            else:
                # The native pointers keep a constant distance equal to the
                # first state's size, including when later lengths differ.
                start = len(output)
                for _ in range(length):
                    output.append(output[-distance])
                chunk = output[start:]
            if len(chunk) != length:
                raise ValueError('DCFS delta source truncated')
            current.extend(chunk)
            literal = not literal
        states.append(bytes(current))
    if pos != len(data):
        raise ValueError(f'DCFS has {len(data) - pos} extra bytes')
    return states


def decode_state(data: bytes) -> bytes:
    """Expand a state record's zero/literal runs (exe RVA 0xefe60)."""
    mode, raw_size, stored_size = struct.unpack_from('<3I', data)
    if stored_size != len(data) - 12 or raw_size > 10_000_000:
        raise ValueError('Bad state sizes')
    if mode == 0:
        if raw_size != stored_size:
            raise ValueError('Bad raw state size')
        return data[12:]
    if mode != 1:
        raise ValueError('Unsupported state mode')
    pos = 12

    def varint():
        nonlocal pos
        n = 0
        shift = 0
        while True:
            if pos >= len(data) or shift > 28:
                raise ValueError('Bad state varint')
            b = data[pos]
            pos += 1
            n |= (b & 0x7f) << shift
            if not b & 0x80:
                return n
            shift += 7

    if varint() != raw_size:
        raise ValueError('State raw size mismatch')
    out = bytearray()
    while len(out) < raw_size:
        zeros = varint()
        if len(out) + zeros > raw_size:
            raise ValueError('State zero run exceeds output')
        out.extend(b'\0' * zeros)
        if len(out) == raw_size:
            break
        literals = varint()
        if pos + literals > len(data) or len(out) + literals > raw_size:
            raise ValueError('State literal run exceeds output')
        out.extend(data[pos:pos+literals])
        pos += literals
    if len(out) != raw_size or pos != len(data):
        raise ValueError('State not completely consumed')
    return bytes(out)
