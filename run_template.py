# run_template.py - start a game server from assets\templatePlaces\<file>.rbxl (not from the site's place file).
#   py run_template.py                 list the templates
#   py run_template.py Castle          start it (name or number), registered under place 4
#   py run_template.py Castle --place 6
# Start server.py FIRST (it closes old servers at startup), then run this, then press Play for that place id.
import shutil, sys, time, uuid
from contextlib import closing
from pathlib import Path
import gameservers as g
import rcc

ROOT = Path(__file__).resolve().parent
files = sorted((ROOT / 'assets' / 'templatePlaces').glob('*.rbxl'))
args = sys.argv[1:]
place_id = 4
if '--place' in args:
    i = args.index('--place')
    place_id = int(args[i + 1])
    del args[i:i + 2]
if not args:
    for n, f in enumerate(files, 1):
        print(n, f.name, f.stat().st_size, 'bytes')
    sys.exit('Pick one: py run_template.py <name or number> [--place N]')
q = args[0].lower()
pick = None
if q.isdigit() and 1 <= int(q) <= len(files):
    pick = files[int(q) - 1]
else:
    for f in files:
        if q in f.stem.lower():
            pick = f
            break
if not pick:
    sys.exit('No template matches %r' % args[0])

g.ensure_rcc()
dest = rcc.RCC_DIR / 'content' / 'aglet' / 'places'
dest.mkdir(parents=True, exist_ok=True)
name = 'tpl_' + ''.join(c for c in pick.stem if c.isalnum()) + '.rbxl'
shutil.copyfile(pick, dest / name)
url = 'rbxasset://aglet/places/' + name

with closing(g._db()) as con:
    place = con.execute('SELECT * FROM places WHERE id = ?', (place_id,)).fetchone()
    if not place:
        sys.exit('Place %d is not in the database.' % place_id)
    g.close_place(con, place_id)
    port = g._alloc_port(con)
    job = str(uuid.uuid4())
    now = int(time.time())
    cur = con.execute("INSERT INTO game_servers (job_id, place_id, port, status, max_players, file_version, created_at, last_active) "
                      "VALUES (?,?,?,'starting',?,?,?,?)", (job, place_id, port, place['max_players'], place['file_version'], now, now))
    con.commit()
    sid = cur.lastrowid
    print('Opening %s on UDP port %d (job %s) ...' % (pick.name, port, job))
    try:
        xml = g._open_job(job, g.lua_server(place_id, job, port, url, ''))
        res = ' '.join(rcc.values(xml)).strip()
        if res.startswith('error'):
            raise rcc.RccError(res)
    except Exception as e:
        g._close_job(job)
        con.execute("UPDATE game_servers SET status = 'failed', error = ? WHERE id = ?", (str(e)[:300], sid))
        con.commit()
        sys.exit('Failed: %s' % e)
    con.execute("UPDATE game_servers SET status = 'running', last_active = ? WHERE id = ?", (int(time.time()), sid))
    con.commit()
print('Up. Press Play for place %d on the site (or play.py --place %d). server.py keeps the server alive.' % (place_id, place_id))