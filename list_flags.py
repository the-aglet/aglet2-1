import pathlib, re
d = pathlib.Path('Client/RobloxPlayerBeta_patched_patched.exe').read_bytes()
pat = re.compile(rb'(?:DF|F)(?:Flag|Int|Log|String)[A-Za-z0-9_]{3,80}')
names = sorted({m.decode() for m in pat.findall(d)})
hits = [n for n in names if re.search(r'script|lua|bytecode|signature|replicat|verif|trust', n, re.I)]
pathlib.Path('flags_all.txt').write_text('\n'.join(names))
pathlib.Path('flags_script.txt').write_text('\n'.join(hits))
print(len(names), 'flag names,', len(hits), 'matching. Wrote flags_script.txt')
print('\n'.join(hits[:150]))