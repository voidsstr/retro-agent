"""dis.py EXE START END: print EXE's size and md5, then disassemble its code
from virtual address START up to END (x86, 32-bit). It is a linear sweep, so
START must be an instruction boundary. Reads the file only. Our own code
(MIT, as the ICD). Needs pefile and capstone from the user's site-packages,
so run it with python3 -P, not -I."""
import hashlib
import sys

import capstone
import pefile


def main(path, start, end):
    with open(path, 'rb') as f:
        raw = f.read()
    print('file %s: %d bytes, md5 %s' % (path, len(raw), hashlib.md5(raw).hexdigest()))
    pe = pefile.PE(data=raw, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    image = pe.get_memory_mapped_image()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for ins in md.disasm(image[start - base:end - base], start):
        print('0x%x  %-14s %s %s' % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16))
