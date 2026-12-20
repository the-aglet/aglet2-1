"""Fixes the Lua syntax error introduced by patch_diag3.py. Run in the aglet2 folder: py patch_diag3_fix.py"""
import shutil, sys
from pathlib import Path
f = Path(__file__).resolve().parent / 'gameservers.py'
src = f.read_text('utf-8')
OLD = 'for _, name in ipairs({"Workspace", "ServerScriptService", "ServerStorage", "Lighting", "ReplicatedStorage", "StarterPack", "StarterGui", "StarterPlayer"}) do'
NEW = 'for name in string.gmatch("Workspace ServerScriptService ServerStorage Lighting ReplicatedStorage StarterPack StarterGui StarterPlayer", "%S+") do'
if OLD not in src:
    sys.exit('Line not found (already fixed, or patch_diag3.py not applied).')
shutil.copy2(f, f.with_name('gameservers.py.before_diag3fix'))
f.write_text(src.replace(OLD, NEW, 1), 'utf-8')
print('fixed. Restart start-windows.bat fully and join again.')
