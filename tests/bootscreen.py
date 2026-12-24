#!/usr/bin/env python3
"""bootscreen.py IMAGE SHOTDIR [SCENARIO ...]: boots the image of mkbootimg.sh in a private QEMU VM (UEFI) once per scenario, holds the
keys of the scenario, takes screen shots and checks the screen and the serial console.  The image is not modified (snapshot)."""
import json, os, shutil, socket, subprocess, sys, time

W_BAR, H_BAR = 234, 6

def ppm(path):
    d = open(path, 'rb').read()
    p = d.split(None, 4)
    w, h = int(p[1]), int(p[2])
    return w, h, d[len(d) - w * h * 3:]

class Screen:
    def __init__(self, path):
        self.w, self.h, self.px = ppm(path)
    def grey(self, x, y):
        return self.px[(y * self.w + x) * 3]
    def lit(self, x0, y0, x1, y1, over=24):
        return sum(self.grey(x, y) > over for y in range(y0, y1) for x in range(x0, x1))
    def bar(self):
        """(present, filled fraction) of the progress bar"""
        y = self.h * 94 // 100 - 34
        x0 = (self.w - W_BAR) // 2
        row = [self.grey(x, y) for x in range(x0 + 3, x0 + W_BAR - 3)]
        present = all(30 < v <= 230 for v in row)
        return present, sum(v > 120 for v in row) / len(row)
    def logo(self):
        """something in the middle, where a logo of 60x93 is"""
        cx, cy = self.w // 2, self.h // 2
        return self.lit(cx - 30, cy - 46, cx + 30, cy + 46, 128) > 1500
    def pear(self):
        """the logo of pearOS and not the firmware's (OVMF's TianoCore is a wide box, so it lights the columns beside the pear)"""
        cx, cy = self.w // 2, self.h // 2
        return self.logo() and self.lit(cx - 80, cy - 46, cx - 40, cy + 46) == 0 and self.lit(cx + 40, cy - 46, cx + 80, cy + 46) == 0
    def clean(self):
        """nothing but the middle column and the bar: no text"""
        return self.lit(0, 0, self.w, self.h // 4) == 0 and self.lit(0, 0, self.w // 3, self.h) == 0
    def text(self):
        return self.lit(0, 0, self.w // 3, self.h, 90) > 200

class VM:
    def __init__(self, image, d, vars_=None, bios=False, extra=()):
        os.makedirs(d, exist_ok=True)
        self.d = d
        for f in ('serial.log', 'qmp', 'serial'):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        accel = ['-accel', 'kvm', '-cpu', 'host'] if os.access('/dev/kvm', os.W_OK) else ['-accel', 'tcg']
        fw = []
        if not bios:
            code = next(p for p in ('/usr/share/OVMF/OVMF_CODE_4M.fd', '/usr/share/OVMF/OVMF_CODE.fd') if os.path.exists(p))
            v = os.path.join(d, 'vars.fd')
            shutil.copy(vars_ or code.replace('CODE', 'VARS'), v) if vars_ != v else None
            fw = ['-drive', 'if=pflash,format=raw,readonly=on,file=' + code, '-drive', 'if=pflash,format=raw,file=' + v]
        self.q = subprocess.Popen(['qemu-system-x86_64', *accel, '-m', os.environ.get('MEM', '2048'), '-smp', '2', '-machine', 'q35', '-vga', 'std',
            '-display', 'none', *fw, '-drive', 'if=virtio,format=raw,snapshot=on,file=' + image, '-device', 'qemu-xhci', '-device', 'usb-kbd',
            '-serial', 'unix:%s/serial,server=on,wait=off' % d,
            '-qmp', 'unix:%s/qmp,server=on,wait=off' % d, '-nic', 'none', *extra])
        self.sock = self._connect(os.path.join(d, 'qmp'))
        self.f = self.sock.makefile('rw')
        self.f.readline()
        self.cmd('qmp_capabilities')
        self.ser = self._connect(os.path.join(d, 'serial'))
        self.ser.setblocking(False)
        self.serial = b''
    def _connect(self, path):
        for _ in range(100):
            try:
                s = socket.socket(socket.AF_UNIX)
                s.connect(path)
                return s
            except OSError:
                time.sleep(0.05)
        raise SystemExit('no ' + path)
    def cmd(self, name, **a):
        self.f.write(json.dumps({'execute': name, 'arguments': a}) + '\n')
        self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if 'return' in r or 'error' in r:
                return r
    def keys(self, names, hold):
        self.cmd('send-key', keys=[{'type': 'qcode', 'data': k} for k in names], **{'hold-time': hold})
    def type(self, text):
        self.log()
        self.ser.sendall(text.encode())
    def log(self):
        """everything the serial line has said (kept here: the log file of QEMU repeats bytes when the socket is slow)"""
        try:
            while True:
                b = self.ser.recv(65536)
                if not b:
                    break
                self.serial += b
        except OSError:
            pass
        return self.serial.decode(errors='replace')
    def shot(self, name):
        p = os.path.abspath(os.path.join(self.d, name + '.ppm'))
        self.cmd('screendump', filename=p)
        return p
    def stop(self):
        with open(os.path.join(self.d, 'serial.log'), 'w') as f:
            f.write(self.log())
        self.q.kill()
        self.q.wait()

def run(image, d, keys=None, until='root@:~', timeout=180, bios=False, vars_=None, hold_from=0.0, hold_for=12.0):
    """boots; returns (vm, list of (time, Screen))"""
    vm = VM(image, d, bios=bios, vars_=vars_)
    shots, t0, n, sent = [], time.time(), 0, None
    while time.time() - t0 < timeout:
        t = time.time() - t0
        if keys and hold_from <= t < hold_from + hold_for and (sent is None or t - sent > 0.8):
            vm.keys(keys, 700)     # pressed again and again: the loader has about two seconds to see one
            sent = t
        try:
            s = Screen(vm.shot('s%03d' % n))
            if not shots or s.px != shots[-1][1].px:
                shots.append((t, s))
                n += 1
        except (OSError, IndexError, ValueError):
            pass
        if until in vm.log():
            break
        time.sleep(0.15)
    if until == 'root@:~' and until in vm.log():
        shell(vm, 'cat /var/run/pear-boot')     # what rc.local found in the kernel's environment
    return vm, shots

def keep(d, shots, **pick):
    for name, s in pick.items():
        if s is not None:
            with open(os.path.join(d, name + '.ppm'), 'wb') as f:
                f.write(b'P6\n%d %d\n255\n' % (s.w, s.h) + s.px)
    for f in os.listdir(d):
        if f[0] == 's' and f[1:4].isdigit():
            os.remove(os.path.join(d, f))

def line(vm):
    return next((l[l.index("PEAR-BOOT "):] for l in vm.log().splitlines() if "PEAR-BOOT " in l), "")

def booted(vm, **want):
    l = line(vm) + ' '
    return bool(l.strip()) and all(' %s=%s ' % kv in l for kv in want.items())

def boot_screens(shots):
    """the frames that are the boot screen: logo and bar"""
    return [(t, s) for t, s in shots if s.logo() and s.bar()[0]]

def scenario(name, image, d):
    checks = {}
    if name in ('normal', 'bios'):
        vm, shots = run(image, d, bios=name == 'bios')
        time.sleep(15)    # the kernel moves the bar slowly (xnu's pace: under a tenth of it a quarter of a minute)
        last = Screen(vm.shot('last'))
        if name == 'bios':
            checks['BIOS: the system starts'] = booted(vm, mute='YES')
            checks['BIOS: no progress bar asked of the kernel'] = booted(vm, start='')
        else:
            bs = boot_screens(shots)
            fills = [s.bar()[1] for _, s in bs]
            checks['muted, no key settings'] = booted(vm, mute='YES', verbose='', safe='')
            checks['logo and bar'] = bool(bs)
            checks['no text on any boot screen'] = all(s.clean() for _, s in bs)
            checks['bar only grows (%.2f..%.2f, %d frames)' % (min(fills, default=0), max(fills, default=0), len(fills))] = \
                len(set(fills)) > 2 and all(b >= a - 0.02 for a, b in zip(fills, fills[1:]))
            checks['kernel goes on past the loader part'] = last.logo() and last.bar()[0] and last.bar()[1] > 0.26
            # from the first frame of our logo: the firmware may show its own logo and then black before the loader draws
            first = next((i for i, (_, s) in enumerate(shots) if s.pear()), None)
            checks['no black or text frame after the logo'] = first is not None and all(s.pear() for _, s in shots[first:])
            keep(d, shots, early=bs[0][1] if bs else None, loading=bs[len(bs) // 2][1] if bs else None, kernel=last)
    else:
        keys = {'verbose': ['meta_l', 'v'], 'safe': ['shift'], 'single': ['meta_l', 's'], 'recovery': ['meta_l', 'r'], 'rescue': ['esc']}[name]
        until = {'single': 'or RETURN for /bin/sh', 'rescue': 'Boot Multi user'}.get(name, 'root@:~')
        vm, shots = run(image, d, keys=keys, until=until, timeout=90 if name == 'rescue' else 180, hold_for=12.0)
        time.sleep(3 if name != 'rescue' else 0.5)
        last = Screen(vm.shot('last'))
        if name == 'verbose':
            checks['Cmd-V: verbose, not muted'] = booted(vm, mute='NO', verbose='YES')
            checks['Cmd-V: text on the screen'] = any(s.text() for _, s in shots)
        elif name == 'safe':
            checks['Shift: safe mode, still muted'] = booted(vm, safe='1', mute='YES')
            checks['Shift: logo and bar'] = bool(boot_screens(shots))
        elif name == 'single':
            checks['Cmd-S: single user'] = until in vm.log()
            checks['Cmd-S: text on the screen'] = last.text()
        elif name == 'recovery':
            checks['Cmd-R: recovery asked'] = booted(vm, rescue='force')
        else:
            checks['Esc: the loader menu'] = any(s.text() for _, s in shots) and not booted(vm)
        keep(d, shots, screen=last)
    vm.stop()
    return checks, vm

APPLE = '7c436110-ab2a-4bbb-a880-fe41995c9f82'
IAS = '4d1ede05-38c7-4a6a-9cc6-4bcca8b38c14'
PHASES = ''.join('<dict><key>InstallPhase</key><string>%s</string><key>InstallPhasePercentageKey</key><integer>%d</integer></dict>' % p
    for p in (('one', 40), ('two', 40), ('three', 20)))
# NVRAM variables that the system writes before it reboots
NVRAM = {
    'bootargs': [(APPLE, 'boot-args', '-v pear.argtest=7')],
    'update': [(IAS, 'IASCurrentInstallPhase', 'two'), (IAS, 'IASInstallPhaseList', '<array>%s</array>' % PHASES)],
    'nokernel': [(APPLE, 'boot-args', 'kernel=nokernel')],
    'noroot': [(APPLE, 'boot-args', 'vfs.root.mountfrom=ufs:/dev/nodisk')],
    'globe': [(APPLE, 'boot-args', 'pear.screen=globe')],
    'globe-warning': [(APPLE, 'boot-args', 'pear.screen=globe-warning')],
}

def globe(s, warning):
    cx, cy = s.w // 2, s.h // 2
    gy = cy - 20    # the globe's middle: 80 of 200 points of its picture
    return s.lit(cx - 70, gy - 70, cx + 70, gy + 70, 100) > 800 and (s.lit(cx + 15, gy + 30, cx + 80, gy + 75, 170) > 500) == warning \
        and s.lit(cx - 60, cy + 70, cx + 60, cy + 90, 80) > 80 and s.lit(0, 0, s.w, s.h // 5) == 0

def sign(s):
    """the prohibitory sign with the address under it"""
    cx, cy = s.w // 2, s.h // 2
    ring = all(100 < s.grey(cx + dx, cy + dy) < 200 for dx, dy in ((-42, 0), (42, 0), (0, -42), (0, 42), (0, 0), (-20, -20), (20, 20)))
    return ring and s.grey(cx + 20, cy - 20) < 24 and s.clean() and s.lit(cx - 60, cy + 66, cx + 60, cy + 90, 80) > 80

def shell(vm, command, since=0):
    """runs a command in the shell of the serial line and waits for it"""
    for _ in range(600):
        if 'root@:~' in vm.log()[since:]:
            break
        time.sleep(0.2)
    time.sleep(1)
    mark = len(vm.log())
    vm.type(command + " && echo DO''NE\n")
    for _ in range(100):
        time.sleep(0.2)
        if 'DONE' in vm.log()[mark:]:
            return True
    return False

def install(image, d):
    """the install / software update screen, driven by sysctl"""
    vm, _ = run(image, d)
    checks = {}
    for name, value, fill in (('estimating', '50', 0.05), ('nine-minutes', '350 540', 0.35), ('a-minute', '900 70', 0.90)):
        ok = shell(vm, "sysctl kern.vt.pear_install='%s'" % value)
        time.sleep(1)
        s = Screen(vm.shot(name))
        y = s.h * 94 // 100 - 34 + 33 - 8    # the line of text: its baseline is 33 points under the bar's middle
        checks['%s: logo, bar at %.2f, one line of text, nothing else' % (name, fill)] = (ok and s.logo() and s.bar()[0]
            and abs(s.bar()[1] - fill) < 0.04 and s.lit(s.w // 2 - 120, y - 6, s.w // 2 + 120, y + 8, 100) > 100
            and s.lit(0, 0, s.w, s.h // 4) == 0 and s.lit(0, 0, s.w // 4, s.h) == 0)
    return checks, vm

def dialog(s):
    """the dialog after a panic: the grey power symbol and six lines of text"""
    cx, cy = s.w // 2, s.h // 2
    lines = sum(s.lit(cx - 200, cy + (i * 30 - 75) - 9, cx + 200, cy + (i * 30 - 75) + 9, 150) > 150 for i in range(6))
    return lines == 6 and 40 < s.grey(cx - 160, cy) < 80

def panic(image, d):
    """a real panic, the reboot, the dialog, which goes by itself (and by a key), then a normal start"""
    checks = {}
    vm, _ = run(image, d)
    for how in ('timeout', 'key'):
        shell(vm, 'true')
        mark = len(vm.log())
        vm.type('sysctl debug.kdb.panic=1\n')
        seen, t0, shot = None, time.time(), None
        while time.time() - t0 < 240:
            try:
                s = Screen(vm.shot('now'))
                if dialog(s) and seen is None:
                    seen, shot = time.time(), s
                elif seen is not None and not dialog(s):
                    break
                # the loader forgets what was typed before the dialog: press until it goes
                if how == 'key' and seen is not None and time.time() - seen > 0.5:
                    vm.keys(['spc'], 200)
            except (OSError, IndexError, ValueError):
                pass
            time.sleep(0.2)
        gone = time.time() - seen if seen else 0
        while time.time() - t0 < 240 and 'root@:~' not in vm.log()[mark:]:
            time.sleep(0.5)
        checks['panic: the dialog on the next start'] = shot is not None
        if how == 'timeout':
            checks['panic: it goes by itself after ten seconds (%.1f s)' % gone] = 7 < gone < 14
            keep(d, [], dialog=shot)
        else:
            checks['panic: a key ends it (%.1f s)' % gone] = 0 < gone < 6
        checks['panic (%s): the system starts again' % how] = 'root@:~' in vm.log()[mark:]
    return checks, vm

def nvram(name, image, d):
    """boots, writes NVRAM, reboots and looks at the second boot"""
    vm, _ = run(image, d)
    for guid, var, value in NVRAM[name]:
        # efivar(8) reads the value from standard input (its -f is not implemented for writing); in pieces, as a long line
        # does not survive the terminal
        shell(vm, "rm -f /tmp/v")
        for j in range(0, len(value), 40):
            shell(vm, "printf '%%s' '%s' >> /tmp/v" % value[j:j + 40])
        vm.type("efivar -w -n %s-%s < /tmp/v && echo WRI''TTEN\n" % (guid, var))
        for _ in range(100):
            time.sleep(0.2)
            if 'WRITTEN' in vm.log():
                break
    mark = len(vm.log())
    written = 'WRITTEN' in vm.log()
    vm.type('shutdown -r now\n')
    for _ in range(300):      # only what is printed after the machine began to go down counts
        time.sleep(0.2)
        if 'Shutdown NOW' in vm.log():
            break
    mark = len(vm.log())
    shots, t0 = [], time.time()
    fails = name in ('nokernel', 'noroot')
    mode = name.startswith('globe')
    while time.time() - t0 < 240:
        vm.log()        # an unread serial line stops the guest
        try:
            s = Screen(vm.shot('now'))
            shots.append((time.time() - t0, s))
            del shots[:-200]
        except (OSError, IndexError, ValueError):
            pass
        if fails and shots and sign(shots[-1][1]):
            break
        if mode and shots and globe(shots[-1][1], name == 'globe-warning'):
            break
        if not fails and not mode and 'root@:~' in vm.log()[mark:]:
            break
        time.sleep(0.2)
    if not fails and not mode:
        shell(vm, 'cat /var/run/pear-boot', mark)
    after = vm.log()[mark:]
    second = next((l[l.index('PEAR-BOOT '):] for l in after.splitlines() if 'PEAR-BOOT ' in l), '') + ' '
    last = shots[-1][1]
    checks = {'NVRAM written from the system': written}
    if name == 'bootargs':
        checks['boot-args -v: verbose'] = ' verbose=YES ' in second and ' mute=NO ' in second
        checks['boot-args name=value reaches the kernel'] = ' debugtest=7 ' in second
        checks['boot-args kept whole'] = 'args=-v pear.argtest=7' in second
    elif name == 'update':
        checks['update phase: the bar starts at its window (start=614)'] = ' start=614 ' in second
    elif mode:
        checks['%s screen with the address' % name] = globe(last, name == 'globe-warning')
    else:
        checks['prohibitory sign'] = sign(last)
        time.sleep(1)
        vm.keys(['spc'], 200)
        time.sleep(3)
        key = Screen(vm.shot('key'))
        checks['a key leads to the text'] = not sign(key) and key.lit(0, 0, key.w, key.h) > 200
    keep(d, shots, screen=last)
    os.remove(os.path.join(d, 'now.ppm'))
    return checks, vm

def main():
    image, out, names = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3:]
    names = names or ['normal', 'verbose', 'safe', 'single', 'recovery', 'rescue', 'bios', 'install', 'panic', *NVRAM]
    bad = 0
    for name in names:
        if name in ('install', 'panic'):
            checks, vm = (install if name == 'install' else panic)(image, os.path.join(out, name))
        else:
            checks, vm = (nvram if name in NVRAM else scenario)(name, image, os.path.join(out, name))
        if name in NVRAM or name in ('install', 'panic'):
            vm.stop()
        print('== %s: %s' % (name, line(vm)))
        for what, ok in checks.items():
            print('%s %s' % ('ok  ' if ok else 'FAIL', what))
            bad += not ok
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main())
