#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# patches/0006: FreeBSD's programs read their PAM stacks in /usr/libexec/pearos/bsd/etc/pam.d, not in /etc/pam.d (the Mac's).  On a throwaway FreeBSD
# VM, as root:      sh tests/pam-stacks.sh LIBPAM.so.6
# It replaces /usr/lib/libpam.so.6, moves /etc/pam.d, writes Mac stacks in its place and adds a user; nothing is put back.
set -e
[ -f "$1" ] || { sed -n 3,5p "$0"; exit 1; }
B=/usr/libexec/pearos/bsd/etc/pam.d
if [ ! -d $B ]; then mkdir -p $B; mv /etc/pam.d/* $B/; fi
for s in sshd su login system; do printf 'auth required pam_nosuch.so\naccount required pam_nosuch.so\n' > /etc/pam.d/$s; done
install -m 444 "$1" /usr/lib/libpam.so.6
echo pam-Pw-1 | pw useradd pamt -m -h 0 2>/dev/null || echo pam-Pw-1 | pw usermod pamt -h 0
T=$(mktemp -d)
cat > $T/p.c <<'C'
#include <security/pam_appl.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
static int conv(int n, const struct pam_message **m, struct pam_response **r, void *d) { *r = calloc(n, sizeof **r); for (int i = 0; i < n; i++) (*r)[i].resp = strdup(d); return PAM_SUCCESS; }
int main(int c, char **v) { pam_handle_t *h; struct pam_conv pc = { conv, v[3] }; int e = pam_start(v[1], v[2], &pc, &h);
	if (!e) e = pam_authenticate(h, 0); printf("%d\n", e ? 1 : 0); return 0; }
C
cc -o $T/p $T/p.c -lpam
fail=0
t() { got=$($T/p "$1" pamt "$2"); if [ "$got" = "$3" ]; then echo "ok $1 ($4)"; else echo "FAIL $1 ($4): $got"; fail=1; fi; }
for s in sshd login system; do t $s pam-Pw-1 0 "right password"; t $s wrong 1 "wrong password"; done
rm -rf $T
exit $fail
