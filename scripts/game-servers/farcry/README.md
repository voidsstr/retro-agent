# farcry-server - Far Cry 1.4 dedicated, UDP 49001 (Wine in Docker)

Captured into the repo on 2026-12-24, for the same reason as
[`../descent3/README.md`](../descent3/README.md): the unit and both scripts
lived only in `~/.config/systemd/user/` and `~/farcry-server/_run/`, so they
were one host rebuild from gone.

- unit: [`../units/farcry-server.service`](../units/farcry-server.service)
  (plus the container-name guard every docker unit here now carries)
- scripts: [`run-fc-server.sh`](run-fc-server.sh) (the docker wrapper) and
  [`fc-entry.sh`](fc-entry.sh) (what runs inside: `FarCry_WinSV.exe`, driven
  by xdotool)
- container `fcsrv`
