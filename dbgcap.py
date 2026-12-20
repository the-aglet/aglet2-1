"""Captures Windows OutputDebugString output (what DebugView shows) from Roblox/RCC processes.
Usage:  1) py dbgcap.py          (leave this window open)
        2) start start-windows.bat and join as usual
        3) after the player is kicked press Ctrl+C here; everything is saved to dbgcap.txt
Only lines from processes whose exe name contains 'rcc' or 'roblox' are kept.
Do not run together with DebugView."""
import ctypes, sys, time
from ctypes import wintypes

if sys.platform != 'win32':
    sys.exit('Windows only.')
k = ctypes.windll.kernel32
k.CreateEventW.restype = wintypes.HANDLE
k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
k.CreateFileMappingW.restype = wintypes.HANDLE
k.CreateFileMappingW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR]
k.MapViewOfFile.restype = ctypes.c_void_p
k.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
k.OpenProcess.restype = wintypes.HANDLE
k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k.SetEvent.argtypes = [wintypes.HANDLE]
k.CloseHandle.argtypes = [wintypes.HANDLE]

def open_all(prefix):
    ready = k.CreateEventW(None, False, False, prefix + 'DBWIN_BUFFER_READY')
    data = k.CreateEventW(None, False, False, prefix + 'DBWIN_DATA_READY')
    mapping = k.CreateFileMappingW(wintypes.HANDLE(-1), None, 0x04, 0, 4096, prefix + 'DBWIN_BUFFER')
    if not (ready and data and mapping):
        return None
    if ctypes.get_last_error() == 183 or k.GetLastError() == 183:      # ERROR_ALREADY_EXISTS: another debugger is attached
        print('Warning: another debug listener (DebugView?) already exists; close it.')
    view = k.MapViewOfFile(mapping, 0x04, 0, 0, 4096)
    return (ready, data, view) if view else None

res = open_all('') or open_all('Global\\')
if not res:
    sys.exit('Could not open the debug buffer. Try running this window as Administrator.')
ready, data, view = res

names = {}
def exe_of(pid):
    if pid not in names:
        h = k.OpenProcess(0x1000, False, pid)
        name = '?'
        if h:
            buf = ctypes.create_unicode_buffer(520)
            n = wintypes.DWORD(520)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                name = buf.value.rsplit('\\', 1)[-1]
            k.CloseHandle(h)
        names[pid] = name
    return names[pid]

t0 = time.time()
out = open('dbgcap.txt', 'a', encoding='utf-8')
print('Listening... join the game, then press Ctrl+C here.')
try:
    while True:
        k.SetEvent(ready)
        if k.WaitForSingleObject(data, 500) != 0:
            continue
        pid = ctypes.c_uint32.from_address(view).value
        msg = ctypes.string_at(view + 4).decode('utf-8', 'replace').rstrip()
        exe = exe_of(pid)
        if 'rcc' in exe.lower() or 'roblox' in exe.lower():
            line = '%7.3f [%s %d] %s' % (time.time() - t0, exe, pid, msg)
            print(line)
            out.write(line + '\n')
            out.flush()
except KeyboardInterrupt:
    print('\nSaved to dbgcap.txt')
