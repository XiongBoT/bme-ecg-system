"""Single-report coaching. The provider may rank safe actions, never invent measurements."""
import hashlib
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


PRESET = ('https://api.deepseek.com/chat/completions', 'deepseek-flash')
ENV = ('ECG_AI_CHAT_URL', 'ECG_AI_MODEL', 'ECG_AI_KEY')
local_settings = False


def validate(url, model, key):
    if not all(isinstance(x, str) and x.isascii() and x.isprintable() and x and ' ' not in x
               for x in (url, model, key)):
        raise ValueError('invalid settings')
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.port == 0
            or any(c in url for c in '@?#\\') or not parsed.path.endswith('/chat/completions')
            or len(model) > 160 or len(key) > 4096):
        raise ValueError('invalid endpoint')
    return url, model, key


def configuration():
    if os.getenv('ECG_DEPLOYMENT') == 'cloud' and os.getenv('ECG_CLOUD_AI_ENABLED') != '1':
        return None
    if any(name in os.environ for name in ENV):
        try:
            return validate(*(os.getenv(name, '').strip() for name in ENV))
        except ValueError:
            return None
    if local_settings:
        from .ai_setup import load
        return load()
    return None


def recommend(config, metrics):
    url, model, key = config
    target = urlsplit(url)
    body = dict(model=model, messages=[
        dict(role='system', content='仅为记录管理推荐一项行动。模拟记录只选 review 或 repeat。'
             '只返回 JSON 对象，唯一字段 action 的值为以下一个键。'+json.dumps(ACTIONS,ensure_ascii=False)),
        dict(role='user', content=json.dumps(metrics, ensure_ascii=False))])
    if target.hostname == 'api.deepseek.com':
        body.update(thinking={'type':'disabled'}, response_format={'type':'json_object'}, max_tokens=96)
    client = HTTPSConnection(target.hostname, target.port or 443, timeout=10)
    try:
        client.request('POST', target.path, json.dumps(body).encode(),
                       {'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError({401:'密钥无效', 402:'余额不足', 403:'服务拒绝访问', 429:'请求过于频繁'}.get(
                reply.status, '服务返回错误'))
        raw = reply.read(65537)
        if len(raw) > 65536:
            raise ValueError('返回过长')
        content = json.loads(raw)['choices'][0]['message']['content']
        if not isinstance(content, str):
            raise ValueError('invalid content')
        result = json.loads(content)
        if not isinstance(result, dict) or set(result) != {'action'}:
            raise ValueError('invalid response')
        action = result['action']
        if action not in ACTIONS or (metrics['source'] != '实采' and action not in ('repeat','review')):
            raise ValueError('invalid action')
        return action
    finally:
        client.close()


PROVIDER_ERRORS = (HTTPException, LookupError, ValueError, TypeError, OSError, RecursionError)


def coaching(info, kind, consent=False, target=None):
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
    metrics = dict(source=source, seconds=seconds, usable_seconds=usable,
                   quality_percent=round(quality*100), mean_bpm=round(rate))
    hint = ('云端未启用在线解读，当前使用本地规则。' if os.getenv('ECG_DEPLOYMENT') == 'cloud'
            else '可在电脑端运行“配置AI解读.cmd”启用在线解读。')
    extra = dict(provider=None, hint=hint)
    if config:
        url, model, _ = config
        binding = hashlib.sha256(json.dumps([url, model, metrics]).encode()).hexdigest()
        extra = dict(provider=urlsplit(url).netloc, model=model, target=binding, metrics=metrics)
        if consent and target != binding:
            mode = '本地解读（配置或指标已变化，请重新打开报告）'
            extra = dict(provider=None)
        elif consent:
            try:
                choice = recommend(config, metrics)
                mode = 'AI 辅助解读'
            except PROVIDER_ERRORS:
                mode = '本地解读（在线服务暂不可用）'
    return dict(mode=mode, text=text+ACTIONS[choice]+' 仅用于记录管理，不提供诊断。', **extra)
