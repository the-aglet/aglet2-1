# patch_diag11.py - turn automatic character loading back on (undoes the CharacterAutoLoads=false from patch_diag9.py).
# Run in the project folder with server.py stopped:  py patch_diag11.py     (backup: gameservers.py.before_diag11)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag11' in raw:
    print('already applied'); sys.exit(0)
old = 'CharacterAutoLoads = false end) -- diag9: no automatic LoadCharacter'
new = 'CharacterAutoLoads = true end) -- diag11: automatic LoadCharacter back on'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
p.with_name('gameservers.py.before_diag11').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, new).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag11')