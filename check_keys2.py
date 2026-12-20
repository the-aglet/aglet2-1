import pathlib, re
from patch_client import ORIG_RBXSIG2
for f in ['Client/RobloxPlayerBeta.exe', 'Client/RobloxPlayerBeta_patched_patched.exe',
          'RCCService/RCC2017/RCCService.exe']:
    p = pathlib.Path(f)
    if not p.is_file():
        print(f, 'MISSING'); continue
    d = p.read_bytes()
    keys = set(re.findall(rb'BgIAAACkAABSU0ExAAgAAAEAAQ[A-Za-z0-9+/=]{300,}', d))
    print(f, '| original rbxsig2:', d.count(ORIG_RBXSIG2), '| distinct 2048-bit keys:', len(keys))
    for k in keys:
        print('    key ends ...', k[-16:].decode())