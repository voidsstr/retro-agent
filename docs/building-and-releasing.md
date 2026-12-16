# Building and releasing the agent

The detail behind the README's *Building and contributing* section: how the
Windows agent, the Retro Chat client and the Linux agent are built, how a
version number gets into them, and how a release reaches every box. The other
builds in this repository (the drivers, the DOS programs, `retro-infer`) are
listed in the [README](../README.md) with links to their own pages.

Everything here is built on a Linux host with cross-compilers. No Windows build
machine is involved.

## What you need

| Tool | For |
|---|---|
| `i686-w64-mingw32-gcc` and `i686-w64-mingw32-windres` (mingw-w64) | the Windows agent and the chat client ([`agent/Makefile`](../agent/Makefile)) |
| a host `gcc` | the Linux agent and the native tests |
| `arm-linux-gnueabihf-gcc` | the ARMv7 build of the Linux agent (`make arm`) |
| `git`, with this repository's tags | the version number (below) |
| Python 3 and pytest | the test suite, `bash tests/run_all.sh` |

## The Windows agent

```bash
git tag -l 'v*' --sort=-v:refname | head -1    # the version this build will carry
make -C agent                                   # -> agent/retro_agent.exe
```

One statically linked console executable, built for Windows 98 SE and later
(`WINVER=0x0410`). Three things keep it loading on the oldest boxes, and each
has a test on the built binary:

- **No Pentium Pro instructions.** `-march=i586` keeps our own code free of
  CMOV, and `-D__USE_MINGW_ANSI_STDIO=0` routes `printf` to the box's own
  `msvcrt.dll` instead of mingw's stdio, which is built for i686. A genuine
  Pentium raises `STATUS_ILLEGAL_INSTRUCTION` on CMOV.
  [`test_agent_is_pentium1_safe.py`](../tests/python/test_agent_is_pentium1_safe.py)
  scans the built binary for every Pentium Pro-or-later instruction family.
- **No NT-only import.** A static import that the Windows 9x loader cannot
  resolve stops the whole process at load time, before `main()` and before any
  log line. NT-only entry points are resolved at run time instead
  ([`agent/src/ntdyn.c`](../agent/src/ntdyn.c)), and
  [`test_agent_win9x_imports.py`](../tests/python/test_agent_win9x_imports.py)
  reads the import table of the linked executable: one ordinary-looking call
  anywhere in the source recreates the import, and a source grep would not
  notice it.
- **A patched `msvcrt` import library** in `agent/lib/` leaves out
  `_strtoui64` and `_strtoi64`, which Windows 98 SE's `msvcrt.dll` does not
  export.

`agent/retro_agent.exe` is a build product and is not tracked in git.

## Version numbers

The version is the **highest `v*` git tag**, compiled into the binary as
`AGENT_VERSION`. A clone with missing tags therefore stamps an older number on
newer source.
[`test_agent_version.py`](../tests/python/test_agent_version.py) fails when the
tag-derived version is older than the newest version named in `agent/` commits;
create the missing tag rather than editing the test.

- A new command or feature is a **minor** bump, a bug fix a **patch** bump;
  **major** is kept for changes that break the protocol.
- Every build that ships gets a new version. The fleet updates by version
  number (below), so a rebuild that keeps its number reaches no machine.

## Releasing

```bash
make -C agent release              # patch bump, e.g. v1.2.3 -> v1.2.4
make -C agent release BUMP=minor   # or BUMP=major
```

`make release` bumps the highest tag, tags the commit, rebuilds and uploads
three files, in this order:

| File on the share | What it is for |
|---|---|
| `retro_agent/retro_agent_vX.Y.Z.exe` | the versioned archive, for rollback |
| `retro_agent.exe` | the **latest pointer**, which every agent's auto-update reads |
| `retro_agent.exe.ver` | the bare version string (`1.2.4`, no `v`), written last |

Set `SMB_BASE`, `SMB_LATEST` and `SMB_CREDS` in `agent/Makefile` for your own
share before the first release.

**Publishing by hand, keep the same order and write the `.ver` last.** While the
sidecar still names the old version, no box sees anything newer, so none can
fetch a binary whose version disagrees with the sidecar.

**Check what landed, not what the copy command returned:** compare the md5 of
the local build with both published copies, read the `.ver` back, and check
that the published executable contains the version string.

## How a release reaches the fleet

About 15 seconds after it starts, every agent reads its update path, the
registry value `UpdatePath` under `HKLM\Software\RetroAgent` (by default the
share's latest pointer), and the `.ver` file beside it
([`agent/src/autoupdate.c`](../agent/src/autoupdate.c)):

| The share's `.ver` names | The agent |
|---|---|
| the version it is running | does nothing |
| an **older** version | refuses: an agent never downgrades itself. To roll back, point `UpdatePath` at the archived build you want |
| a **newer** version | copies the build, swaps it in through a restart batch and relaunches. It records the version it tried, so an `.exe` and `.ver` that do not match are attempted once, not in a loop |
| nothing (no `.ver` on the share) | falls back to comparing file sizes |

**On Windows 9x a release is staged, not swapped.** A Windows 9x process can
outlive `TerminateProcess` while one of its threads sits in a blocking call,
which keeps the executable locked. So the agent copies the new build to
`retro_agent_new.exe` and keeps running, and `AGENTRUN.BAT` installs it at the
next logon: a Windows 98 box takes a new version at its next reboot.

The agent also keeps the chat client current. When the share's `retro_chat.exe`
(registry value `ChatUpdatePath`) differs in size from the installed one, it
stops the client, copies the new one in and starts it again.

## The Retro Chat client

```bash
make -C agent/tools            # -> agent/tools/retro_chat.exe
make -C agent/tools release    # tags retro-chat-vX.Y.Z, uploads the archive and the latest pointer
```

The chat client takes its version from its own `retro-chat-v*` tags.
`agent/tools/retro_chat.exe` is tracked in git. Set the same three `SMB_*`
variables in [`agent/tools/Makefile`](../agent/tools/Makefile).

## The Linux agent

```bash
make -C agent-linux          # -> agent-linux/retro_agent_linux (x86-64)
make -C agent-linux arm      # ARMv7 cross-build
```

## Host services

The chat brain, the chat daemon and the other host services are Python that
runs as `systemd --user` units on the dev host. They never ship to the boxes, so
a change to them is deployed by restarting the unit, not by publishing to the
share. Their setup is in
[`scripts/README-chat-brain.md`](../scripts/README-chat-brain.md).
