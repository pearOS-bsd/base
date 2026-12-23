# Provenance

* No FreeBSD source is stored here. `build.sh` fetches https://github.com/freebsd/freebsd-src at the commit in `freebsd.conf`.
* `darwinator` (pearOS-bsd/darwinator, BSD-2-Clause and what its own PROVENANCE says) is fetched at the commit in `freebsd.conf` and built into the kernel.
* `patches/` are our changes (BSD-2-Clause). The context lines in them are FreeBSD's (BSD-2-Clause).
* The boot logo is the pear of pearOS, from `src/splash_pear.inc` of pearOS-bsd/WindowServer.
* The released tarballs are a build of FreeBSD: they carry the licences of that tree (mostly BSD; CDDL for ZFS and DTrace; see the headers in the
  source at the pinned commit), as FreeBSD's own releases do. The corresponding source is that commit plus the patches of the release tag.
