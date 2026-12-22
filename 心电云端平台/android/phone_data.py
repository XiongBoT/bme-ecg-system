"""Only generate reproducible, non-personal phone assets from the classroom pipeline."""
import ast
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def articles():
    path = ROOT.parent / 'heartlife/backend/app/course_catalog.py'
    values = {}
    for node in ast.parse(path.read_text(encoding='utf8')).body:
        if isinstance(node, ast.Assign) and node.targets[0].id in ('TOPICS', 'REFERENCES'):
            values[node.targets[0].id] = ast.literal_eval(node.value)
    return [[section, values['REFERENCES'][source], [row.split('|') for row in rows.splitlines()]]
            for section, source, rows in values['TOPICS']]


def prepare(folder):
    sys.path.insert(0, str(ROOT))
    from course.analysis import inputs, process, report
    from course.public_ecg import PUBLIC
    labels = {'sim': '模拟 · 常规信号', 'flat': '模拟 · 平直干扰', **{k: v.label for k,v in PUBLIC.items()}}
    folder.mkdir(exist_ok=True, parents=True)

    def write(name, value):
        (folder / (name + '.json')).write_text(
            json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')), encoding='utf8')

    for name in labels:
        data = process(name, *inputs(name))
        result = report(data, 3000)
        # Keep the observation time. Short runs must never see a future peak or classification.
        write(name, dict(wave=data['filtered'].round(1).tolist(), frames=data['frames'],
                         peaks=[{k: p[k] for k in ('r','seen','rr') if k in p} for p in result['peaks']],
                         labels=[[r['seen'], r['label']] for r in data['results']],
                         source=result['public_source'], fingerprint=data['fingerprint']))
        print('phone', name, flush=True)
    write('index', dict(labels=labels, articles=articles(),
                        credits=(ROOT.parent/'docs/公开心电来源.md').read_text(encoding='utf8').split('## 许可与署名')[1]))


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))