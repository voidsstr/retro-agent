# ue1gate/sim: installed as scripts/benchmarks/v56k_bench.py in the simulation's scratch repo. The REAL
# v56k_bench ($REAL_REPO) with its Box replaced by fakebox.Box, so ue1prof.py, ue1step.py and the bench's
# own code (bench_env, launch_bat, TITLES) run unchanged against the fake agent.
import importlib.util
import os
import sys

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("_v56k_bench_real",
                                               os.environ["REAL_REPO"] + "/scripts/benchmarks/v56k_bench.py")
_real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_real)
globals().update({k: v for k, v in vars(_real).items() if not k.startswith("__")})
from fakebox import Box  # noqa: E402,F401
