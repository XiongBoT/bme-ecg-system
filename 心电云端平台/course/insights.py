"""Patient-facing coaching for a single report, with local safety guidance."""
import hashlib
import json
import os
import re
from urllib.parse import urlsplit

from http.client import HTTPSConnection, HTTPException

# These statements stay local. A provider cannot decide urgency or override them.
FOLLOW_UP = '心慌反复出现或越来越频繁，请预约就医。'
URGENT = ('心慌持续不缓解，或伴胸痛、气短、晕厥或快要晕倒，请立即呼叫当地急救服务。'
          '即使上述急症已缓解，也请尽快就医。')
LOCAL_ADVICE = '尽量保持规律作息，睡前少喝咖啡或浓茶。\n若出现心慌，记下开始时间、持续多久和当时在做什么，就诊时告诉医生。'

PROMPT = (
    '用门诊医生向普通人解释检查结果的口吻，温和直接，让人读完知道可能发生了什么、现在怎么做。'
    '不冒充医生，不下诊断。只返回简体中文 JSON 对象，interpretation、factors、daily、follow_up 四个字符串。'
    '每段一到两句，三十至八十个汉字。值只写汉字和中文逗号、句号、顿号，不要空格、数字、英文或小标题。'
    '页面已经列出所有测量值。全文只作定性解释，不复述心率数值、时长、次数、比例或单位，也不能用中文数字转述。'
    '只谈人可能遇到的问题，不讨论数据来源、准确性、算法、标注、分类、质控、波形或技术核对。'
    '不假定有症状，不推断年龄、病史或是否静息，不给用药、风险分级或治疗决定。急救提醒由应用单独提供。'
    '不能用间隔变化推断具体疾病。{source}'
    'interpretation {finding}'
    'factors 只写一句，以“睡眠不足、压力或咖啡因可能”开头，说明对心跳感受的影响，'
    '以“，仅凭这段记录无法确定原因。”结尾，不另行推断因果。'
    'daily 先给一个作息、睡眠或减少咖啡因的具体建议，再用“记下”提示记录心慌发生的时间、持续多久和当时的活动。'
    'follow_up 明确说若心慌反复或越来越频繁，应带记录看医生。说明医生可考虑心电图或动态心电图，解释它能帮助弄清什么。'
)


def has_markers(metrics):
    return bool(metrics.get('s_beats') or metrics.get('v_beats'))


def advice_prompt(metrics):
    # Include only the applicable instructions. Naming an excluded finding even
    # in a prohibition can lead to a negative claim about it in the response.
    source = {
        '公开回放': '公开回放仅供教学，只描述一般含义，不称呼你或您，不把结果归给读者。',
        '模拟': '首段须写明模拟信号不能代表个人情况。',
        '实采': '这是短时实采记录，只解释本次观察的范围和局限。',
    }[metrics['source']]
    if has_markers(metrics):
        finding = ('用“可能有早搏”开头，解释心脏比预期提前跳动。说明有人觉得漏跳或突然重跳一下，'
                   '个体差异用“也有人没有明显感觉”表述，避免绝对化措辞。说明仅凭短时记录无法判断严重程度。')
    else:
        finding = ('只定性说明心跳间隔的变化和短时观察的局限，不能用这段记录判断长期情况。'
                   '全文不列举任何疾病或异常心搏的名称，包括否定和排除的说法。')
    return PROMPT.format(source=source, finding=finding)


SECTIONS = (('interpretation', '可能是什么情况'), ('factors', '可能的诱因'),
            ('daily', '现在怎么做'), ('follow_up', '什么时候就医'))
