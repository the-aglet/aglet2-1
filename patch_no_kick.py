# patch_rcc_nokick.py - DIAGNOSTIC for the game RCC that drops every player right after "InstallRemotePlayer - LoadCharacter".
# RCCService.exe has one kick routine (it logs ServerLuaKick / LocalLuaKick and removes the replicator). This turns it into
# "ret 8" (3 bytes) so kicks do nothing. If the player now STAYS connected, that routine was dropping you.
# It also disables Player:Kick() and every anti-cheat kick, so use it only for testing on your own machine.
#
# Close server.py and every RCC console window first (a running RCCService.exe is locked), then:
#     py patch_rcc_nokick.py            patch   (backup: RCCService.exe.bak_nokick)
#     py patch_rcc_nokick.py --undo     restore the backup
# Optional: py patch_rcc_nokick.py "C:\path\to\RCCService.exe"
import shutil, sys
from pathlib import Path

SIG = bytes.fromhex('558BEC6AFF68EED0EE00')       # prologue of the kick routine (function at 0xBCBA50 in this build)
PATCH = bytes.fromhex('C20800')                     # ret 8
args = [a for a in sys.argv[1:] if not a.startswith('--')]
exe = Path(args[0]) if args else Path(__file__).resolve().parent / 'RCCService' / 'RCC2017' / 'RCCService.exe'
bak = exe.with_name(exe.name + '.bak_nokick')
if not exe.is_file():
    sys.exit('Not found: %s  (pass the path to RCCService.exe as an argument)' % exe)
if '--undo' in sys.argv:
    if not bak.is_file():
        sys.exit('No backup found: %s' % bak)
    shutil.copyfile(bak, exe)
    print('restored', exe)
    sys.exit(0)
data = bytearray(exe.read_bytes())
n = bytes(data).count(SIG)
patched_n = bytes(data).count(PATCH + SIG[len(PATCH):])
if n != 1:
    if patched_n == 1:
        print('Already patched.')
    else:
        print('Kick routine not found exactly once (found %d). This is not the same RCCService.exe build I analysed; nothing changed.' % n)
    sys.exit(1)
i = bytes(data).find(SIG)
shutil.copyfile(exe, bak)
data[i:i + len(PATCH)] = PATCH
exe.write_bytes(bytes(data))
print('patched %s at file offset 0x%X; backup is %s' % (exe.name, i, bak.name))