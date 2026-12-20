# patch_probe2.py - put a probe at the very top of Client\content\scripts\CoreScripts\Topbar.lua (a core script that is known to run).
# It shows a red box on screen with its findings, and prints the same lines.   Undo: py patch_probe2.py --undo
import pathlib, shutil, sys
p = pathlib.Path('Client/content/scripts/CoreScripts/Topbar.lua')
bak = p.with_name('Topbar.lua.before_probe')
if '--undo' in sys.argv:
    shutil.copyfile(bak, p); print('restored'); sys.exit(0)
if not p.is_file():
    sys.exit('Not found: %s' % p)
raw = p.read_bytes()
if b'aglet-probe' in raw:
    print('already applied'); sys.exit(0)
lua = b'''-- aglet-probe
local APL = {}
local APG, APT
pcall(function()
 APG = Instance.new("ScreenGui") APG.Name = "AgletProbe"
 APT = Instance.new("TextLabel")
 APT.Size = UDim2.new(0, 700, 0, 300) APT.Position = UDim2.new(0, 10, 0, 80)
 APT.BackgroundColor3 = Color3.new(0.6, 0, 0) APT.BackgroundTransparency = 0.2
 APT.TextColor3 = Color3.new(1, 1, 1) APT.TextWrapped = true
 APT.TextXAlignment = Enum.TextXAlignment.Left APT.TextYAlignment = Enum.TextYAlignment.Top
 APT.FontSize = Enum.FontSize.Size12 APT.Text = "aglet-probe: loaded" APT.Parent = APG
 APG.Parent = game:GetService("CoreGui")
end)
local function AP(...)
 local t = {}
 for i = 1, select("#", ...) do t[#t + 1] = tostring((select(i, ...))) end
 local s = table.concat(t, " ")
 print("[aglet-probe] " .. s)
 APL[#APL + 1] = s
 if #APL > 18 then table.remove(APL, 1) end
 pcall(function() APT.Text = table.concat(APL, "\\n") end)
end
spawn(function()
 wait(4)
 AP("running")
 local ok0, lp = pcall(function() return game:GetService("Players").LocalPlayer end)
 AP("LocalPlayer", ok0, lp)
 pcall(function()
  local function walk(o)
   for _, c in ipairs(o:GetChildren()) do
    if c:IsA("LuaSourceContainer") then
     local ok, src = pcall(function() return c.Source end)
     local dis = "?"
     pcall(function() dis = tostring(c.Disabled) end)
     AP(c.Name, c.ClassName, "Disabled=" .. dis, "srcOk=" .. tostring(ok), "len=" .. tostring((ok and type(src) == "string") and #src or src))
     if ok and type(src) == "string" and #src > 0 then
      local fn, err = loadstring(src)
      AP("  loadstring:", fn and "compiled" or "FAILED", err)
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
  ls.Source = "game:GetService('CoreGui').AgletProbe.TextLabel.Text = game:GetService('CoreGui').AgletProbe.TextLabel.Text .. '\\\\nCoreMadeTest RAN'"
  ls.Parent = lp.PlayerGui
  AP("created CoreMadeTest")
 end)
end)
'''
shutil.copyfile(p, bak)
p.write_bytes(lua + raw)
print('patched; undo with --undo')