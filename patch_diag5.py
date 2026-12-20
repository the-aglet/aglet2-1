# patch_diag5.py - bisect test: turn off Players.CharacterAutoLoads in the game-server Lua.
# Run in the aglet2 folder:  py patch_diag5.py      (backup: gameservers.py.before_diag5)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag5' in raw:
    print('already applied'); sys.exit(0)
anchor = 'local ok2, err2 = pcall(function() ns:Start('
if raw.count(anchor) != 1:
    print('Anchor not found exactly once:', raw.count(anchor)); sys.exit(1)
nl = '\r\n' if '\r\n' in raw else '\n'
lua = [
 'pcall(function() game:GetService("Players").CharacterAutoLoads = false end)',
 'd4("diag5 CharacterAutoLoads now", function() return game:GetService("Players").CharacterAutoLoads end)',
 'pcall(function() game:GetService("Players").PlayerAdded:connect(function(p) print("[aglet] diag5 PlayerAdded fired, no LoadCharacter call") end) end)',
]
new = nl.join(lua) + nl + anchor
(p.with_name('gameservers.py.before_diag5')).write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(anchor, new).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag5')
