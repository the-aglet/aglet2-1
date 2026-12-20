# patch_probe.py - prepend a probe to Client\content\scripts\StarterScript.lua (a core script, which runs fine).
# After 6s it lists every script under the local player, tries to read its Source and compile it with loadstring,
# and makes a LocalScript locally to see whether it runs.   Undo: py patch_probe.py --undo
import pathlib, shutil, sys
p = pathlib.Path('Client/content/scripts/StarterScript.lua')
bak = p.with_name('StarterScript.lua.before_probe')
if '--undo' in sys.argv:
    shutil.copyfile(bak, p); print('restored'); sys.exit(0)
raw = p.read_bytes()
if b'aglet-probe' in raw:
    print('already applied'); sys.exit(0)
lua = '''spawn(function()
 wait(6)
 local function P(...) print("[aglet-probe]", ...) end
 pcall(function()
  local lp = game:GetService("Players").LocalPlayer
  P("LocalPlayer", tostring(lp))
  local function walk(o)
   for _, c in ipairs(o:GetChildren()) do
    if c:IsA("LuaSourceContainer") then
     local ok, src = pcall(function() return c.Source end)
     local dis = "?"
     pcall(function() dis = tostring(c.Disabled) end)
     P(c:GetFullName(), c.ClassName, "Disabled=" .. dis, "srcOk=" .. tostring(ok), "len=" .. tostring(ok and type(src) == "string" and #src or src))
     if ok and type(src) == "string" and #src > 0 then
      local okl, fn, err = pcall(loadstring, src)
      P("  loadstring:", tostring(okl), tostring(fn), tostring(err))
     end
    end
    walk(c)
   end
  end
  walk(lp)
  if lp.Character then walk(lp.Character) end
 end)
 pcall(function()
  local ls = Instance.new("LocalScript")
  ls.Name = "CoreMadeTest"
  ls.Source = "print('[aglet-probe] CoreMadeTest RAN')"
  ls.Parent = game:GetService("Players").LocalPlayer.PlayerGui
  P("created CoreMadeTest")
 end)
end)
'''.encode()
shutil.copyfile(p, bak)
p.write_bytes(lua + raw)
print('patched; undo with --undo')