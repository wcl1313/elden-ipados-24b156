#!/usr/bin/env python3
"""Generate Mach-O assembly weak definitions for weak_import hooks without C header dependencies.

Every weak definition is overridden by any real strong definition from driver archives.
Functions: `.weak_definition _sym; _sym: ret` (returns 0 in x0 by `mov x0, #0; ret`).
Data: `.weak_definition _sym; .zerofill __DATA,__bss, _sym, 65536, 3`.
"""
import json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/diag-weak-defaults'
OUT.mkdir(parents=True, exist_ok=True)

# Parse extern ... weak_import; declarations from kits/sheng C files for their names & kind
import re
names = {}
for fn in ('BootLog.c', 'BootUiTraceProbe.c', 'BootDiagExport.c', 'BootLatencyTrace.c', 'BootWatchdogPolicy.c'):
    p = ROOT / 'kits/sheng' / fn
    if not p.is_file():
        continue
    txt = p.read_text(errors='ignore')
    # join lines of statements ending with ;
    for stmt in txt.split(';'):
        if 'weak_import' not in stmt or 'extern' not in stmt:
            continue
        s = stmt[stmt.index('extern'):]
        s = s.replace('__attribute__((weak_import))', '')
        # find all variable/function names: word followed by ( or [ or ; or , or end
        # find identifiers after extern <type>
        # for function pointers like (*name)(...), match (*name)
        for m in re.finditer(r'\(\s*\*\s*([A-Za-z_]\w*)\s*\)', s):
            names[m.group(1)] = 'data'  # pointer variable holding function pointer; weak default NULL = not called if caller checks, wait: caller does if(name) name() for func ptr var -> NULL safe!
        # remove (*name)(...) and string literals
        s2 = re.sub(r'\(\s*\*\s*[A-Za-z_]\w*\s*\)\s*\([^)]*\)', '', s)
        # find top-level declarators by splitting commas outside brackets/parens
        parts, depth, cur = [], 0, ''
        for ch in s2:
            if ch in '([': depth += 1
            if ch in ')]': depth -= 1
            if ch == ',' and depth == 0:
                parts.append(cur); cur = ''
            else:
                cur += ch
        if cur.strip():
            parts.append(cur.strip())
        for part in parts[0] if False else parts:
            m = re.search(r'([A-Za-z_]\w*)\s*(\()?', part.strip())
            if not m:
                continue
            # for part[0], skip the type prefix by finding last identifier before ( or [
            ids = re.findall(r'[A-Za-z_]\w*', part)
            if not ids:
                continue
            nm = ids[0] if part.strip().startswith(ids[0]) and re.match(r'.*\b'+re.escape(ids[0])+r'\s*(\(|\[|$)', part.strip()) else ids[-1]
            # safer: find identifier immediately preceding '(' or '[' or end-of-string
            mm = re.findall(r'([A-Za-z_]\w*)\s*(?=[(\[]|$)', part.strip())
            if mm:
                nm = mm[0]
                is_fn = '(' in part[part.rfind(nm)+len(nm):]
                if '(' in part and not '[' in part and re.search(r'\b'+re.escape(nm)+r'\s*\(', part):
                    names[nm] = 'func'
                elif nm not in names:
                    names[nm] = 'data'

# Filter out any names that are clearly reserved struct field words (none should match extern syntax)
print('Collected weak_import names:', len(names))
asm = ['.section __TEXT,__text,regular,pure_instructions', '.p2align 2']
data_asm = ['.section __DATA,__bss']
for nm, kind in sorted(names.items()):
    asm.append(f'.globl _{nm}')
    asm.append(f'.weak_definition _{nm}')
    asm.append(f'_{nm}:')
    asm.append('  mov x0, #0')
    asm.append('  ret')
    data_asm.append(f'.globl _{nm}')
    data_asm.append(f'.weak_definition _{nm}')
    data_asm.append(f'.zerofill __DATA,__bss, _{nm}, 65536, 3')

# Put funcs in one file and data in separate object to avoid symbol type conflicts? No, each name is EITHER func OR data in names dict!
s_path = OUT / 'defaults.S'
if False: pass
asm_all = []
# emit one symbol per block in a single .S mixing sections is fine
blocks = []
for nm, kind in sorted(names.items()):
    if kind == 'func':
        blocks.append(f'.text\n.p2align 2\n.globl _{nm}\n.weak_definition _{nm}\n_{nm}:\n mov x0, #0\n ret\n')
    else:
        blocks.append(f'.globl _{nm}\n.weak_definition _{nm}\n.zerofill __DATA,__bss, _{nm}, 65536, 3\n')
s_path.write_text('\n'.join(blocks))
obj = OUT / 'defaults.o'
sdk = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
subprocess.run(['xcrun', 'clang', '-target', 'arm64e-apple-ios27.2', '-isysroot', sdk, '-c', str(s_path), '-o', str(obj)], check=True)
lib = OUT / 'libDiagWeakDefaults.a'
lib.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', str(lib), str(obj)], check=True)
(OUT / 'weak-defaults.json').write_text(json.dumps(names, indent=2))
print('Built', lib, 'symbols:', len(names))
