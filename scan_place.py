import pathlib
for p in pathlib.Path('.').rglob('*.rbxl*'):
    d = p.read_bytes()
    print(p, len(d), 'bytes | LinkedSource:', d.count(b'LinkedSource'), '| 11911558:', d.count(b'11911558'))
    i = d.find(b'11911558')
    if i >= 0:
        print('   context:', d[max(0, i-150):i+80])