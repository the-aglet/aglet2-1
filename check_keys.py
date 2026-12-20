import pathlib, re
ORIG = b"BgIAAACkAABSU0ExAAQAAAEAAQCjbUyx9OXTBcWEAonZOfAoT7YhMS+L21WwAZlsEjvzHXQpulpasNFhC1U6tBX6c8Qey2fiRBXHpqbh7vAC7u2niT6dMLLqY9UzII0jyxKD/EUODcQHTKpbM18FRobqLcvK0DNdIaHwypr7NRnSWk4NXhtM0v40W7/mr35PxbJ8rQ=="
for f in ['Client/RobloxPlayerBeta.exe', 'Client/RobloxPlayerBeta_patched.exe', 'Client/RobloxPlayerBeta_patched_patched.exe',
          'RCCService/RCC2017/RCCService.exe', 'RCCService/RCC2017/RCCService.exe.bak_nokick']:
    p = pathlib.Path(f)
    if not p.is_file():
        print(f, 'MISSING'); continue
    d = p.read_bytes()
    keys = set(re.findall(rb'BgIAAACkAABSU0Ex[A-Za-z0-9+/=]{150,}', d))
    print(f, '| roblox.com:', d.count(b'roblox.com'), '| aglets.com:', d.count(b'aglets.com'),
          '| original key:', d.count(ORIG), '| distinct rbxsig keys:', len(keys))
    for k in keys:
        print('    key ends ...', k[-16:].decode())