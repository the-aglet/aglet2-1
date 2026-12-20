# patch_diag9.py - the RCC log shows the server drops the player the moment it runs "InstallRemotePlayer - LoadCharacter".
# This stops RCC from loading the character automatically and prints what happens to the player afterwards, so we learn
# whether LoadCharacter is what kicks the player.
# Run in the project folder:  py patch_diag9.py     (backup: gameservers.py.before_diag9)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag9' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = 'pcall(function() game:GetService("Players").CharacterAutoLoads = true end)'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lines = [
 'pcall(function() game:GetService("Players").CharacterAutoLoads = false end) -- diag9: no automatic LoadCharacter',
 'pcall(function()',
 ' game:GetService("Players").PlayerAdded:connect(function(p)',
 '  print("[aglet] diag9 player added, CharacterAutoLoads=" .. tostring(game:GetService("Players").CharacterAutoLoads))',
 '  pcall(function() spawn(function()',
 '   wait(2)',
 '   print("[aglet] diag9 2s later: parent=" .. tostring(p.Parent) .. " players=" .. tostring(#game:GetService("Players"):GetPlayers()))',
 '  end) end)',
 ' end)',
 'end)',
]
p.with_name('gameservers.py.before_diag9').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lines)).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag9')