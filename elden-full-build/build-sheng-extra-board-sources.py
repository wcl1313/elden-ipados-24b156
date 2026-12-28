#!/usr/bin/env python3
"""Compile ShengPowerPolicy.cpp and other board-provided strong hook sources into the storage archive."""
import json, os, subprocess, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sheng_dir = ROOT / 'kits/sheng'
out_dir = ROOT / 'build/sheng-source-storage'
lib = out_dir / 'libShengSourceStorage.a'
extra_sources = [
    sheng_dir / 'ShengPowerPolicy.cpp',
    sheng_dir / 'TouchProbe.cpp',
    sheng_dir / 'GpuPowerProbe.cpp',
]
objs = []
for src in extra_sources:
    if not src.is_file():
        continue
    dst = out_dir / (src.stem + '.board.o')
    rec = json.loads((ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
    import importlib.util
    _spec = importlib.util.spec_from_file_location('ssd', str(ROOT / 'scripts/build-sheng-source-drivers.py'))
    _ssd = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_ssd)
    cmd = _ssd.compile_command(rec, src, dst, ['-I', str(ROOT / 'build/sheng-source-storage/headers/include'),
            '-I', str(sheng_dir), '-I', str(ROOT / 'kits/VerifiedRoot/include'),
            '-I', str(ROOT / 'drivers/VirtioMmioBlock'), '-I', str(ROOT / '.cache/xnu-work/osfmk'), '-I', str(ROOT / 'drivers/QcomGeniSpi'), '-I', str(Path(os.environ.get('UNIXNU_DEVICE', '.')) / 'drivers/adreno830')], ['-Oz', '-Wno-error'])
    r = subprocess.run(cmd, cwd=rec['directory'], capture_output=True, text=True)
    (out_dir / (src.stem + '.board.log')).write_text(r.stdout + '\n' + r.stderr)
    if r.returncode != 0:
        print('Non-fatal skip of', src.name, r.stderr[-1000:], flush=True)
        continue
    objs.append(dst)
if objs and lib.is_file():
    subprocess.run(['xcrun', 'ar', 'rcs', str(lib), *[str(o) for o in objs]], check=True)
    # copy to libShengUfs.a mirror as well
    uflib = ROOT / 'build/sheng-ufs/libShengUfs.a'
    uflib.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(lib, uflib)
print('Extra sheng sources added:', len(objs))
