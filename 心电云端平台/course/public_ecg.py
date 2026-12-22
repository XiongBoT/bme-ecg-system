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
    channel: str = 'ECG1'
    zero: int = 0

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
    'nsrdb': Excerpt('公开 · 正常窦律库 16265', '16265', 128, 0,
                     '973a0e2bebd7b90192142887470642a309fead9adc451b476dfd922ce547553d'),
    'svdb': Excerpt('公开 · 室上性心律失常库 800', '800', 128, 0,
                    '62979363829d09f758cd2e66909c02baf32ddc072460d413cd4809d2c0d29ce0'),
    'afdb': Excerpt('公开 · 房颤库 04015', '04015', 250, 390,
                    'fb1b64246e4c96f2d423c97b886a7b959ae96af9402c310ecfb7015f471ff32f'),
    'nsrdb_16272': Excerpt('公开 · 正常窦律库 16272', '16272', 128, 0,
                         '881d44a1b4e18d34be21de8ca7c56f5142d4b06b98a701cdf079887aea804338'),
    'nsrdb_16273': Excerpt('公开 · 正常窦律库 16273', '16273', 128, 0,
                         '5cab597fd00dba8202e637512867e8d59359f6848a2cdb53bf232e07013f02ed'),
    'nsrdb_16420': Excerpt('公开 · 正常窦律库 16420', '16420', 128, 0,
                         '1847fafa74b43046b259b7e15697e61554408202b86aeafa3e5c1fcf5cb00028'),
    'nsrdb_16483': Excerpt('公开 · 正常窦律库 16483', '16483', 128, 0,
                         'ce88d87f3c5f447417f5fed6f626fe6b38003a7d498f31e79187c654f7bc4cca'),
    'nsrdb_16539': Excerpt('公开 · 正常窦律库 16539', '16539', 128, 0,
                         'cdced6850ab62ee474e645cc83a6fd77820116f2875bbb31cbedb1b52725332f'),
    'svdb_801': Excerpt('公开 · 室上性心律失常库 801', '801', 128, 0,
                         '75ada69383e4ba3a2ff8123556245a08feca7d7e9d28aa8c9e0ee8632093f066'),
    'svdb_802': Excerpt('公开 · 室上性心律失常库 802', '802', 128, 0,
                         'eb6369d9c8e040ff7e7298264d08cd82b09e2fc78be1882b2b97de95788180e7'),
    'svdb_803': Excerpt('公开 · 室上性心律失常库 803', '803', 128, 0,
                         'd0023477b33e367e6627bd802980a360ec76dda58aba6e3812b36c09d6e76ae8'),
    'svdb_804': Excerpt('公开 · 室上性心律失常库 804', '804', 128, 0,
                         'cca54a13cb87171b9ba0effd4e4b630465cdda713e00d4a682db2b838a3de23b'),
    'svdb_805': Excerpt('公开 · 室上性心律失常库 805', '805', 128, 0,
                         '62140f3a5327996ca549b98951458aca2d7c3a5f6d24625801ae5b598227c115'),
    'mitdb_100': Excerpt('公开 · 心律失常库 100', '100', 360, 0,
                         '8e208304c4baa005bbb76bf26731275d4bcd40fb12b93fa7a45750d6a4fcf27c', 'MLII', 1024),
    'mitdb_101': Excerpt('公开 · 心律失常库 101', '101', 360, 0,
                         '9eb275ea8f4329b9321472fff2e77ab59eb10af29bb09b0493ebeed5fcf23a96', 'MLII', 1024),
    'mitdb_103': Excerpt('公开 · 心律失常库 103', '103', 360, 0,
                         '68a4dc5178c4a9a34737cd3e720f944d443f671ee9571cd470599bf12a0b3a70', 'MLII', 1024),
    'mitdb_105': Excerpt('公开 · 心律失常库 105', '105', 360, 0,
                         'ab8aa612016b9820276ad20edbffc70d1300cda9dff568a78cc17732da2212f1', 'MLII', 1024),
    'edb_e0103': Excerpt('公开 · 欧洲 ST-T 库 e0103', 'e0103', 250, 0,
                         'c9125c24d8af83dc1a763be30c6592d27502673b8a7c33442f21de262e2e68d1', 'V4'),
    'edb_e0104': Excerpt('公开 · 欧洲 ST-T 库 e0104', 'e0104', 250, 0,
                         '5c2ff8b6bf6214cb1ca33e0fbff1d920f69cfff5af70af9d09f3f97980259a6c', 'MLIII'),
    'edb_e0105': Excerpt('公开 · 欧洲 ST-T 库 e0105', 'e0105', 250, 0,
                         'f2642aef04667a0fde9948229fcbe4ab088a15869c7ff41ef9c7f0a1437590eb', 'MLIII'),
    'edb_e0106': Excerpt('公开 · 欧洲 ST-T 库 e0106', 'e0106', 250, 0,
                         '127c9d238dc257093454675f29922832cc4048f1210c2cd13b193c2a530541d9', 'MLIII'),
    'ltdb_14046': Excerpt('公开 · 长程心电库 14046', '14046', 128, 0,
                         '13428b8727ae7b2281e39e0e6e82199090d5e4c54178f228b0ba50459f58cf30'),
    'ltdb_14134': Excerpt('公开 · 长程心电库 14134', '14134', 128, 0,
                         'c6f25d1b320a9ff0100bd117d5fbc6b605c0cd2c61e4557c4bd98d7cd70060c6'),
    'ltdb_14149': Excerpt('公开 · 长程心电库 14149', '14149', 128, 0,
                         '2edce35000fbf2591a4a964137090af5b31ed89c4c298fcbba5cfc992b98ba7b'),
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
    return dict(database=kind.partition('_')[0].upper(), record=clip.record, hz=clip.hz,
                offset=clip.start, channel=clip.channel, afib=spans,
                source=f'https://physionet.org/content/{kind.partition("_")[0]}/1.0.0/',
                license='ODC-By 1.0')


def decode(payload, hz, target, zero=0):
    # The first channel occupies the first byte and the low nibble of the second byte.
    frames = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 3)
    values = frames[:, 0].astype(np.int32) + ((frames[:, 1].astype(np.int32) & 15) << 8)
    values[values >= 2048] -= 4096
    if np.any(values == -2048):
        raise ValueError('公开片段含缺失采样')
    values -= zero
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
        url = f'https://physionet-open.s3.amazonaws.com/{kind.partition("_")[0]}/1.0.0/{clip.record}.dat'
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
