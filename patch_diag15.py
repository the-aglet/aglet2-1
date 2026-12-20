# patch_diag15.py - after startup, create a server Script (print) in Workspace and one in ServerScriptService.
# Run with server.py stopped:  py patch_diag15.py     (backup: gameservers.py.before_diag15)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag15' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = 'pcall(function() game:GetService("ScriptContext").ScriptsDisabled = false end)\nreturn "ready"'.replace('\n', nl)
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lua = [
 'pcall(function() game:GetService("ScriptContext").ScriptsDisabled = false end)',
 'pcall(function() -- diag15',
 ' for _, parentName in ipairs({"Workspace", "ServerScriptService"}) do',
 '  local s = Instance.new("Script")',
 '  s.Name = "AgletServerTest"',
 '  local ok, e = pcall(function() s.Source = "print(\'[aglet] SERVERTEST ran in " .. parentName .. "\')" end)',
 '  print("[aglet] diag15 set Source in " .. parentName .. ": " .. tostring(ok) .. " " .. tostring(e))',
 '  s.Parent = game:GetService(parentName)',
 ' end',
 'end)',
 'return "ready"',
]
p.with_name('gameservers.py.before_diag15').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lua)).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag15')