# Measurements and counts are rendered locally. Reject diagnostic, medication,
# emergency or reassurance claims in every field, including the follow-up.
UNSAFE = re.compile(
    r'模型|算法|原库|数据库|标注|误判|误报|准确率|复核|核对|逐搏|原图|分类|波形|数据集|参考值对比|'
    r'(?<!不能)(?<!无法)确诊|诊断为|认定|证实|肯定|一定是|患有|(?<!也)就是|导致了|毫无|完全正常|心脏正常|健康无|没事|放心|'
    r'没有风险|无风险|低风险|高风险|危险性|无害|良性|恶性|无大碍|不严重|不必|不需|无需|不用|不宜就医|'
    r'不建议|别去|推迟|等待|拖延|暂缓|自行|救护|急救|急诊|胸痛|晕厥|呼吸困难|'
    r'用药|药|剂量|处方|治疗|手术|服用|服下|停服|口服|注射|吃|阿司匹林|安定片|补充剂|停用|'
    r'心梗|心肌|冠心|房颤|心衰|室速|心脏病|心脏骤停|猝死|休克|必须|立即|禁止|'
    r'多喝咖啡|多喝浓茶|增加咖啡|剧烈|跑步|锻炼|饮酒|酒精|吸烟|熬夜到|憋气|屏气|节食|禁食|'
    r'[零二三四五六七八九十百千万两]+[次搏对秒片粒毫克]|百分之'
)


def advice_text(result, metrics):
    """Validate four educational paragraphs before passing plain text to the UI."""
    if not isinstance(result, dict) or set(result) != {key for key, _ in SECTIONS}:
        raise ValueError('invalid advice shape')
    for sentence in result.values():
        if (not isinstance(sentence, str) or not re.fullmatch(r'[\u4e00-\u9fff，。、；：？（）]{10,110}', sentence)
                or UNSAFE.search(sentence) or (metrics['source'] == '公开回放' and re.search('你|您', sentence))):
            raise ValueError('invalid advice')
    finding, factors, daily, follow = (result[k] for k, _ in SECTIONS)
    marked = has_markers(metrics)
    if (not re.search('心跳|心搏|间隔|心率|节律|异位|早搏|模拟|模型', finding)
            or (metrics['source'] == '模拟' and '模拟' not in finding)
            or (marked and ('早搏' not in finding or not re.search('疑似|可能|考虑', finding)
                            or not re.search('提前|早跳|抢先|早了', finding)))
            or (not marked and any(re.search('异位|早搏', line) for line in result.values()))
            or not re.search('可能|有时|或许|有关', factors)
            or not re.search('不能|无法|不足以|不代表|难以|不可确定|没法|并非|不等于|尚不|未必', factors)
            or not re.search('作息|入睡|睡眠|睡觉|起床|早睡|睡前|放松|就寝|咖啡|浓茶|休息', daily)
            or re.search('波形|信号|质量|少睡|晚睡|增加摄入|通宵|多饮|大量喝', daily)
            or not re.search('记下|记录|记好|记住|记一记|写下', daily)
            or not re.search('时间|持续|多久|活动|做什么', daily)
            or not re.search('反复|频繁|多次|经常|频率|加重|越来越|频发', follow)
            or ('医生' not in follow and '医师' not in follow)
            or '心电图' not in follow):
        raise ValueError('unexpected advice topic')
    return '\n\n'.join(title+'　'+result[key] for key, title in SECTIONS)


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


class InvalidAdvice(ValueError):
    """The provider responded, but the content cannot be shown safely."""


def recommend(config, metrics):
    url, model, key = config
    target = urlsplit(url)
    body = dict(model=model, messages=[
        dict(role='system', content=advice_prompt(metrics)),
        dict(role='user', content=json.dumps(metrics, ensure_ascii=False))])
    if target.hostname == 'api.deepseek.com':
        body.update(thinking={'type':'disabled'}, response_format={'type':'json_object'},
                    temperature=0, max_tokens=650)
    client = HTTPSConnection(target.hostname, target.port or 443, timeout=20)
    try:
        client.request('POST', target.path, json.dumps(body).encode(),
                       {'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError({401:'密钥无效', 402:'余额不足', 403:'服务拒绝访问', 429:'请求过于频繁'}.get(
                reply.status, '服务返回错误'))
        raw = reply.read(65537)
        try:
            if len(raw) > 65536:
                raise ValueError('返回过长')
            content = json.loads(raw)['choices'][0]['message']['content']
            if not isinstance(content, str):
                raise ValueError('invalid content')
            return advice_text(json.loads(content), metrics)
        except (LookupError, ValueError, TypeError, RecursionError):
            raise InvalidAdvice('在线回复未通过校验') from None
    finally:
        client.close()


