#!/usr/bin/env python3
"""Create the 7z payload archive for the SFX installer (py7zr)."""
import sys
from pathlib import Path

import py7zr


def main() -> int:
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    if not src.is_dir():
        print(f"missing source dir: {src}")
        return 2
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    files = sorted(p for p in src.rglob('*') if p.is_file())
    with py7zr.SevenZipFile(dst, 'w', filters=[{'id': py7zr.FILTER_LZMA2, 'preset': 6}]) as archive:
        for path in files:
            archive.write(path, path.relative_to(src).as_posix())
    print(f"7z archive written: {dst} ({dst.stat().st_size} bytes, {len(files)} files)")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
