"""Build ABI tables only for the two pinned NetBSD base-set files."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

profiles = {
    "wc": (0x3000, 0x2e18, 0x2c2, 0x1d40),
    "cksum": (0x8000, 0x7bf8, 0x67a, 0x4de0),
}
imports = {
    "read": "input_read", "close": "input_close", "getopt": "no_options",
    "optind": "&option_index", "__setlocale50": "locale_c",
    "iswspace": "space", "mbrtowc": "ascii_char", "__sF": "streams",
    "__swbuf": "emit_char", "printf": "print_numbers", "putchar": "emit_char",
    "getprogname": "program_name", "strcmp": "strcmp", "strlen": "str_len",
    "strrchr": "str_last", "strcasecmp": "strcmp", "setprogname": "ignore_name",
    "exit": "quit", "fflush": "flush", "optarg": "&option_arg",
}


def profile(path):
    name = path.name
    span, off, length, entry = profiles[name]
    pins = {line.split()[1]:line.split()[0] for line in
            Path("stock/fixtures.sha256").read_text().splitlines()}
    if sha256(path.read_bytes()).hexdigest() != pins[name]:
        raise ValueError("wrong NetBSD fixture")
    print(f'#define NAME "{name}"')
    print(f'enum {{ SPAN={span}, OFFSET={off}, LENGTH={length}, ENTRY={entry} }};')
    print("static void bind_imports(uintptr_t base) {")
    for line in subprocess.check_output(["readelf","-rW",path],text=True).splitlines():
        if "R_X86_64_" not in line:
            continue
        fields = line.split()
        target = int(fields[0],16)-span
        if target < 128 or target+8 > off+4096+length-span or target%8:
            raise ValueError("invalid data slot")
        kind = fields[2]
        if kind == "R_X86_64_RELATIVE":
            value = "base+" + str(int(fields[3],16))
        elif kind in ("R_X86_64_64","R_X86_64_JUMP_SLOT","R_X86_64_GLOB_DAT"):
            value = imports.get(fields[4],"unsupported")
        else:
            raise ValueError(kind)
        print(f"    install({target}, (uintptr_t)({value}));")
    print("}")


if __name__=="__main__":
    profile(Path(sys.argv[1]))
