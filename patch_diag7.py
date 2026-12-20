# patch_diag7.py - give the game RCC the client MD5 settings it reads (WindowsMD5 / MacMD5 / WindowsPlayerBetaMD5)
# and switch off the Aslr memory check, by adding them to the settings the site sends to RCC.
# Run in the aglet2 folder:  py patch_diag7.py     (backup: server.py.before_diag7)
import pathlib, sys
p = pathlib.Path(__file__).with_name('server.py')
raw = p.read_bytes().decode('utf-8')
if 'diag7' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = ("    def flog_settings(self):" + nl +
       "        return dict(self.FLOG_FLAGS) if os.environ.get('AGLET_FLOG') != '0' else {}")
if raw.count(old) != 1:
    print('Anchor not found exactly once:', raw.count(old)); sys.exit(1)
new_lines = [
 "    def flog_settings(self):  # diag7",
 "        if os.environ.get('AGLET_FLOG') == '0':",
 "            return {}",
 "        d = dict(self.FLOG_FLAGS)",
 "        try:",
 "            folder = Path(os.environ.get('AGLET_CLIENT_DIR') or ROOT / 'Client')",
 "            f = folder / 'RobloxPlayerBeta_patched.exe'",
 "            h = hashlib.md5(f.read_bytes()).hexdigest() if f.is_file() else ''",
 "            if h:",
 "                for k in ('WindowsPlayerBetaMD5', 'WindowsMD5', 'MacMD5'):",
 "                    d[k] = h",
 "        except Exception:",
 "            pass",
 "        for k in ('AslrPmcPermyriad', 'AslrPmc'):",
 "            for pre in ('DFInt', 'FInt'):",
 "                d[pre + k] = '0'",
 "        return d",
]
p.with_name('server.py.before_diag7').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(new_lines)).encode('utf-8'))
print('patched; backup is server.py.before_diag7')
