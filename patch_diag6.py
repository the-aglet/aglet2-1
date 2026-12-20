# patch_diag6.py - make the game-server script closer to a real 2017 one:
# adds ScriptContext:AddStarterScript(37801172) (server core scripts) just before scripts are enabled,
# and a script timeout. Run in the aglet2 folder:  py patch_diag6.py   (backup: gameservers.py.before_diag6)
import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
if 'diag6' in raw:
    print('already applied'); sys.exit(0)
anchor = 'pcall(function() game:GetService("ScriptContext").ScriptsDisabled = false end)'
if raw.count(anchor) != 1:
    print('Anchor not found exactly once:', raw.count(anchor)); sys.exit(1)
nl = '\r\n' if '\r\n' in raw else '\n'
lua = [
 'aglet_try("diag6 SetTimeout", function() game:GetService("ScriptContext"):SetTimeout(10) end)',
 'aglet_try("diag6 AddStarterScript", function() game:GetService("ScriptContext"):AddStarterScript(37801172) end)',
]
new = nl.join(lua) + nl + anchor
p.with_name('gameservers.py.before_diag6').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(anchor, new).encode('utf-8'))
print('patched; backup is gameservers.py.before_diag6')
