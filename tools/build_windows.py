"""Build a Windows x64 ZIP with an application-local CPython runtime."""
import argparse
from importlib.metadata import distribution
import os
from pathlib import Path
import shutil
import subprocess
import sys

from release import archive_release, stage


ROOT = Path(__file__).resolve().parents[1]


def runtime_packages():
    packages = []
    for line in (ROOT / 'requirements.lock').read_text(encoding='utf-8').splitlines():
        requirement = line.split(';', 1)[0].strip()
        if not requirement or requirement.startswith('#'):
            continue
        name, version = requirement.split('==')
        package = distribution(name)
        if package.version != version or not package.files or package.read_text('direct_url.json'):
            raise ValueError(f'Install {requirement} from a wheel in a clean build environment')
        packages.append(package)
    return packages


def copy_runtime(destination, packages):
    base = Path(sys.base_prefix)
    destination.mkdir()
    for name in ('python.exe', 'python3.dll', 'python312.dll', 'LICENSE.txt'):
        shutil.copy2(base / name, destination / name)
    for dll in base.glob('vcruntime*.dll'):
        shutil.copy2(dll, destination / dll.name)
    for name in ('DLLs', 'Lib', 'tcl'):
        shutil.copytree(base / name, destination / name, ignore=shutil.ignore_patterns(
            'site-packages', '__pycache__', '*.pyc', 'ensurepip'))

    site = destination / 'Lib' / 'site-packages'
    for package in packages:
        for entry in package.files:
            # Wheel RECORD paths outside site-packages are generated launchers.
            if entry.is_absolute() or '..' in entry.parts or entry.suffix == '.pyc':
                continue
            source = package.locate_file(entry)
            if not source.is_file():
                raise ValueError(f'Missing wheel file: {package.metadata["Name"]}/{entry}')
            target = site / entry
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    (destination / 'python312._pth').write_text(
        '.\nDLLs\nLib\nLib/site-packages\n..\nimport site\n', encoding='ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt' or sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        parser.error('Build on Windows with x64 CPython 3.12 and requirements.lock installed')
    packages = runtime_packages()
    output = args.output.resolve()
    archive = stage(ROOT, output)
    runtime = output / 'runtime'
    copy_runtime(runtime, packages)
    subprocess.run([str(runtime / 'python.exe'), '-X', 'utf8', '-Bc',
                    'import sqlite3, tkinter, streamlit, sklearn, pyarrow, playwright'],
                   cwd=output, check=True)
    (output / 'windows-bundled.txt').write_text('CLab bundled Windows runtime\n', encoding='utf-8')
    archive, count = archive_release(ROOT, output, archive)
    print(f'Built {count} files: {archive}')


if __name__ == '__main__':
    main()
