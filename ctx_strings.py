import pathlib, re
for f in ['Client/RobloxPlayerBeta_patched_patched.exe', 'RCCService/RCC2017/RCCService.exe']:
    d = pathlib.Path(f).read_bytes()
    print('=====', f)
    for key in (b'VerifyScriptHash', b'ScriptSecurityError'):
        i = d.find(key)
        print('--', key.decode(), 'at', hex(i))
        if i < 0:
            continue
        seg = d[max(0, i - 700): i + 700]
        for m in re.finditer(rb'[\x20-\x7e]{4,}', seg):
            print('   ', m.group().decode())