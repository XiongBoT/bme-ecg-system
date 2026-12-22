"""Fixed inputs and deterministic 100 ms replay. Never write to the source CSV."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from .public_ecg import PUBLIC, decode, provenance
from scipy.signal import sosfiltfilt, sosfilt, sosfilt_zi, welch

ROOT = Path(__file__).resolve().parents[2]
SUPPORT = Path(__file__).resolve().parent / 'support'
sys.path.insert(0, str(SUPPORT if SUPPORT.is_dir() else ROOT / '树莓派心电终端'))
from contracts import SampleBatch, SamplePoint, SAMPLE_RATE as FS
from signal_analysis import SignalAnalyzer
from rpeak_detector import RPeakDetector
from signal_quality import SignalQualityGate
from preprocessing import RealECGPreprocessor, WARMUP_SAMPLES
from cardioedge.stream import StreamingClassifier
from research.physiology import interval_statistics
sys.path.pop(0)

BLOCK = 36
CASES = {'real': '历史实采回放', 'flat': '平直干扰实验', 'sim': '合成心电'}
SOURCE = Path('阶段产出A_三分钟采集_20261029/交付内容/data/raw-first-180s.csv')


def source_path():
    if (ROOT/'runtime/python.exe').is_file():
        return None
    # In a checkout under work/dec26 the private file stays in the parent project.
    for base in (ROOT, ROOT.parent.parent if ROOT.parent.name == 'work' else ROOT):
        if (base / SOURCE).is_file():
            return base / SOURCE
    return None


def read_signal(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 180 * FS:
        raise ValueError('实采记录长度不符')
    values = []
    for i, r in enumerate(rows):
        adc = int(r['raw_adc'])
        if (r['mode'] != '0' or int(r['flags']) or not 0 < adc < 4095
                or r['segment_id'] != rows[0]['segment_id']
                or (int(r['sequence']) - int(rows[0]['sequence'])) % 256 != i % 256
                or abs(float(r['time_s']) - i/FS) > 0.5/FS):
            raise ValueError('实采记录来源、时序或连续性校验失败')
        values.append(adc)
    return np.array(values), float(rows[0]['vref_v'])


def synthetic(bpm=74):
    t = np.arange(FS*300)/FS
    phase = (np.cumsum(bpm + 7*np.sin(2*np.pi*t/24)) / (60*FS)) % 1
    def pulse(center, width):
        return np.exp(-0.5*((phase-center)/width)**2)
    x = (2048 + 62*pulse(.14,.028) - 95*pulse(.26,.011) + 665*pulse(.30,.012)
         - 119*pulse(.34,.013) + 140*pulse(.55,.062) + 49*np.sin(2*np.pi*.23*t)
         + 27*np.sin(2*np.pi*50*t))
    return np.rint(x).astype(int)


def inputs(kind):
    if kind in PUBLIC:
        clip = PUBLIC[kind]
        return decode(clip.read(), clip.hz, FS, zero=clip.zero), 3.3
    if kind == 'real':
        path = source_path()
        if not path:
            raise ValueError('未找到本机三分钟实采记录，请选择合成心电')
        return read_signal(path)
    if kind not in ('flat', 'sim'):
        raise ValueError('未知信号来源')
    raw = synthetic()
    if kind == 'flat':
        raw[20*FS:25*FS] = 2048
    return raw, 3.3


class TraceDetector(RPeakDetector):
    """Observe confirmed windows without changing the original detection result."""
    def __init__(self):
        super().__init__()
        self.windows = {}

    def _detect(self):
        found = super()._detect()
        for t in found:
            self.windows[round(t*FS)] = (round(self.times[0]*FS), np.array(self.values))
        return found

    def explain(self, sample):
        # Recreate the energy of the exact decision window. Covered by parity tests.
        start, x = self.windows[sample]
        qrs = sosfiltfilt(self.sos, x)
        width = int(.08*FS) | 1
        energy = np.convolve(qrs*qrs, np.ones(width)/width, mode='same')
        median = np.median(energy)
        mad = np.median(np.abs(energy-median))
        threshold = max(25., median+6*mad, .16*energy.max())
        return dict(start=start, threshold=float(threshold), qrs=qrs.round(2).tolist(),
                    energy=energy.round(2).tolist())


class ObservedClassifier(StreamingClassifier):
    """Log first detection separately from classification and explicit rejection."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.candidates = []

    def _due(self):
        if self.peaks:
            previous = self.candidates[-1]['r'] if self.candidates else -1
            for r in self.peaks:
                if r > previous:
                    self.candidates.append(dict(r=r, first=self.context_first, seen=self.ids[-1]+1))
        return super()._due()


