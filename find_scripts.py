import pathlib
roots = [pathlib.Path('Client'), pathlib.Path('RCCService')]
names = (b'ControlScript', b'CameraScript', b'ChatScript', b'BubbleChat')
for r in roots:
    for p in r.rglob('*'):
        if not p.is_file():
            continue
        n = p.name.lower()
        if any(k.decode().lower() in n for k in names):
            print('FILE NAME:', p, p.stat().st_size)
        if p.stat().st_size > 30_000_000:
            continue
        try:
            d = p.read_bytes()
        except OSError:
            continue
        if b'11911558' in d:
            i = d.find(b'11911558')
            print('ID FOUND:', p, d[max(0, i-100):i+60])
        elif p.suffix.lower() in ('.lua', '.rbxm', '.rbxmx', '.txt', '.xml') and any(k in d for k in names):
            print('MENTIONS SCRIPT:', p)