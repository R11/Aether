"""The boot files a lockstep layout carries: lib/'s old ones (--lib), or with --own-boot ours and no lib/ at all: our
loader in `0`, an empty slot for the switchboard image, and finish() leaves mkdisc.py own_tree's tree (AETHER/SB.BIN,
AETHER.DSC, no old records) on the written Track 01."""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
import mkdisc  # noqa: E402

OLD = ("LOADER.BIN", "FLD_KNL.BIN", "XBLIBUS.BIN", "XBAND.BIN", "DRAMDB.BIN", "XBAND.DAT", "GAMEINFO.BIN", "XBMAP.BIN")
SB_SLOT = 160 * mkdisc.USER     # the image's extent: switchboard and payload, then COVER.BIN (mkdisc.py cover_at)
LOADER = HERE.parent.parent / "sb" / "build" / "loader.bin"


def args(ap, lib, required=False):
    """--lib, --own-boot and --loader on a patch step's parser."""
    ap.add_argument("--lib", default=None if required else str(lib),       # required unless --own-boot (blobs)
                    help="Sega's H2H library directory (LOADER.BIN, FLD_KNL.BIN, ...); not read with --own-boot")
    ap.add_argument("--own-boot", action="store_true", help="our loader and no lib/ files: the tree mkdisc.py "
                    "--own-boot leaves, AETHER.DSC written here")
    ap.add_argument("--loader", default=str(LOADER), help="--own-boot: our loader (sb/build/loader.bin)")


def blobs(a, lib_md5, error=SystemExit):
    """{name: bytes} for OLD's names: lib/'s files (checked against lib_md5), or with --own-boot our loader, an empty
    image slot, zeroed map and game info for the step to fill, and a zero byte for the rest."""
    if getattr(a, "own_boot", False):
        out = {n: bytes(1) for n in OLD}            # a sector each until own_tree drops them
        out.update({"LOADER.BIN": Path(a.loader).read_bytes(), "XBAND.BIN": bytes(SB_SLOT), "GAMEINFO.BIN": bytes(288),
                    "XBMAP.BIN": bytes(68)})
        return out
    if not a.lib:
        raise error("--lib DIR (Sega's XBAND files) or --own-boot")
    lib, out = Path(a.lib), {}
    for f in OLD:
        if not (lib / f).is_file():
            raise error("missing %s: Sega's XBAND files go in %s (--lib DIR)" % (lib / f, lib))
        out[f] = (lib / f).read_bytes()
        if f in lib_md5 and hashlib.md5(out[f]).hexdigest() != lib_md5[f]:
            raise error("%s is not the XBAND %s this was tested with" % (lib / f, f))
    return out


def finish(a, track01, keep=False):
    """--own-boot (not --plain): mkdisc.own_tree on the written Track 01, in place."""
    if not getattr(a, "own_boot", False) or getattr(a, "plain", False):
        return
    t = mkdisc.Track(track01)
    desc, _, old = mkdisc.disc_desc(t, mkdisc.root_of(t))
    mkdisc.own_tree(t, desc, old, keep)
    Path(track01).write_bytes(t.data)
