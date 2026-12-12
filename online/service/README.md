# Aether Online helper as a service

The helper is R11's switchboard helper as Aether vendors it (`../switchboard/helper/sbhelper.py`, and its page theme
`themes/aether.json`). It runs under `aether_service.py`, which starts it at boot or log-on, starts it again if it
stops, and checks once an hour for a new `sbhelper.py`: the `helper` in Aether's switchboard pin
(`../switchboard.json` on GitHub's `main`), switchboard's helper at the pinned commit. A new helper is used only if its
SHA-256 matches the pin's, and the helper is restarted only while it is idle,
never during a call or a game (it says which in `sbhelper_status.json`). If the new helper fails to start, the
previous one (`sbhelper.py.prev`) is put back and that release is skipped. Logs: `aether_service.log` in the
install folder; the last update check is in `aether_service_status.json`, and `aether_service.py status` prints it all.
On Linux the service runs sandboxed (R11's drop-in, `aether-sbhelper.service.d/hardening.conf`): it can write only
its install folder. The installer keeps it only if the running helper shows `NoNewPrivs: 1`, else removes it and says so.

Updates follow Aether's pin. A second source, R11's helper on switchboard's `main` ahead of the pin (`run --source r11`,
or `r11` in a file `update_source` beside the service), is off unless chosen: a new file is used only when its
git blob SHA matches GitHub's for that commit, it compiles, and it says idle when started alone on spare loopback ports.

| Where | Install | Remove |
|---|---|---|
| DreamPi | `sudo bash ../dreampi/install.sh` | `sudo bash ../dreampi/uninstall.sh` |
| Linux PC | `sudo bash install.sh --netlink-dir ~/netlink/tunnel` | `sudo bash uninstall.sh` |
| Mac | `bash install.sh --netlink-dir ~/netlink/tunnel` | `bash uninstall.sh` |
| Windows | `powershell -ExecutionPolicy Bypass -File install.ps1 -NetlinkDir C:\netlink\tunnel` | `powershell -ExecutionPolicy Bypass -File uninstall.ps1` |

All of them take `--dry-run` (`-DryRun` on Windows) to show what they would do.

The Card Manager runs these same installers for you: File > Set up Aether Online (a DreamPi over SSH, or this
computer), with the dry run shown first.

Needs Python 3.5 or newer. On Windows, install it from python.org (tick "Add python.exe to PATH", or pass
`-Python C:\path\to\python.exe`); the Store's `python` shortcut is not enough. If Windows asks, allow Python on
private networks. On a Mac, `python3` comes with the Command Line Tools or Homebrew.

## One helper per household

The helper answers dial code 7926 on 127.0.0.1:20011 and waits in the matchmaker's lobby room -1, as R11's
switchboard helper does, so Aether and switchboard discs share one helper. When R11's helper is already on a DreamPi
(a `[server:7926]` route that is not ours, or `sbhelper.service`), `../dreampi/install.sh` reuses it and runs none of
ours; Aether's own additions (pings, going back to Aether after a room's game, hourly updates) then wait for R11's
helper to take them. A `[server:199469]` block of ours (Aether's number before) is pointed at the same helper, for
discs made with it. netlink.py rebuilds `netlink_config.ini` from its upstream copy when that copy is newer; on a
DreamPi, `aether-routes.path` puts our blocks back after every change to the file and at boot, and leaves every
other section as it is (`aether_service.py ensure-routes`). `aether-routes.timer` runs the same check every 15
minutes and restarts DreamPi only when it put a route back and no call is up; each check is written to
`~/aether-sbhelper/routes_status.json`.

## The PC tunnel

On a PC, the Saturn's NetLink reaches the internet through eaudunord's `netlink.py` (eaudunord/Netlink, `tunnel/`). It reads
the dial codes from `netlink_config.ini` beside it (on Linux, `/boot/netlink_config.ini` comes first when there is
one). `--netlink-dir` / `-NetlinkDir` is that folder: the installer adds this block to the file, and the uninstaller
takes it out again. `netlink.py` itself is not changed, and its own config updates keep a local `[server:...]` block.

```
[server:7926]
name = Aether Online
host = 127.0.0.1
port = 20011
handler = transparent
```

To do it by hand: `python3 aether_service.py add-dial-code <folder>/netlink_config.ini` (and `remove-dial-code`).
Restart the tunnel (`netlink.py`) after installing or removing, so it reads the file again.

## Releasing a new helper

After changing `sbhelper.py`, run `python online/service/aether_service.py manifest` and commit `RELEASE.json` with it
(the tests fail while it is stale). Helpers in the field pick it up within an hour of it reaching `main`.
