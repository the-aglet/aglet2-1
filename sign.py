"""RSA signing for join scripts (what the patched client checks). Python 3 standard library only.

The patched client/RCC only trust data signed by YOUR key. rbxpatch/patcher put the public half in the exe;
this file signs with the private half (rbxsig_private.pem = 1024 bit, rbxsig2_private.pem = 2048 bit).

A signed script looks like:   --rbxsig%<base64 signature>%<CRLF><script text>
(rbxsig2:                     --rbxsig2%<base64 signature>%<CRLF><script text>)
The signature is RSASSA-PKCS1-v1_5 over the exact bytes after the second % (the CRLF and the script text).

Settings (environment variables, all optional):
    AGLET_SIGN_KEY_DIR   folder holding rbxsig_private.pem / rbxsig2_private.pem   (default: this folder)
    AGLET_SIGN_SCHEME    rbxsig (default, SHA-1) or rbxsig2 (SHA-256) or none        which header the join script gets
    AGLET_SIGN_REQUIRED  1 = refuse to hand out an unsigned join script if the key is missing

Command line:
    py sign.py selftest              sign a string and check it with the public key blob
    py sign.py sign "some text"      print the signed text
"""
import base64
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# DER "DigestInfo" prefixes for PKCS#1 v1.5
_DIGEST_INFO = {
    'sha1': bytes.fromhex('3021300906052b0e03021a05000414'),
    'sha256': bytes.fromhex('3031300d060960864801650304020105000420'),
}
SCHEMES = {'rbxsig': ('rbxsig_private.pem', 'sha1'), 'rbxsig2': ('rbxsig2_private.pem', 'sha256')}

_keys = {}


class SignError(Exception):
    pass


def _der(data, pos=0):
    """One DER element -> (tag, content bytes, position after it)."""
    tag = data[pos]
    ln = data[pos + 1]
    pos += 2
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(data[pos:pos + n], 'big')
        pos += n
    return tag, data[pos:pos + ln], pos + ln


