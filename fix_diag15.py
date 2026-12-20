import pathlib, sys
p = pathlib.Path(__file__).with_name('gameservers.py')
raw = p.read_bytes().decode('utf-8')
old = 'ipairs({"Workspace", "ServerScriptService"})'
new = 'ipairs({{"Workspace", "ServerScriptService"}})'
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
p.write_bytes(raw.replace(old, new).encode('utf-8'))
print('fixed')