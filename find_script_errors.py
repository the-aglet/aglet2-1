import pathlib, re
d = pathlib.Path('Client/RobloxPlayerBeta_patched_patched.exe').read_bytes()
pat = re.compile(rb'[\x20-\x7e]{6,200}')
want = re.compile(r'script|bytecode|signature|source|lua|load', re.I)
out = []
for m in pat.finditer(d):
    s = m.group().decode()
    if want.search(s) and re.search(r'fail|error|invalid|reject|denied|not allowed|cannot|unable|verify|trust|disabled', s, re.I):
        out.append('%08x  %s' % (m.start(), s))
pathlib.Path('script_errors.txt').write_text('\n'.join(out), encoding='utf-8')
print(len(out), 'strings written to script_errors.txt')
print('\n'.join(out[:120]))