"""Single-report coaching. The provider may rank safe actions, never invent measurements."""
import json
import os
from urllib.parse import urlsplit

from http.client import HTTPSConnection, HTTPException

ACTIONS = {
    'repeat': '下次可在相同条件下记录相同时长，便于对照两次波形。',
    'journal': '在当天日记补充测量时的活动和休息情况，保留变化发生的背景。',
    'review': '查看专业分析中的心搏位置与质量色带，核对节律变化处是否伴随信号干扰。',
    'context': '保留测量时间、当时感受和原始波形，方便后续向专业人员说明情况。',
}


def configuration():
    url = os.getenv('ECG_AI_CHAT_URL', '').strip()
    model = os.getenv('ECG_AI_MODEL', '').strip()
    key = os.getenv('ECG_AI_KEY', '').strip()
    if not url or not model or not key:
        return None
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or not parsed.path.endswith('/chat/completions')):
            return None
    except ValueError:
        return None
    return url, model, key


def coaching(info, kind, consent=False):
    seconds = round(info['ticks']/10, 1)
    quality = info['quality']
    usable = round(seconds*quality, 1)
    rate = info['stats']['mean_rate_bpm']
    source = '实采' if kind == 'real' else '模拟'
    text = f'{source}片段共 {seconds:g} 秒，其中 {usable:g} 秒可用于统计。'
    mode = '本地解读'
    if rate is None or usable < 10 or quality < .8:
        return dict(mode=mode, text=text+'本段可用信息有限，请先查看信号质量，选择稳定片段再分析。', provider=None)
    text += f'有效间期折算的平均心率约为 {round(rate)} 次/分。'
    if quality < .95:
        text += '有部分时段未通过质量检查或仍在预热，解读时请结合质量色带。'
    if kind != 'real':
        text += '这是模拟信号，不能反映个人健康。'
    choice = 'review' if kind != 'real' or quality < .95 else 'journal'
    config = configuration()
    if consent and config:
        url, model, key = config
        # Only these five non-identifying fields may leave the server.
        metrics = dict(source=source, seconds=seconds, usable_seconds=usable,
                       quality_percent=round(quality*100), mean_bpm=round(rate))
        try:
            target = urlsplit(url)
            client = HTTPSConnection(target.hostname, target.port or 443, timeout=6)
            try:
                body = dict(model=model, messages=[
                    dict(role='system', content='仅为记录管理推荐一项行动。模拟记录只选 review 或 repeat。'
                         '只返回 JSON 对象，唯一字段 action 的值为以下一个键。'+json.dumps(ACTIONS,ensure_ascii=False)),
                    dict(role='user', content=json.dumps(metrics, ensure_ascii=False))])
                client.request('POST', target.path, json.dumps(body).encode(),
                               {'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
                reply = client.getresponse()
                if reply.status != 200:
                    raise ValueError('provider status')
                result = json.loads(json.loads(reply.read(65536))['choices'][0]['message']['content'])
                selected = result['action']
                if selected not in ACTIONS or (kind != 'real' and selected not in ('repeat','review')):
                    raise ValueError('invalid action')
                choice = selected
                mode = 'AI 辅助解读'
            finally:
                client.close()
        except (HTTPException, LookupError, ValueError, TypeError, OSError):
            mode = '本地解读（在线服务暂不可用）'
    return dict(mode=mode, text=text+ACTIONS[choice]+' 仅用于记录管理，不提供诊断。',
                provider=urlsplit(config[0]).hostname if config else None)
