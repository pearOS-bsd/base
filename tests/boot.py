#!/usr/bin/env python3
"""boot.py IMAGE SPLASH_PATCH SHOTDIR: boots the test image of mkimage.sh in a private QEMU VM (UEFI), checks the serial console and that the
screen shows the pearOS logo in the middle.  The image is not modified (snapshot); the VM is gone when the script ends.  MEM=4096 by default."""
import os, re, shutil, socket, subprocess, sys, time

def logo(patch):
    t = ''.join(l[1:] for l in open(patch) if l.startswith('+'))
    w = int(re.search(r'vt_logo_width = (\d+)', t).group(1)); h = int(re.search(r'vt_logo_height = (\d+)', t).group(1))
    b = [int(x, 16) for x in re.findall(r'0x[0-9a-f]{2}', t[t.index('vt_logo_image'):])]
    return w, h, [[bool(b[y * ((w + 7) // 8) + x // 8] & (0x80 >> (x % 8))) for x in range(w)] for y in range(h)]

def ppm(path):
    d = open(path, 'rb').read()
    m = re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s', d)
    return int(m.group(1)), int(m.group(2)), d[m.end():]

def mismatch(shot, ref):
    """fraction of the pixels of the logo's box, centred on the screen, that differ from the logo"""
    sw, sh, px = ppm(shot); w, h, bits = ref
    left, top = (sw - w) // 2, (sh - h) // 2
    if left < 0 or top < 0: return 1.0
    bad = sum((px[((top + y) * sw + left + x) * 3] > 127) != bits[y][x] for y in range(h) for x in range(w))
    return bad / (w * h)

def main():
    img, patch, shots = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(shots, exist_ok=True)
    ref = logo(patch)
    code = next(p for p in ('/usr/share/OVMF/OVMF_CODE_4M.fd', '/usr/share/OVMF/OVMF_CODE.fd') if os.path.exists(p))
    vars_ = code.replace('CODE', 'VARS'); shutil.copy(vars_, os.path.join(shots, 'vars.fd'))
    serial, mon = os.path.abspath(os.path.join(shots, 'serial.log')), os.path.abspath(os.path.join(shots, 'mon'))
    accel = ['-accel', 'kvm', '-cpu', 'host'] if os.access('/dev/kvm', os.W_OK) else ['-accel', 'tcg']
    q = subprocess.Popen(['qemu-system-x86_64', *accel, '-m', os.environ.get('MEM', '4096'), '-smp', '2', '-machine', 'q35', '-vga', 'std', '-display', 'none',
        '-drive', 'if=pflash,format=raw,readonly=on,file=' + code, '-drive', 'if=pflash,format=raw,file=' + os.path.join(shots, 'vars.fd'),
        '-drive', 'if=virtio,format=raw,snapshot=on,file=' + img, '-serial', 'file:' + serial, '-monitor', 'unix:%s,server,nowait' % mon, '-nic', 'none'])
    best, t0, s = 1.0, time.time(), None
    tmp = os.path.abspath(os.path.join(shots, 'now.ppm'))
    try:
        while q.poll() is None and time.time() - t0 < float(os.environ.get('TIMEOUT', '600')):
            time.sleep(1)
            try:
                if s is None:
                    s = socket.socket(socket.AF_UNIX); s.connect(mon); s.settimeout(2)
                s.sendall(('screendump %s\n' % tmp).encode()); time.sleep(0.5)
                m = mismatch(tmp, ref)
                if m < best:
                    best = m; shutil.copy(tmp, os.path.join(shots, 'logo.ppm'))
            except (OSError, AttributeError, IndexError):
                pass
    finally:
        off = q.poll() is not None
        if not off: q.kill()
        q.wait()
    log = open(serial, errors='replace').read() if os.path.exists(serial) else ''
    print('\n'.join(l for l in log.splitlines() if 'PEAR-TEST' in l))
    checks = {
        'reached the end of rc': 'PEAR-TEST DONE' in log,
        'kernel is PEAROS': 'PEAR-TEST ident: PEAROS' in log,
        'all modules loaded': 'PEAR-TEST module' in log and 'FAILED' not in log,
        'devd and syslogd run': 'PEAR-TEST services not running: none' in log,
        'darwinator is built in and runs a Mach-O file': 'PEAR-TEST macho: hello from a Mach-O file 7' in log,
        '/boot/kernel.old is there': 'PEAR-TEST fallback: present' in log,
        'ssh-keygen works': 'PEAR-TEST ssh-keygen: ok' in log,
        'no panic': 'panic:' not in log,
        'powered off by itself': off,
        'pearOS logo on the screen (%.2f%% of its pixels differ)' % (best * 100): best < 0.02,
    }
    for name, ok in checks.items(): print('%s %s' % ('ok  ' if ok else 'FAIL', name))
    print('boot test: %d s' % (time.time() - t0))
    return 0 if all(checks.values()) else 1

sys.exit(main())
