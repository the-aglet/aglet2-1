# patch_diag10.py - long shot: send RCC every flag variant of the anti-cheat / challenge settings found in RCCService.exe
# (NewChallenges, ChallengeActions, AacReportPerMyriad, DisconnectReportPermyriad, AslrPmcPermyriad), switched off.
# Names or types this build does not know are ignored by RCC.
# Run in the project folder with server.py stopped:  py patch_diag10.py     (backup: server.py.before_diag10)
import pathlib, sys
p = pathlib.Path(__file__).with_name('server.py')
raw = p.read_bytes().decode('utf-8')
if 'diag10' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = "        d['FFlagDebugLocalRccServerConnection'] = 'True'"
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
lines = [
 "        # diag10: anti-cheat / challenge settings off",
 "        for n in ('NewChallenges', 'ChallengeActions', 'AacReportPerMyriad', 'DisconnectReportPermyriad', 'AslrPmcPermyriad'):",
 "            for pre, val in (('DFFlag', 'False'), ('FFlag', 'False'), ('DFInt', '0'), ('FInt', '0'), ('DFString', ''), ('FString', '')):",
 "                d[pre + n] = val",
 old,
]
p.with_name('server.py.before_diag10').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lines)).encode('utf-8'))
print('patched; backup is server.py.before_diag10')