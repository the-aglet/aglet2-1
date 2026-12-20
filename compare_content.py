import pathlib, hashlib
c = pathlib.Path('Client/content')
r = pathlib.Path('RCCService/RCC2017/content')
def h(p): return hashlib.md5(p.read_bytes()).hexdigest()
same = diff = 0
for sub in ('scripts', 'fonts'):
    for p in sorted((r / sub).rglob('*')):
        if not p.is_file():
            continue
        q = c / p.relative_to(r)
        if not q.is_file():
            print('ONLY IN RCC :', p.relative_to(r))
        elif h(p) != h(q):
            print('DIFFERENT   :', p.relative_to(r), p.stat().st_size, q.stat().st_size)
            diff += 1
        else:
            same += 1
print('identical:', same, '| different:', diff)