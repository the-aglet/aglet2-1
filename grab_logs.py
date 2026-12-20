# grab_logs.py - after a failed join, collect the newest Roblox log files (the RCC writes its network / kick
# reasons there, not in its console window) and print the lines that matter.
# Run in the project folder:  py grab_logs.py          (logs from the last 15 minutes)
#                             py grab_logs.py 60       (last 60 minutes)
# Copies the files into .\collected_logs\ and writes .\collected_logs\interesting.txt - send me that file.
import os, re, shutil, sys, time
from pathlib import Path

MINUTES = float(sys.argv[1]) if len(sys.argv) > 1 else 15
HERE = Path(__file__).resolve().parent
OUT = HERE / 'collected_logs'
PATTERN = re.compile(r'kick|disconnect|reject|securit|ticket|auth|hash|md5|replicator|remote|player.*(add|remov|connect)|'
                     r'invalid|denied|mismatch|version|banned|timeout|lost', re.I)

roots = []
for env in ('LOCALAPPDATA', 'TEMP', 'TMP'):
    v = os.environ.get(env)
    if v:
        base = Path(v)
        roots += [base / 'Roblox' / 'logs', base / 'Temp' / 'Roblox' / 'logs', base / 'Roblox']
roots += [HERE / 'RCCService' / 'RCC2017', HERE / 'Client']

since = time.time() - MINUTES * 60
found, seen = [], set()
for r in roots:
    if not r.is_dir():
        continue
    for f in r.rglob('*'):
        try:
            if f.is_file() and f.suffix.lower() in ('.txt', '.log') and f.stat().st_mtime >= since and f not in seen:
                seen.add(f)
                found.append(f)
        except OSError:
            pass

if not found:
    print('No .txt/.log files changed in the last %g minutes in:' % MINUTES)
    for r in roots:
        print('  ', r, '' if r.is_dir() else '(missing)')
    print('Run a join first, or pass a bigger number of minutes. If the folders above exist, look in them by hand.')
    sys.exit(1)

OUT.mkdir(exist_ok=True)
report = []
for f in sorted(found, key=lambda p: p.stat().st_mtime):
    dest = OUT / ('%s__%s' % (f.parent.name, f.name))
    try:
        shutil.copy2(f, dest)
    except OSError as e:
        print('could not copy', f, e)
        continue
    text = f.read_text(encoding='utf-8', errors='replace').splitlines()
    hits = [l for l in text if PATTERN.search(l)]
    report.append('=== %s  (%d lines, %d interesting)' % (f, len(text), len(hits)))
    report += hits[:400]
    report.append('')
(OUT / 'interesting.txt').write_text('\n'.join(report), encoding='utf-8')
print('\n'.join(report[:200]))
print('\nCopied %d file(s) to %s' % (len(found), OUT))
print('Send me %s' % (OUT / 'interesting.txt'))