"""Round-trip the actual desktop SVG through the linked Android QR reader."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ANDROID = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ANDROID.parent))
from course.link import Pair


def verify(jdk):
    jar = ANDROID.parents[1] / 'work/core-3.5.3.jar'
    if sha256(jar.read_bytes()).hexdigest() != '8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82':
        raise ValueError('Unexpected ZXing jar')
    with tempfile.TemporaryDirectory() as folder:
        pair = Pair('192.168.23.17', 15260, folder)
        html = pair.page().body.decode()
        size = int(re.search(r'viewBox="0 0 (\d+)', html)[1])
        grid = [['0'] * size for _ in range(size)]
        for x, y in re.findall(r'M(\d+) (\d+)h1', html):
            grid[int(y)][int(x)] = '1'
        raw = '\n'.join([pair.code, str(size)] + [''.join(row) for row in grid]) + '\n'
        subprocess.run([jdk/'bin/javac', '-encoding', 'UTF-8', '--release', '8', '-cp', jar,
                        '-d', folder, ANDROID/'PairQr.java', ANDROID/'tests/PairQrTest.java'], check=True)
        subprocess.run([jdk/'bin/java', '-cp', os.pathsep.join((folder, str(jar))),
                        'com.xiongbot.ecgrecords.PairQrTest'], input=raw, encoding='ascii', check=True)


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