def load_private_key(path):
    """PKCS#1 'BEGIN RSA PRIVATE KEY' PEM -> dict(n, e, d, p, q, dp, dq, qi, size)."""
    text = Path(path).read_text(encoding='ascii', errors='ignore')
    if 'BEGIN RSA PRIVATE KEY' not in text:
        raise SignError('%s is not a PKCS#1 "BEGIN RSA PRIVATE KEY" file (the patcher writes this format).' % path)
    body = ''.join(l for l in text.splitlines() if l and not l.startswith('-----'))
    der = base64.b64decode(body)
    tag, seq, _ = _der(der)
    if tag != 0x30:
        raise SignError('Unreadable private key: ' + str(path))
    nums, pos = [], 0
    while pos < len(seq):
        t, c, pos = _der(seq, pos)
        nums.append(int.from_bytes(c, 'big'))
    if len(nums) < 9:
        raise SignError('Private key is missing fields: ' + str(path))
    _, n, e, d, p, q, dp, dq, qi = nums[:9]
    return {'n': n, 'e': e, 'd': d, 'p': p, 'q': q, 'dp': dp, 'dq': dq, 'qi': qi, 'size': (n.bit_length() + 7) // 8}


def _key_for(scheme):
    if scheme not in SCHEMES:
        raise SignError('Unknown signing scheme: ' + scheme)
    if scheme not in _keys:
        folder = Path(os.environ.get('AGLET_SIGN_KEY_DIR') or ROOT)
        path = folder / SCHEMES[scheme][0]
        if not path.is_file():
            raise SignError('%s not found. Copy it from C:\\rbxpatch next to server.py (or set AGLET_SIGN_KEY_DIR).' % path.name)
        _keys[scheme] = load_private_key(path)
    return _keys[scheme]


def rsa_sign(data, key, hash_name):
    digest = hashlib.new(hash_name, data).digest()
    t = _DIGEST_INFO[hash_name] + digest
    if key['size'] < len(t) + 11:
        raise SignError('RSA key too small for %s.' % hash_name)
    em = b'\x00\x01' + b'\xff' * (key['size'] - len(t) - 3) + b'\x00' + t
    m = int.from_bytes(em, 'big')
    # CRT is ~4x faster than pow(m, d, n) and gives the same result
    m1 = pow(m, key['dp'], key['p'])
    m2 = pow(m, key['dq'], key['q'])
    h = (key['qi'] * (m1 - m2)) % key['p']
    s = m2 + h * key['q']
    return s.to_bytes(key['size'], 'big')


def scheme():
    return (os.environ.get('AGLET_SIGN_SCHEME') or 'rbxsig').strip().lower()


def available():
    """True when the join script can be signed with the configured scheme."""
    s = scheme()
    if s == 'none':
        return False
    try:
        _key_for(s)
        return True
    except SignError:
        return False


def sign_script(script, which=None):
    """'--rbxsig%<sig>%' + script. `script` is str or bytes; the signature covers exactly these bytes."""
    which = which or scheme()
    key = _key_for(which)
    raw = script.encode('utf-8') if isinstance(script, str) else script
    # The client runs this as a script: line 1 is the "--rbxsig%...%" comment, the JSON must start on line 2.
    # The signature covers everything after the second % (the CRLF included).
    body = b'\r\n' + raw
    sig = base64.b64encode(rsa_sign(body, key, SCHEMES[which][1])).decode('ascii')
    return '--%s%%%s%%%s' % (which, sig, body.decode('utf-8'))


# ---------------------------------------------------------------- self test (no third-party libraries)

def _blob_to_n_e(blob_b64):
    """Windows CSP PUBLICKEYBLOB (what rbxsig_blob.txt holds) -> (n, e)."""
    blob = base64.b64decode(blob_b64)
    if blob[:2] != b'\x06\x02' or blob[8:12] != b'RSA1':
        raise SignError('Not a CSP public key blob.')
    bits = int.from_bytes(blob[12:16], 'little')
    e = int.from_bytes(blob[16:20], 'little')
    n = int.from_bytes(blob[20:20 + bits // 8], 'little')
    return n, e


def verify(signed_text, blob_b64):
    """Check a '--rbxsig%..%script' string against a public key blob. Returns True/False."""
    head, rest = signed_text.split('%', 1)
    sig_b64, script = rest.split('%', 1)
    which = head.lstrip('-')
    assert script.startswith('\r\n'), 'script must start on a new line'
    n, e = _blob_to_n_e(blob_b64)
    size = (n.bit_length() + 7) // 8
    em = pow(int.from_bytes(base64.b64decode(sig_b64), 'big'), e, n).to_bytes(size, 'big')
    t = _DIGEST_INFO[SCHEMES[which][1]] + hashlib.new(SCHEMES[which][1], script.encode('utf-8')).digest()
    return em == b'\x00\x01' + b'\xff' * (size - len(t) - 3) + b'\x00' + t


def _selftest():
    folder = Path(os.environ.get('AGLET_SIGN_KEY_DIR') or ROOT)
    bad = 0
    for which in SCHEMES:
        blob = folder / (which + '_blob.txt')
        try:
            _key_for(which)
        except SignError as exc:
            print('%-8s SKIP  %s' % (which, exc))
            continue
        if not blob.is_file():
            print('%-8s SKIP  %s not found (copy it next to the private key to enable this check)' % (which, blob.name))
            continue
        signed = sign_script('{"hello":"world"}', which)
        ok = verify(signed, blob.read_text().strip())
        print('%-8s %s' % (which, 'OK   signature verifies against %s' % blob.name if ok else
                           'FAIL signature does NOT match %s - private key and blob are from different runs' % blob.name))
        bad += 0 if ok else 1
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        _selftest()
    elif len(sys.argv) > 2 and sys.argv[1] == 'sign':
        print(sign_script(sys.argv[2]))
    else:
        print(__doc__.split('Command line:')[1])