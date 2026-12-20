import pathlib, re
d = pathlib.Path('Client/RobloxPlayerBeta_patched_patched.exe').read_bytes()
out = []
for m in re.finditer(rb'[\x20-\x7e]{5,200}', d):
    s = m.group().decode()
    if re.search(r'hash=|guid|remotesource|linkedsource|scripthash|/asset|asset/\?|GetScript|defaultscript|%s/.*%s', s, re.I) and not s.startswith('PlaceFilter_'):
        out.append('%08x  %s' % (m.start(), s))
pathlib.Path('remote_source.txt').write_text('\n'.join(out), encoding='utf-8')
print(len(out), 'strings')
print('\n'.join(out[:150]))