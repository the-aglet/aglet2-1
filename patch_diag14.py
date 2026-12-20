# patch_diag14.py - on PlayerAdded, create a LocalScript (print + deliberate error) in the player's PlayerGui.
# Run with server.py stopped:  py patch_diag14.py     (backup: gameservers.py.before_diag14)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag14' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = 'print("[aglet] diag9 player added, CharacterAutoLoads=" .. tostring(game:GetService("Players").CharacterAutoLoads))'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lines = [
 old,
 '  pcall(function() -- diag14',
 '   local ls = Instance.new("LocalScript")',
 '   ls.Name = "AgletLocalTest"',
 '   local ok, e = pcall(function() ls.Source = [[print("[aglet] LOCALTEST ran on client") error("[aglet] LOCALTEST deliberate error")]] end)',
 '   print("[aglet] diag14 set Source: " .. tostring(ok) .. " " .. tostring(e))',
 '   local pg = p:FindFirstChild("PlayerGui")',
 '   print("[aglet] diag14 PlayerGui=" .. tostring(pg))',
 '   if pg then ls.Parent = pg end',
 '  end)',
]
p.with_name('gameservers.py.before_diag14').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lines)).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag14')