"""A scratch repo root: tests/ a real copy (no .obj, no caches), every other top-level entry and
every voodoo-cleanroom/ and voodoo-cleanroom/build/ entry a symlink into this worktree, except
voodoo-cleanroom/build/retro3dfx-gl, which links to the clone given. No .git (a git command
there must not refresh the shared worktree's index)."""
import os, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
root, clone = sys.argv[1], sys.argv[2]
if os.path.exists(root):
    shutil.rmtree(root)
os.makedirs(root)
for e in os.listdir(WT):
    if e in (".git", "tests", "voodoo-cleanroom", ".pytest_cache"):
        continue
    os.symlink(os.path.join(WT, e), os.path.join(root, e))
subprocess.run(["rsync", "-a", "--exclude", ".obj", "--exclude", "__pycache__",
                "--exclude", ".pytest_cache", WT + "/tests/", root + "/tests/"], check=True)
vc = os.path.join(root, "voodoo-cleanroom")
os.makedirs(os.path.join(vc, "build"))
for e in os.listdir(WT + "/voodoo-cleanroom"):
    if e != "build":
        os.symlink(os.path.join(WT, "voodoo-cleanroom", e), os.path.join(vc, e))
for e in os.listdir(WT + "/voodoo-cleanroom/build"):
    if e != "retro3dfx-gl":
        os.symlink(os.path.join(WT, "voodoo-cleanroom/build", e), os.path.join(vc, "build", e))
os.symlink(clone, os.path.join(vc, "build", "retro3dfx-gl"))
print(root, "->", os.path.realpath(os.path.join(vc, "build", "retro3dfx-gl")))
