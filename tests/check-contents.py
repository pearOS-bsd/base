#!/usr/bin/env python3
"""check-contents.py OFFICIAL.txz OURS.txz REPORT: what our tarball lacks and adds compared with FreeBSD's release tarball.
Fails when something is missing that is not on the list of things the image build deletes anyway."""
import re, subprocess, sys

REMOVABLE = [
    # FreeBSD's kernel.txz has the empty directories of its debug files
    r'usr(/lib)?$',
    r'usr/lib32(/|$)', r'libexec/ld-elf32', r'usr/libexec/ld-elf32', r'usr/bin/ldd32$', r'(var/db/etcupdate/current/)?etc/mtree/BSD\.lib32\.dist$',
    r'usr/tests(/|$)', r'usr/share/(examples|doc|man)(/|$)', r'usr/share/openssl/man(/|$)',
    r'usr/lib/clang(/|$)', r'usr/lib/debug(/|$)',
    # parts of the compiler: its libraries, and the tools that are names of llvm programs
    r'usr/lib/libprivate(clang|llvm|lldb)\.so(\.\d+)?$', r'usr/bin/(objdump|gcov|c\+\+filt)$',
    # FreeBSD updates its CA roots in patch releases; our source is newer than the release we compare with
    r'usr/share/certs/(trusted|untrusted)/', r'etc/ssl/(certs|untrusted)/',
    r'usr/bin/(clang[^/]*|lld[^/]*|ld\.lld|ld|llvm-[^/]*|lldb[^/]*|cc|c\+\+|cpp|CC)$',
]

def names(path):
    out = subprocess.run(['tar', '-tf', path], check=True, capture_output=True, text=True).stdout
    return {re.sub(r'^\./', '', l).rstrip('/') for l in out.splitlines()} - {'', '.'}

def main():
    official, ours, report = names(sys.argv[1]), names(sys.argv[2]), sys.argv[3]
    gone, new = sorted(official - ours), sorted(ours - official)
    bad = [n for n in gone if not any(re.match(p, n) for p in REMOVABLE)]
    with open(report, 'w') as f:
        f.write('official: %d entries, ours: %d entries, missing: %d, new: %d, missing but not expected: %d\n' % (len(official), len(ours), len(gone), len(new), len(bad)))
        for title, items in (('NOT EXPECTED', bad), ('NEW', new), ('MISSING', gone)):
            f.write('\n== %s\n' % title + ''.join(n + '\n' for n in items))
    print(open(report).readline().strip())
    if bad:
        print('not expected:\n' + '\n'.join(bad[:200]))
        return 1
    return 0

sys.exit(main())
