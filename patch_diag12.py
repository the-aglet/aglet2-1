# patch_diag12.py - enable scripts right after the place loads (before the network server starts) and print the value.
# Run in the project folder with server.py stopped:  py patch_diag12.py     (backup: gameservers.py.before_diag12)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag12' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = '  game:Load({_lq(place_url)})'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
new = nl.join([
 old,
 '  game:GetService("ScriptContext").ScriptsDisabled = false -- diag12',
 '  print("[aglet] diag12 ScriptsDisabled=" .. tostring(game:GetService("ScriptContext").ScriptsDisabled))',
])
p.with_name('gameservers.py.before_diag12').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, new).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag12')