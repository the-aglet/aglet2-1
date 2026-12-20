# patch_diag16.py - send VerifyScriptHash off and ScriptSecurityError logging on, all prefix variants.
# Run in the project folder with server.py stopped:  py patch_diag16.py     (backup: server.py.before_diag16)
import pathlib, sys
p = pathlib.Path(__file__).with_name('server.py')
raw = p.read_bytes().decode('utf-8')
if 'diag16' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = "        d['FFlagDebugLocalRccServerConnection'] = 'True'"
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lines = [
 "        # diag16: script hash / security flags",
 "        for pre in ('FFlag', 'DFFlag', 'SFFlag'):",
 "            d[pre + 'VerifyScriptHash'] = 'False'",
 "        for pre in ('FLog', 'DFLog'):",
 "            for n in ('ScriptSecurityError', 'VerifyScriptHash'):",
 "                d[pre + n] = '7'",
 old,
]
p.with_name('server.py.before_diag16').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lines)).encode('utf-8'))
print('patched; backup is server.py.before_diag16')