"""Extra game-server diagnostics: who/what removes the player, and which scripts exist in the place.
Run in the aglet2 folder:  py patch_diag3.py     (backup: gameservers.py.before_diag3)
Needs patch_diag.py applied (you did that).
"""
import shutil, sys
from pathlib import Path

f = Path(__file__).resolve().parent / 'gameservers.py'
src = f.read_text('utf-8')
if '[aglet] diag3' in src:
    sys.exit('Already applied.')
ANCHOR = 'local ok2, err2 = pcall(function() ns:Start('
if src.count(ANCHOR) != 1:
    sys.exit('Anchor not found exactly once - is patch_diag.py applied / is this the latest gameservers.py?')

LUA = '''pcall(function()
 local P = game:GetService("Players")
 print("[aglet] diag3 CharacterAutoLoads=" .. tostring(P.CharacterAutoLoads))
 P.PlayerAdded:connect(function(p)
  print("[aglet] diag3 added " .. p.Name .. " userId=" .. tostring(p.UserId) .. " parent=" .. tostring(p.Parent))
  p.AncestryChanged:connect(function(c, par) print("[aglet] diag3 ancestry changed, new parent=" .. tostring(par)) print(debug.traceback()) end)
  p.Changed:connect(function(prop) print("[aglet] diag3 player property changed: " .. tostring(prop)) end)
  p.CharacterAdded:connect(function(ch) print("[aglet] diag3 character added") end)
 end)
 P.PlayerRemoving:connect(function(p) print("[aglet] diag3 removing " .. p.Name) print(debug.traceback()) end)
 local function walk(o, depth)
  if depth > 6 then return end
  for _, c in ipairs(o:GetChildren()) do
   if c:IsA("LuaSourceContainer") then print("[aglet] diag3 script: " .. c:GetFullName() .. " (" .. c.ClassName .. ")") end
   walk(c, depth + 1)
  end
 end
 for _, name in ipairs({"Workspace", "ServerScriptService", "ServerStorage", "Lighting", "ReplicatedStorage", "StarterPack", "StarterGui", "StarterPlayer"}) do
  local ok, svc = pcall(function() return game:GetService(name) end)
  if ok and svc then walk(svc, 0) end
 end
 print("[aglet] diag3 setup done")
end)
'''
shutil.copy2(f, f.with_name('gameservers.py.before_diag3'))
f.write_text(src.replace(ANCHOR, LUA + ANCHOR, 1), 'utf-8')
print('patched. Restart start-windows.bat fully (Caddy running), join, paste RCC window text.')
