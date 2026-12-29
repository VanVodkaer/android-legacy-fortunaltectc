"""Offline HW1 kernel and installer replay with the current release as the only ROM.

The system partition is reused byte for byte. No recovery, ADB or network access.
All temporary files belong to one new temporary directory and are removed on exit.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile


HERE = Path(__file__).resolve().parent
RELEASE = 'SM-G5309W-R11.4-Lite-HW1'
INPUT = '3e29a2a3c44508dbab9d576aa586d7986bf9a4b37b548428009935b57103b10e'
MANIFEST = 'fd640a006a06c38c80292d69a08b854173e6ae5c51c1c5f4a1d39e569dc69eb0'
FULL = RELEASE + '-Android11-LineageOS18.1-Magisk311.zip'
PREVIOUS = RELEASE + '-RestoreLite-BootOnly.zip'


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inputs(rel):
    sums = rel / 'SHA256SUMS.txt'
    require(sha(sums) == MANIFEST, 'HW1 manifest')
    for line in sums.read_text(encoding='utf-8-sig').splitlines():
        expected, name = line.split('  ', 1)
        f = rel / name
        require(f.resolve() == f and rel in f.parents and sha(f) == expected, name)
    base = HERE / 'base-ramdisk.gz'
    require(sha(base) == INPUT, 'ramdisk')
    src = rel / 'Source'
    sys.path.insert(0, str(src / 'tools'))
    from bootimage import read_image, sha256, pad, HDR, FOOT, android_id
    with zipfile.ZipFile(rel / 'Packages' / PREVIOUS) as z:
        prior = z.read('boot.img')
    require(sha256(prior) == '0fff5baefe8059d465075182f20b183ea56e750dbbbb415f0d3197a8ce599580', PREVIOUS)
    h, parts, _, footer = read_image(prior)
    require(footer == FOOT and len(parts) == 4, 'boot layout')
    parts[1] = base.read_bytes()
    h = list(h)
    h[3] = len(parts[1])
    h[13] = android_id(parts)
    plain = pad(HDR.pack(*h)) + b''.join(map(pad, parts)) + FOOT
    require(sha256(plain) == 'c4975c6884d3c8ac70883fd6724698bfed357f81a4a08b33150401862fb1e9f2', 'ramdisk input')
    print('PASS manifest, ramdisk and both boot inputs', flush=True)
    return {'NoRoot': plain, 'Magisk311': prior}


def test(rel, tool, tmp, destination=None):
    original = inputs(rel)
    src = rel / 'Source'
    require(sys.platform == 'linux' and os.geteuid() != 0, 'Run as an ordinary Linux user')
    require(' ' not in str(tmp) and tmp.is_dir() and shutil.disk_usage(tmp).free >= 7 * 1024**3, 'temporary space')
    require(all((tool / name).is_dir() for name in ('toolchain', 'cross', 'sysroot')), 'toolchain')
    cc = tool / 'cross'
    toolpath = ':'.join([str(cc / 'usr/bin'), str(tool / 'sysroot/usr/bin'), os.environ['PATH']])
    for binary in ('qemu-arm-static', 'tar', 'patch', 'make', 'arm-linux-gnueabi-gcc'):
        require(shutil.which(binary, path=toolpath), 'missing ' + binary)
    if destination:
        require(not destination.exists() and destination.parent.is_dir(), 'new output directory required')
    with tempfile.TemporaryDirectory(prefix='hw1-', dir=tmp) as td:
        scratch = Path(td)
        pkg = scratch / 'source' / 'Packages'
        pkg.mkdir(parents=True)
        # The existing kernel test accepts the two boot inputs in single-entry ZIPs.
        # These containers are never installers and never leave the temporary tree.
        for label, data in original.items():
            with zipfile.ZipFile(pkg / ('SM-G5309W-R11.2-BOOT-ONLY-' + label + '.zip'), 'x') as z:
                z.writestr('boot.img', data)
        root = scratch / 'run'
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', LC_ALL='C.UTF-8', LANG='C.UTF-8')
        env.setdefault('JOBS', '4')
        env['TMPDIR'] = str(scratch)
        env['PATH'] = toolpath
        subprocess.run([sys.executable, '-Bu', src / 'replay_hw1.py', root, pkg.parent, tool,
                        '/dev/null', 'kernel'], cwd=src, env=env, check=True)
        system = root / 'system'
        release = system / 'release'
        release.mkdir(parents=True)
        (system / 'cross').symlink_to(cc, target_is_directory=True)
        for name in ('tools', 'downloads'):
            shutil.copytree(src / name, release / name)
        out = system / 'build' / 'r114'
        out.mkdir(parents=True)
        with zipfile.ZipFile(rel / 'Packages' / FULL) as z:
            info = z.getinfo('system.img')
            require(info.file_size == 1468006400, 'system partition size')
            with z.open(info) as f, (out / 'system.img').open('xb') as writer:
                shutil.copyfileobj(f, writer, 1024**2)
        expect = json.loads((rel / 'Verification' / 'audit01.json').read_bytes())
        require(sha(out / 'system.img') == expect['system'], 'system digest')
        env.update(TOP=str(system), WORK=str(release))
        env['LD_LIBRARY_PATH'] = ':'.join(str(d / 'usr/lib/x86_64-linux-gnu') for d in (cc, tool / 'sysroot'))
        env['PYTHONPATH'] = ':'.join(map(str, [src / 'tools/ctc11b', src / 'tools/ctc11lite',
                                                 src / 'tools', cc / 'usr/lib/python3/dist-packages',
                                                 tool / 'sysroot/usr/lib/python3/dist-packages']))
        subprocess.run(['bash', release / 'tools/build-updater.sh'], env=env, cwd=system, check=True)
        subprocess.run([sys.executable, '-Bu', src / 'HW1/repack.py', root, rel], env=env, cwd=root, check=True)
        result = json.loads((root / 'rebuilt.json').read_bytes())
        require(set(result) == {FULL, PREVIOUS, RELEASE + '-Install-BootOnly.zip'}, 'three installers')
        paths = {}
        for name, digest in result.items():
            items = list(root.glob('zip-*/' + name))
            require(len(items) == 1 and sha(items[0]) == digest == sha(rel / 'Packages' / name), name)
            paths[name] = items[0]
        if destination:
            destination.mkdir()
            for name, path in paths.items():
                with path.open('rb') as fr, (destination / name).open('xb') as fw:
                    shutil.copyfileobj(fr, fw, 1024**2)
                require(sha(destination / name) == result[name], 'copy')
        print(json.dumps(result, sort_keys=True))
    require(not scratch.exists(), 'temporary files')
    print('PASS three exact HW1 installers. Temporary files removed.')


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('--release', type=Path, default=HERE.parents[1] / RELEASE)
    a.add_argument('--toolchain', type=Path, default=Path.home() / 'g5309w')
    a.add_argument('--scratch', type=Path, default=Path.home())
    a.add_argument('--export', type=Path)
    a.add_argument('--check', action='store_true')
    args = a.parse_args()
    if args.check:
        inputs(args.release.resolve())
    else:
        test(args.release.resolve(), args.toolchain.resolve(), args.scratch.resolve(),
             args.export.absolute() if args.export else None)