def process(kind, raw, vref):
    real = kind == 'real' or kind in PUBLIC
    analyzer = SignalAnalyzer()
    analyzer.detector = TraceDetector()
    model = ObservedClassifier(vref=vref) if real else None
    gate = SignalQualityGate()
    pre = RealECGPreprocessor()
    filtered, warm = pre.process(raw)
    # Keep simulation explicitly synthetic. Its filtered trace is illustrative.
    quality = gate.process(raw) & ~warm
    sections = np.cumsum(np.diff(quality.astype(int), prepend=0) == 1)
    frames, peaks, results, rejected = [], [], [], []
    cumulative = quality.cumsum()
    for i in range(0, len(raw), BLOCK):
        stop = min(i + BLOCK, len(raw))
        pts = tuple(SamplePoint(j, 0, j, j % 256, int(raw[j]), 0, 0 if real else 1)
                    for j in range(i, stop))
        batch = SampleBatch('course', 'replay' if real else 'demo', pts, stop/FS, '')
        a = analyzer.process(batch)
        peaks.extend({'r': r, 'seen': stop, 'segment': int(sections[r])} for r in a['peaks'])
        if model:
            for row in model.process(batch):
                results.append(dict(r=row['r_sample'], seen=stop, label=row['label'],
                                    scores=row['scores'], latency=row['sample_latency_ms']))
            rejected.extend(dict(r=r['r_sample'], seen=stop, reason=r['reason'])
                            for r in model.take_rejections())
        frames.append([a['signal_state'], a['hr'], a['rr_ms'], int(cumulative[stop-1]),
                       len(peaks), len(results)])
    return dict(kind=kind, vref=vref, detector=analyzer.detector, raw=raw, filtered=filtered, frames=frames, peaks=peaks,
                results=results, rejected=rejected,
                candidates=sorted(model.candidates, key=lambda p:p['r']) if model else [],
                fingerprint=hashlib.sha256(raw.astype('<i4').tobytes()).hexdigest())


def align(peaks, results):
    """Monotone one-to-one nearest join within 50 ms. Keep both locations."""
    j = 0
    for beat in peaks:
        while j < len(results) and results[j]['r'] < beat['r'] - 18:
            j += 1
        if j < len(results) and abs(results[j]['r'] - beat['r']) <= 18:
            beat['model'] = results[j]
            j += 1


def spectrum(raw, filtered):
    if len(raw) < WARMUP_SAMPLES + 4*FS:
        return None
    def psd(x):
        return welch(x[WARMUP_SAMPLES:], fs=FS, window='hann',
                     nperseg=1440, noverlap=720, detrend='constant')
    freq, x = psd(raw)
    _, y = psd(filtered)
    band = (freq >= 49) & (freq <= 51)
    a, b = float(x[band].sum()), float(y[band].sum())
    def db(z):
        return np.round(10*np.log10(np.maximum(z[:401], 1e-12)), 3).tolist()
    return dict(raw=db(x), filtered=db(y), change=10*np.log10(b/a) if a*b > 0 else None)


def report(data, ticks):
    if not 1 <= ticks <= len(data['frames']):
        raise ValueError('回放时长超出范围')
    n = min(ticks * BLOCK, len(data['raw']))
    frames = data['frames'][:ticks]
    raw, filtered = data['raw'][:n], data['filtered'][:n]
    peaks = [p.copy() for p in data['peaks'] if p['seen'] <= n]
    predictions = [p for p in data['results'] if p['seen'] <= n]
    rejected = [p for p in data['rejected'] if p['seen'] <= n]
    align(peaks, predictions)
    if data['kind'] == 'real' or data['kind'] in PUBLIC:
        candidates = [p for p in data['candidates'] if p['seen'] <= n]
        for beat in peaks:
            if 'model' in beat:
                continue
            rejection = next((p for p in rejected if abs(p['r']-beat['r']) <= 18), None)
            candidate = next((p for p in candidates if abs(p['r']-beat['r']) <= 18), None)
            if rejection:
                beat['reason'] = rejection['reason']
            elif candidate and candidate['r'] < candidate['first']+8*FS:
                beat['reason'] = '起始上下文不足'
            elif candidate and (candidate == candidates[-1] or candidate['r'] >= n-FS):
                beat['reason'] = '末尾上下文不足'
            else:
                beat['reason'] = '未匹配到分类输出'
    for a, b in zip(peaks, peaks[1:]):
        rr = (b['r'] - a['r'])*1000/FS
        if a['segment'] == b['segment'] and 280 <= rr <= 2500:
            b['rr'] = rr
    rr = interval_statistics([p['r'] for p in peaks], segments=[p['segment'] for p in peaks],
                             observation_seconds=n/FS)['rr']
    hr = [f[1] for f in frames if f[1] is not None]
    counts = {key: sum(r['label'] == key for r in predictions) for key in 'NSV'}
    return dict(ticks=ticks, peaks=peaks, stats=rr, counts=counts, rejected=len(rejected),
                matched=sum('model' in p for p in peaks), quality=frames[-1][3]/n,
                low=min(hr, default=None), high=max(hr, default=None),
                spectrum=spectrum(raw, filtered),
                public_source=provenance(data['kind'], ticks) if data['kind'] in PUBLIC else None)


def traces(data, ticks, *, compact=False):
    x = data['raw'][:ticks*BLOCK]
    sos = RealECGPreprocessor().sos
    def stage(k):
        y, _ = sosfilt(sos[:k], x, zi=sosfilt_zi(sos[:k])*x[0])
        return y.round(2).tolist()
    result = dict(raw=x.tolist(), filtered=data['filtered'][:len(x)].round(2).tolist(),
                  frames=data['frames'][:ticks])
    if not compact:
        result.update(hp=stage(1), notch=stage(2))
    return result


def benchmarks():
    base = SUPPORT/'validation' if SUPPORT.is_dir() else ROOT/'docs/algorithm-validation'
    def load(name):
        return json.loads((base / name).read_text(encoding='utf8'))
    q = load('qrs-comparison.json')
    c = load('classification-benchmark.json')
    first = load('report.json')
    return dict(qrs=q['aggregate'], qrsN=len(q['records']), clsN=len(c['records']),
                scores=c['aggregate']['end_to_end']['scores_150ms'],
                pilot=first['aggregate'], pilotRows=[[r['record'], r['qrs']] for r in first['records']])
