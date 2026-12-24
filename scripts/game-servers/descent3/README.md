# descent3-server - Descent 3 dedicated, UDP 2092 (Wine in Docker)

Captured into the repo on 2026-12-24. **It had existed only on this host**:
no unit file, no run script and no install script were under version control,
so a host rebuild would have lost it silently - the `host-duties.py` check
would have reported it `absent`, which reads as "never installed here" rather
than as a fault.

- unit: [`../units/descent3-server.service`](../units/descent3-server.service)
  (copied from `~/.config/systemd/user/`, then given the container-name guard
  every docker unit here now carries - see the comment in the unit)
- run script: [`run-d3-server.sh`](run-d3-server.sh), the copy that runs is
  `~/descent3-server/_run/run-d3-server.sh`
- container `d3srv`, `main.exe -dedicated Dedicated.cfg` under Wine
- config: `~/descent3-server/Dedicated.cfg`

The game tree itself (`~/descent3-server/`) is NOT in the repo - it is the
staged `Descent3` library title plus its config, like every other Wine server
here.
