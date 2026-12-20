"""Patch a 2015-2019 Roblox client (Player, Studio, RCC) to talk to your site and trust YOUR signing keys.
Python 3 standard library only. Same job as github.com/worships/roblox-auto-patcher, with a replacement count per step.

    py patch_client.py -f RobloxPlayerBeta.exe -u aglets.com --keys C:\\rbxpatch
    py patch_client.py -f RobloxPlayerBeta.exe -u aglets.com --keys C:\\rbxpatch --rbxsig2

What it does (all replacements are same-length, so no offsets move):
  1. every "roblox.com" -> your 10-character domain (ASCII and UTF-16)
  2. the built-in rbxsig public key (text)  -> contents of rbxsig_blob.txt     (1024 bit)
  3. with --rbxsig2: the rbxsig2 public key -> contents of rbxsig2_blob.txt    (2048 bit)
Use the SAME key files you patched RCC with, otherwise the client rejects what the server signs (and RCC what the client sends).
The patched copy is written as <name>_patched.<ext>; --overwrite replaces the original (a .bak copy is kept).
"""
import argparse
import shutil
import sys
from pathlib import Path

ORIG_RBXSIG = b"BgIAAACkAABSU0ExAAQAAAEAAQCjbUyx9OXTBcWEAonZOfAoT7YhMS+L21WwAZlsEjvzHXQpulpasNFhC1U6tBX6c8Qey2fiRBXHpqbh7vAC7u2niT6dMLLqY9UzII0jyxKD/EUODcQHTKpbM18FRobqLcvK0DNdIaHwypr7NRnSWk4NXhtM0v40W7/mr35PxbJ8rQ=="
ORIG_RBXSIG2 = b"BgIAAACkAABSU0ExAAgAAAEAAQCNZRHQl+EOqisSjjeiqRvMpxx/2yWBlbUdQijI6YOS/aLu9RLIHszN/zz6XERLFJ5RZCA1cCKnQCAWHbPnBb1D4JGCaOU7RE820oYLvn/JB4inOQ3Zn4DFPDs7dB7lfheg3Z7UQQuApot27FkCcC6m/Kg4M9BFINdYAERPfnXMd/8/FQTWZoZFwJlTGGmpubYl5Lu/031Tu1N4hPy54fArIMAo38ckX6ddkS7zpZIZT0iCfxBpH9KCYYmBz2sDrozS0Idq+xhdhDfSQN9LBkK7shrJiJBzTO/S3YAyA3OgSqW+KNYGK0zeGg/23I8KoMs5ey75dlx0KsdJjp1Gc4+w"


def replace_all(data, old, new):
    assert len(old) == len(new), 'replacement must have the same length'
    return data.replace(old, new), data.count(old)


def wide(b):
    return b.decode('ascii').encode('utf-16-le')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('-f', '--filePath', required=True, help='exe to patch (Player, Studio, RCC)')
    ap.add_argument('-u', '--url', required=True, help='replacement for roblox.com, exactly 10 characters, e.g. aglets.com')
    ap.add_argument('-k', '--keys', default='.', help='folder with rbxsig_blob.txt / rbxsig2_blob.txt (default: current folder)')
    ap.add_argument('-r', '--rbxsig2', action='store_true', help='also replace the rbxsig2 key')
    ap.add_argument('-b', '--bootstrapper', action='store_true', help='only replace the domain (launcher / bootstrapper)')
    ap.add_argument('-o', '--overwrite', action='store_true', help='overwrite the original file (keeps a .bak)')
    a = ap.parse_args()

    if len(a.url) != 10 or not all(c.isascii() and (c.isalnum() or c == '.') for c in a.url):
        sys.exit('Error: the URL must be exactly 10 characters (letters, digits, dots). "roblox.com" is 10; %r is %d.' % (a.url, len(a.url)))
    src = Path(a.filePath)
    data = src.read_bytes()
    report = []

    data, n = replace_all(data, b'roblox.com', a.url.encode())
    data, w = replace_all(data, wide(b'roblox.com'), wide(a.url.encode()))
    report.append(('roblox.com -> %s' % a.url, n, w))

    if not a.bootstrapper:
        keys = Path(a.keys)
        pairs = [('rbxsig key', ORIG_RBXSIG, keys / 'rbxsig_blob.txt')]
        if a.rbxsig2:
            pairs.append(('rbxsig2 key', ORIG_RBXSIG2, keys / 'rbxsig2_blob.txt'))
        for label, orig, blobfile in pairs:
            if not blobfile.is_file():
                sys.exit('Error: %s not found (use --keys <folder>).' % blobfile)
            blob = blobfile.read_bytes().strip()
            if len(blob) != len(orig):
                sys.exit('Error: %s is %d bytes, expected %d. It must be the base64 CSP blob made by the patcher.' % (blobfile.name, len(blob), len(orig)))
            data, n = replace_all(data, orig, blob)
            report.append((label, n, 0))

    out = src if a.overwrite else src.with_name('%s_patched%s' % (src.stem, src.suffix))
    if a.overwrite:
        shutil.copy2(src, src.with_name(src.name + '.bak'))
    out.write_bytes(data)

    print('Patched %s -> %s' % (src.name, out))
    bad = False
    for label, n, w in report:
        print('  %-22s %d replaced%s' % (label, n, (' (+%d UTF-16)' % w) if w else ''))
        if n == 0 and w == 0:
            bad = True
            print('    ^ nothing found: already patched, or this build keeps it somewhere else')
    if bad:
        print('A step that finds nothing usually means the file was patched before, or it is not the right exe.')


if __name__ == '__main__':
    main()
