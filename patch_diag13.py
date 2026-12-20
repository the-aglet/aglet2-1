# patch_diag13.py - 2s after a player joins, print every script under PlayerScripts and the character (class, Disabled, source length).
# Run with server.py stopped:  py patch_diag13.py    (backup: gameservers.py.before_diag13)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag13' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = '   wait(2)'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lua = '''   wait(2)
   local function probe(o, d)
    for _, c in ipairs(o:GetChildren()) do
     local info = c.ClassName
     if c:IsA("LuaSourceContainer") then
      local ok, s = pcall(function() return #c.Source end)
      info = info .. " Disabled=" .. tostring(c.Disabled) .. " src=" .. tostring(ok and s or "unreadable")
     end
     print("[aglet] diag13 " .. c:GetFullName() .. " " .. info)
     if d < 3 then probe(c, d + 1) end
    end
   end
   pcall(function() probe(p:WaitForChild("PlayerScripts"), 0) end)
   pcall(function() if p.Character then probe(p.Character, 0) end end)
   print("[aglet] diag13 done")'''.replace('\n', nl)
p.with_name('gameservers.py.before_diag13').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, lua).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag13')