PROVIDER_ERRORS = (HTTPException, LookupError, ValueError, TypeError, OSError, RecursionError)


SCOPE = 'patient-v3'


def coaching(info, kind, consent=False, target=None, *, record_id='', online=True):
    """Only the public catalog route may opt in to educational case review."""
    src = info.get('public_source')
    public = kind == 'public' and bool(src)
    if not public and (kind not in ('real', 'sim', 'flat') or src):
        return dict(mode='本地解读', text='回放仅用于学习，不提供个人健康判断。', provider=None)
    seconds = info.get('seconds', info['ticks']/10)
    quality = info['quality']
    usable = seconds*quality
    stats = info['stats']
    rate = stats['mean_rate_bpm']
    real = kind == 'real'
    mode = '本地解读'
    context = ('短时初筛不能排除心脏疾病，以下建议不提供诊断。' if real
               else '模拟记录，仅供健康教育，不提供诊断。')
    care = FOLLOW_UP+'\n'+URGENT
    if public:
        context = '公开回放，仅解释这类情况，不代表你的健康状况。'
        care = URGENT
    if rate is None or usable < 10 or quality < .8 or stats.get('intervals', 0) < 5:
        return dict(mode=mode, text=context+'\n本次信息有限，暂不提供在线建议。\n'+care, provider=None)
    advice = LOCAL_ADVICE
    config = configuration() if online else None
    pairs = stats['successive_pairs']
    metrics = dict(source='实采' if real else '模拟', seconds=round(seconds, 1),
                   usable_seconds=round(usable, 1), quality_percent=round(quality*100),
                   mean_bpm=round(rate, 1), rr_pairs=pairs,
                   rr_over_50ms=round((stats['prr50_percent'] or 0)*pairs/100))
    if real or public:
        counts = info['counts']
        metrics.update(classified=sum(counts[k] for k in 'NSV'), s_beats=counts['S'], v_beats=counts['V'])
        if public:
            metrics['source'] = '公开回放'
            if not metrics['classified']:
                return dict(mode=mode, text=context+'暂未完成分类。', provider=None)
        if counts['S'] or counts['V']:
            advice = ('这段记录可能有早搏，也就是心脏提前跳了一下。有些人会觉得漏跳了一拍，也有人没有感觉。'
                      '仅凭短时记录不能判断原因或严重程度。\n'+LOCAL_ADVICE)
            care = '心慌反复或越来越频繁时，请带记录就医，医生可评估是否需要做动态心电图。\n'+URGENT
        elif not public and (rate < 60 or rate > 100):
            care = '若在安静休息时仍反复出现类似心率，请咨询医生。\n'+care
    extra = dict(provider=None, hint='云端暂未为此账号启用在线解读。' if os.getenv('ECG_DEPLOYMENT')=='cloud' else '可在电脑启动窗口下方设置 AI 解读。')
    if config:
        url, model, _ = config
        binding = hashlib.sha256(json.dumps([SCOPE, record_id, url, model, metrics]).encode()).hexdigest()
        extra = dict(provider=urlsplit(url).netloc, model=model, scope=SCOPE, target=binding, metrics=metrics)
        if consent and target != binding:
            mode = '本地解读（配置或指标已变化，请重新打开报告）'
            extra = dict(provider=None)
        elif consent:
            try:
                advice = recommend(config, metrics)
                mode = 'AI 辅助解读'
                care = URGENT
            except InvalidAdvice:
                mode = '本地解读（在线回复未通过校验）'
            except PROVIDER_ERRORS:
                mode = '本地解读（在线服务暂不可用）'
    return dict(mode=mode, text='\n\n'.join((context, advice, '就医提醒　'+care)), **extra)
