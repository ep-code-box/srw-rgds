# lease.py <program> <args>: run it on the bottom panel (connector 74, DSI-1) through a DRM lease; the menu gives a game the top one the same way and stays on the other
import ctypes, os, sys
libc, drm = ctypes.CDLL(None, use_errno=True), ctypes.CDLL("libdrm.so.2", use_errno=True)
ui = int(os.popen("pidof banana-ui").read().split()[0])
fd = next(int(f) for f in os.listdir(f"/proc/{ui}/fd") if os.readlink(f"/proc/{ui}/fd/{f}") == "/dev/dri/card0")
master = libc.syscall(438, libc.syscall(434, ui, 0), fd, 0)
objs, lessee = (ctypes.c_uint32 * 3)(74, 71, 35), ctypes.c_uint32()
lease = drm.drmModeCreateLease(master, objs, 3, 0, ctypes.byref(lessee))
if master < 0 or lease < 0: sys.exit(f"no lease: {master} {lease} errno {ctypes.get_errno()}")
os.set_inheritable(lease, True); os.close(master)
os.environ.update(BANANA_DRM_LEASE_FD=str(lease))
os.execv(sys.argv[1], sys.argv[1:])
