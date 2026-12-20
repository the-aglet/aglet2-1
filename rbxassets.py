"""Download Roblox assets for RCC and rewrite their asset references to the local avatar feed.

Files are stored as RCCAssets/<id>.<ext>. A hat (rbxm/xml) points at a mesh and a texture; those are
downloaded too (depth-limited), and when a file is served to RCC every reference in it is rewritten
to http://127.0.0.1:<feed port>/asset/?id=N so RCC never needs the internet.
Binary .rbxm files are handled by decompressing their chunks and rewriting the string properties.
"""
import re
import struct
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSET_DIR = ROOT / 'RCCAssets'
MAX_FILES = 30
MAX_DEPTH = 4
MAX_BYTES = 16 * 1024 * 1024

REF_RE = re.compile(rb'(?:rbxassetid://|https?://(?:www\.|assetdelivery\.|c\d\.)?roblox\.com/(?:v1/)?asset/?\?(?:[A-Za-z]+=[^&"\'<>\s]*&)*?id=)(\d{1,15})(?:&[^"\'<>\s]*)?')
BIN_MAGIC = b'<roblox!\x89\xff\x0d\x0a\x1a\x0a'


def _lz4_block(src, size):
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]; i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255:
                    break
        out += src[i:i + lit]; i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255:
                    break
        ml += 4
        start = len(out) - off
        for k in range(ml):
            out.append(out[start + k])
    if len(out) != size:
        raise ValueError('bad lz4 size')
    return bytes(out)


def _chunks(data):
    """Yield (name, payload) for every chunk of a binary rbxm, payload decompressed."""
    pos = 32
    while pos + 16 <= len(data):
        name = data[pos:pos + 4]
        clen, ulen = struct.unpack_from('<II', data, pos + 4)
        pos += 16
        if clen == 0:
            payload = data[pos:pos + ulen]; pos += ulen
        else:
            payload = _lz4_block(data[pos:pos + clen], ulen); pos += clen
        yield name, payload
        if name == b'END\x00':
            break


def _prop_strings(payload):
    """Return (header_len, [string bytes]) if a PROP chunk holds a string array, else None."""
    try:
        p = 4
        nlen = struct.unpack_from('<I', payload, p)[0]; p += 4 + nlen
        if payload[p] != 1:
            return None
        p += 1
        head = p
        out = []
        while p < len(payload):
            l = struct.unpack_from('<I', payload, p)[0]; p += 4
            if p + l > len(payload):
                return None
            out.append(payload[p:p + l]); p += l
        return head, out
    except (struct.error, IndexError):
        return None


def is_binary(data):
    return data.startswith(b'<roblox!')


def is_model(data):
    return is_binary(data) or data.lstrip()[:7] in (b'<roblox', b'<?xml v')


def references(data):
    """All asset ids a model file points at."""
    found = []
    if is_binary(data):
        try:
            for name, payload in _chunks(data):
                if name == b'PROP':
                    res = _prop_strings(payload)
                    if res:
                        for s in res[1]:
                            found += [int(m.group(1)) for m in REF_RE.finditer(s)]
        except (ValueError, struct.error, IndexError):
            pass
    elif is_model(data):
        found = [int(m.group(1)) for m in REF_RE.finditer(data)]
    return list(dict.fromkeys(found))


def rewrite(data, base_url):
    """Point every asset reference in a model file at base_url ('http://127.0.0.1:PORT/')."""
    return rewrite_with(data, lambda aid: base_url + 'asset/?id=' + str(aid))


def rewrite_with(data, mapper):
    """Replace every asset reference in a model file with mapper(asset_id)."""
    sub = lambda m: mapper(int(m.group(1))).encode()
    if is_binary(data):
        try:
            out = bytearray(data[:32])
            for name, payload in _chunks(data):
                if name == b'PROP':
                    res = _prop_strings(payload)
                    if res:
                        head, strings = res
                        payload = payload[:head] + b''.join(
                            struct.pack('<I', len(t)) + t for t in (REF_RE.sub(sub, s) for s in strings))
                out += name + struct.pack('<II', 0, len(payload)) + b'\0\0\0\0' + payload
            return bytes(out)
        except (ValueError, struct.error, IndexError):
            return data
    if is_model(data):
        return REF_RE.sub(sub, data)
    return data


def find_file(item_id):
    if not re.fullmatch(r'\d{1,15}', str(item_id)) or not ASSET_DIR.is_dir():
        return None
    for f in ASSET_DIR.glob(f'{item_id}.*'):
        return f
    return None


def _download(asset_id):
    last = None
    for url in (f'https://assetdelivery.roblox.com/v1/asset/?id={asset_id}',
                f'https://www.roblox.com/asset/?id={asset_id}'):
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (aglet)', 'Accept': '*/*'})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read(MAX_BYTES)
        except Exception as exc:  # network / HTTP errors: try the next URL
            last = exc
    raise OSError(f'download of {asset_id} failed: {last}')


def _ext(data):
    if is_binary(data):
        return 'rbxm'
    if is_model(data):
        return 'rbxmx'
    if data.startswith(b'\x89PNG'):
        return 'png'
    if data.startswith(b'\xff\xd8'):
        return 'jpg'
    if data[:3] == b'GIF':
        return 'gif'
    if data.startswith(b'version'):
        return 'mesh'
    return 'bin'


def ensure_asset(root_id):
    """Make sure root_id and everything it references is in RCCAssets. Returns True if root_id is available."""
    ASSET_DIR.mkdir(exist_ok=True)
    seen = set()
    queue = [(int(root_id), 0)]
    while queue and len(seen) < MAX_FILES:
        aid, depth = queue.pop(0)
        if aid in seen:
            continue
        seen.add(aid)
        path = find_file(aid)
        try:
            data = path.read_bytes() if path else _download(aid)
        except OSError as exc:
            print('Asset download failed:', exc, flush=True)
            continue
        if not path:
            tmp = ASSET_DIR / f'{aid}.tmp'
            tmp.write_bytes(data)
            tmp.replace(ASSET_DIR / f'{aid}.{_ext(data)}')
        if depth < MAX_DEPTH:
            queue += [(r, depth + 1) for r in references(data)]
    return find_file(root_id) is not None


def stage(root_id, content_dir):
    """Copy root_id and its dependencies into <content_dir>/aglet/ with every reference rewritten to
    rbxasset://aglet/<id>.<ext>, so RCC loads them from disk with no HTTP. Returns the rbxasset URL or None."""
    out = Path(content_dir) / 'aglet'
    out.mkdir(parents=True, exist_ok=True)
    def local(aid):
        f = find_file(aid)
        return f'rbxasset://aglet/{aid}{f.suffix}' if f else f'rbxassetid://{aid}'
    todo, seen = [int(root_id)], set()
    while todo:
        aid = todo.pop()
        if aid in seen:
            continue
        seen.add(aid)
        f = find_file(aid)
        if not f:
            continue
        data = f.read_bytes()
        if is_model(data):
            todo += references(data)
            data = rewrite_with(data, local)
        (out / f'{aid}{f.suffix}').write_bytes(data)
    f = find_file(root_id)
    return f'rbxasset://aglet/{root_id}{f.suffix}' if f else None


if __name__ == '__main__':
    import sys
    rid = int(sys.argv[1])
    ok = ensure_asset(rid)
    print('root downloaded:', ok)
    for f in sorted(ASSET_DIR.glob('*.*')):
        d = f.read_bytes()
        print(f.name, len(d), 'bytes', 'model' if is_model(d) else '', 'refs:', references(d) if is_model(d) else '')
