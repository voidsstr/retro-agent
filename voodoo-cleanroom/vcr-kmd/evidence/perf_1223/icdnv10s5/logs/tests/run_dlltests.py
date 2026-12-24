"""Usage: python3 run_dlltests.py <tests/python> <dir holding the two reference DLLs>
Run the S5 DLL tests of tests/python/test_icd_nv10_source.py with the reference DLLs (0.1.105's,
the S4 review's) read from the scratch copies - the other evidence folders hold none and are not
touched. Prints each test's outcome."""
import sys, traceback
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import pytest
import test_icd_nv10_source as t
S = Path(sys.argv[2])
t.DLL105 = S / 'opengl32_retail_v0.1.105_a73eb2b5.dll'
t.DLL7 = S / 'opengl32_retail_v0.1.107-nv10_26623b36.dll'
for name in ('test_s5_the_dll_carries_s5_and_no_sse2', 'test_s5_the_dll_imports_and_exports_what_0_1_105_does'):
    try:
        getattr(t, name)()
        print('PASS', name)
    except pytest.skip.Exception as e:
        print('SKIP', name, e)
    except Exception:
        print('FAIL', name)
        traceback.print_exc()
