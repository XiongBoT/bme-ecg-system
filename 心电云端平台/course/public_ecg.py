"""Pinned PhysioNet excerpts. No network access on the replay path."""
from dataclasses import dataclass
from hashlib import sha256
from math import gcd
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

DIRECTORY = Path(__file__).resolve().parents[2] / 'work' / 'physionet_sources'


@dataclass(frozen=True)
class Excerpt:
    label: str
    record: str
    hz: int
    start: int
    digest: str

    @property
    def size(self):
        return self.hz * 300 * 3  # WFDB 212, two 12-bit samples per frame

    def check(self, payload):
        if len(payload) != self.size or sha256(payload).hexdigest() != self.digest:
            raise ValueError('公开心电片段不完整或校验失败')
        return payload

    def read(self):
        with (DIRECTORY / (self.record + '.dat')).open('rb') as f:
            return self.check(f.read(self.size + 1))


PUBLIC = {
    'nsrdb': Excerpt('公开 · 正常窦律库', '16265', 128, 0,
                     '973a0e2bebd7b90192142887470642a309fead9adc451b476dfd922ce547553d'),
    'svdb': Excerpt('公开 · 室上性心律失常库', '800', 128, 0,
                    '62979363829d09f758cd2e66909c02baf32ddc072460d413cd4809d2c0d29ce0'),
    'afdb': Excerpt('公开 · 房颤库', '04015', 250, 390,
                    'fb1b64246e4c96f2d423c97b886a7b959ae96af9402c310ecfb7015f471ff32f'),
}

# AFDB 1.0.0, 04015.atr. Absolute half-open sample spans marked (AFIB.
# Reference labels are only used for presentation, never for detection.
AF_SPANS = ((102584, 119604), (121773, 122194), (133348, 166857))


def replay_options(base, real):
    cases = dict(base)
    for key, clip in PUBLIC.items():
        try:
            clip.read()
        except (OSError, ValueError):
            continue
        cases[key] = clip.label
    return dict(real=real, cases=cases, public_cases=[k for k in PUBLIC if k in cases])


def provenance(kind, ticks):
    clip = PUBLIC[kind]
    spans = []
    if kind == 'afdb':
        for a, b in AF_SPANS:
            start = max(0, a / clip.hz - clip.start)
            end = min(ticks / 10, b / clip.hz - clip.start)
            if start < end:
                spans.append([round(start, 3), round(end, 3)])
    return dict(database=kind.upper(), record=clip.record, hz=clip.hz,
                offset=clip.start, channel='ECG1', afib=spans,
                source=f'https://physionet.org/content/{kind}/1.0.0/',
                license='ODC-By 1.0')


def decode(payload, hz, target):
    # ECG1 occupies the first byte and the low nibble of the second byte.
    frames = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 3)
    values = frames[:, 0].astype(np.int32) + ((frames[:, 1].astype(np.int32) & 15) << 8)
    values[values >= 2048] -= 4096
    if np.any(values == -2048):
        raise ValueError('公开片段含缺失采样')
    divisor = gcd(hz, target)
    signal = resample_poly(values.astype(float), target // divisor, hz // divisor, padtype='line')
    # Preserve sample counts. NSRDB and AFDB specify no calibrated gain.
    adc = np.rint(signal).astype(np.int32) + 2048
    if np.any((adc <= 0) | (adc >= 4095)):
        raise ValueError('公开波形超过工作台计数范围')
    return adc


def download():
    """Explicit installation only. Never replace an existing recording."""
    from urllib.request import Request, urlopen
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for kind, clip in PUBLIC.items():
        target = DIRECTORY / (clip.record + '.dat')
        if target.exists():
            clip.read()
            print(kind, clip.record, '已校验')
            continue
        url = f'https://physionet-open.s3.amazonaws.com/{kind}/1.0.0/{clip.record}.dat'
        start = 3 * clip.start * clip.hz
        end = start + clip.size - 1
        request = Request(url, headers={'Range': f'bytes={start}-{end}'})
        with urlopen(request, timeout=45) as response:
            if response.status != 206 or not response.headers.get('Content-Range', '').startswith(
                    f'bytes {start}-{end}/'):
                raise ValueError('服务器未返回指定的公开片段')
            body = clip.check(response.read(clip.size + 1))
        with target.open('xb') as f:
            f.write(body)
        print(kind, clip.record, '已安装')


if __name__ == '__main__':
    download()
