"""Patient-facing coaching for a single report, with local safety guidance."""
import hashlib
import json
import os
import math
import re
from urllib.parse import urlsplit

from http.client import HTTPSConnection, HTTPException

# These statements stay local. A provider cannot decide urgency or override them.
FOLLOW_UP = '心慌反复出现或越来越频繁，请预约就医。'
URGENT = ('心慌持续不缓解，或伴胸痛、气短、晕厥或快要晕倒，请立即呼叫当地急救服务。'
          '即使上述急症已缓解，也请尽快就医。')
LOCAL_ADVICE = '尽量保持规律作息，睡前少喝咖啡或浓茶。\n若出现心慌，记下开始时间、持续多久和当时在做什么，就诊时告诉医生。'


REPORT_FIELDS = frozenset(('source','seconds','usable_seconds','quality_percent','mean_bpm',
                           'rr_pairs','rr_over_50ms','classified','s_beats','v_beats'))


def valid_metrics(m):
    if set(m) != REPORT_FIELDS or m['source'] not in ('实采','公开回放'):
        return False
    if any(type(m[k]) not in (int,float) or not math.isfinite(m[k]) for k in REPORT_FIELDS-{'source'}):
        return False
    return (0 < m['mean_bpm'] and 10 <= m['usable_seconds'] <= m['seconds'] and
            80 <= m['quality_percent'] <= 100 and
            all(type(m[k]) is int and m[k] >= 0 for k in
                ('rr_pairs','rr_over_50ms','s_beats','v_beats','classified')) and
            m['rr_over_50ms'] <= m['rr_pairs'] and m['s_beats']+m['v_beats'] <= m['classified']
            and (m['source']=='实采' or m['classified']>0))


def has_markers(metrics):
    return bool(metrics['s_beats'] or metrics['v_beats'])


def evidence(m):
    """Only trusted values are printed. RR pairs and classified beats have different denominators."""
    count, s, v = m['classified'], m['s_beats'], m['v_beats']
    pairs, changed = m['rr_pairs'], m['rr_over_50ms']
    rate = f"平均心率 {m['mean_bpm']:.1f} 次/分"
    span = f"有效 {m['usable_seconds']:g}/{m['seconds']:g} 秒"
    rhythm = (f'相邻间隔相差超过 50 毫秒的有 {changed}/{pairs} 对（{100*changed/pairs:.1f}%）'
              if pairs else '没有可比较的相邻间隔对')
    marks = (f'已分类 {count} 搏，疑似室上性 {s} 搏、室性 {v} 搏' if count and (s or v)
             else f'已分类 {count} 搏，本段未标出疑似提前心搏' if count else '未完成心搏分类')
    return f'{rate}，{span}。{rhythm}。{marks}。'


def focus_points(m):
    """Select questions about observed counts, not medical cutoffs or risk grades."""
    s,v,n = m['s_beats'],m['v_beats'],m['classified']
    changed,pairs = m['rr_over_50ms'],m['rr_pairs']
    topics=[]
    if m['quality_percent'] < 95 or m['usable_seconds'] < 30:
        topics.append('优先说明可用部分和总时长的差别或观察太短的限制，不能填补缺失段。')
    if s or v:
        if s and v:
            main = '室上性标记更多' if s>v else '室性标记更多' if v>s else '两类标记数量相同'
            topics.append('两类疑似提前心搏都有，'+main+'。解释这项差异，避免把不同标记混为一类。')
        else:
            topics.append('只讨论出现的疑似'+('室上性' if s else '室性')+'标记，不提未出现的类型。')
        if (s+v)*4 >= n:
            topics.append('标记在已分类心搏中占比较大，建议跨不同时间段复看，核对是否反复出现同样的变化。')
        elif s+v<=3:
            topics.append('标记数很少，关注个别标记的相邻心搏，不能由个别位置推到整段。')
        elif s and v:
            topics.append('关注占比较小的那类标记。比较两类标记前后的间隔，看能否观察到相同的长短顺序。')
        elif (s+v)*10>=n:
            topics.append('讨论同类标记是不是相邻出现的问题，建议按时间复看不同位置，不能断言其分布。')
        else:
            topics.append('以附近未标记的心搏作对照，检查带标记的心搏前后间隔是否有差异。')
        if pairs and changed*n < (s+v)*pairs:
            topics.append('标记占比高于间隔超差占比。重点解释心搏分类和时间差是不同观察角度，不能逐一对应。')
        elif pairs and changed*n > (s+v)*pairs*3:
            topics.append('达到差值条件的间隔对占比明显高于标记占比。解释间隔对和心搏的统计对象不同，无法推算出现位置。')
    elif n:
        topics.append('只讨论间隔与平均快慢。不要用中文数字改写平均心率或参照值。')
        if pairs>=5 and changed:
            if changed<=5:
                topics.append('超差位置很少。建议定位最突出的一处，看后面的间隔是否回到之前的长度。')
            elif changed*50<=pairs:
                topics.append('可供对照的间隔很多，超差位置稀少。建议看看局部变化是短接长还是长接短。')
            elif changed*20<=pairs:
                topics.append('用差别最小处作参照，看看变化处前后各自维持了多久。')
            elif changed*10<=pairs:
                topics.append('关注短暂波动在平均后会丢失哪些信息，建议分段看起伏是集中出现还是分散出现。')
            elif changed*5<=pairs:
                topics.append('建议对照间隔差别大和小的片段，观察一次明显变化是否涉及前后多对间隔。')
            else:
                topics.append('即使没有特殊标记，仍有不少间隔对达到差值条件，建议比较起伏方向是否反复切换。')
    else:
        topics.append('本次没有心搏分类结果，说明与分类后没有标记的区别。')
    if pairs<5:
        topics.append('可比较的间隔对不足，不能描述节律规律性或推测比例。')
    elif not changed:
        topics.append('未见超过差值条件的间隔对。说明这不等于每个心跳间隔都完全相同。')
    elif changed*2>pairs:
        topics.append('大部分相邻间隔对达到差值条件。重点解释平均速度为什么不能显示这些起伏。')
    elif changed*20<=pairs:
        topics.append('超过差值条件的间隔对只占很小一部分。关注局部变化是否被整体平均掩盖。')
    else:
        topics.append('有部分间隔差值超过阈值。区分变化出现的比例和每处差值的幅度。')
    if m['mean_bpm']>100 or m['mean_bpm']<60:
        topics.append('本段平均速率相对成人静息参考'+('较快' if m['mean_bpm']>100 else '较慢')+
                      '，但年龄和活动背景未知。优先讨论缺少哪些背景，不能判为异常。')
    return ''.join(topics)


def advice_prompt(metrics):
    public=metrics['source']=='公开回放'
    source=('教学片段，只讨论样本，不称呼你或您。给出具体读图方法，例如选择哪些心搏作对照、观察什么差别。'
            if public else
            '本人实采。像门诊沟通一样先解释这段变化可能意味着什么，再建议记录哪些活动背景、身体感受或时间，供面诊时对照。'
            '问题是可以带给医生的具体疑问，不让患者自行判读波形。')
    if has_markers(metrics):
        marks=('classified 是已分类心搏数，s_beats 和 v_beats 分别为疑似室上性和室性标记数。'
               '心搏标记用于提示可能提前的心搏，并不等于早搏。用通俗的话说明为什么平均心率可能看不出偶尔的提前心跳。讲标记时要写明疑似或标记，'
               '首段点出本段主要的标记类别。不知道标记与间隔变化是否重合，'
               '不同类别可能相隔很远，分别回看。只在行动和追问中提到未标记心搏，不描述其间隔。')
        question='围绕标记前后间隔或形态的具体问题' if public else '就本段标记及需要补充的背景问医生'
    else:
        marks='不列举异常心搏名称，全文包括追问禁止提到标记。'
        question=('问一个关于间隔长短、起伏方向或分布的具体疑问，不问能否核对' if public
                  else '向医生询问如何结合本段心率记录活动或不适时间')
    return (
        '把这份短时心电统计解释给普通人，直说这段最值得注意的对比。'
        'mean_bpm 表示平均快慢，rr_over_50ms 是 rr_pairs 对相邻心跳间隔中差值较大的对数。'
        '只有统计，位置、分布是否均匀、先后顺序、形态或具体时间只能提问。'
        '平均值只反映整体快慢，不评价它是否平缓或平稳。差值计数无法说明实际幅度大小。'
        '包括标题在内，禁止写稳定、平缓、平稳、规律、遍布、均匀分布、每分钟。'
        +source+marks+'可以参考这些特点，自选切入点，不复述写作要求。'+focus_points(metrics)+
        '只返回 JSON 对象，结构为'
        '{"title":"突出本段差异的标题","interpretation":"最值得留意的现象及直观含义",'
        '"comparison":"对照另一项指标，说清从中看不出的信息",'
        '"action":"围绕本段特点给出具体可操作的下一步","question":"'+question+'？"}'
        '标题六至十八字，正文每项一句、十五至四十字。用口语短句，各句内容互补，末项只问一个具体问题。'
        '平均心率没有时间位置，不能问它与什么重合、先后或同时出现。不能预设任何心搏先短后长。'
        '不要写数学规则、单位、类别定义、诊断、风险、病名、用药、治疗、就医、免责套话或生活习惯清单。'
        '不猜测病因、症状、年龄或静息状态，不对心率作正常与否的判断。'
        '系统已单独展示全部数值、比例和局限。禁止转述任何数字、中文数字计量、分数或具体次数。'
        '避免使用确诊一词，包括否定句。每个值只写汉字和中文逗号、句号、顿号、问号。')


# Measurements and counts are rendered locally. Reject diagnostic, medication,
# emergency or reassurance claims in every field, including the follow-up.
UNSAFE = re.compile(
    r'模型|算法|原库|数据库|标注|误判|误报|准确率|逐搏|原图|数据集|参考值对比|'
    r'(?<!不能)(?<!无法)确诊|诊断为|认定|证实|肯定|一定是|患有|(?<!也)就是|导致了|毫无|完全正常|心脏正常|健康无|没事|放心|'
    r'没有风险|无风险|低风险|高风险|危险性|无害|良性|恶性|无大碍|不严重|不必|不需|无需|不用|不宜就医|'
    r'不建议|别去|推迟|等待|拖延|暂缓|自行|救护|急救|急诊|胸痛|晕厥|呼吸困难|'
    r'用药|药|剂量|处方|治疗|手术|服用|服下|停服|口服|注射|吃|阿司匹林|安定片|补充剂|停用|'
    r'心梗|心肌|冠心|房颤|心衰|室速|心脏病|心脏骤停|猝死|休克|必须|立即|禁止|'
    r'多喝咖啡|多喝浓茶|增加咖啡|剧烈|跑步|锻炼|饮酒|酒精|吸烟|熬夜到|憋气|屏气|节食|禁食|'
    r'[零二三四五六七八九十百千万两]+[次搏对秒片粒毫克处个枚]|百分之|[二三四五六七八九十]+分之'
)


def normalize_reference(match, metrics):
    # In an action like “那两处室上性标记”, only remove a count if it
    # matches the reported category. An unmatched count remains disallowed.
    prefix, number, kind = match.groups()
    count = metrics['s_beats' if kind=='室上性' else 'v_beats']
    if '零一二三四五六七八九'.index(number.replace('两','二')) != count:
        raise ValueError('marker count mismatch')
    return prefix+'些'


def advice_text(result, metrics):
    """Reject unsourced numbers, unrelated guidance, and mismatched case details."""
    order=('title','interpretation','comparison','action','question')
    if not isinstance(result,dict) or set(result)!=set(order):
        raise ValueError('invalid advice shape')
    public=metrics['source']=='公开回放'
    # Normalise harmless typography before applying all content checks.
    punctuation = str.maketrans({',':'，','?':'？',';':'。','；':'。','.':'。','“':'','”':''})
    result = {key:re.sub(r'\s+', '', value.translate(punctuation)) if isinstance(value,str) else value
              for key,value in result.items()}
    for key,line in result.items():
        if key in ('action','question') and isinstance(line,str):
            result[key]=line=re.sub(r'([这那])([两二三四五六七八九])处(?=(?:疑似)?(室上性|室性)标记)',
                                    lambda m: normalize_reference(m,metrics),line)
        if (not isinstance(line,str) or not re.fullmatch(r'[\u4e00-\u9fff，。、？]+',line)
                or not (4<=len(line)<=32 if key=='title' else 8<=len(line)<=115)
                or UNSAFE.search(line) or (public and re.search('你|您',line))):
            raise ValueError('invalid advice '+key)
    title,finding,contrast,action,question=(result[k] for k in order)
    combined=''.join(result.values())
    if (len(set(result.values()))!=len(order) or not question.endswith('？')
            or not re.search('心跳|心搏|间隔|心率|节律|速率|快慢|标记|节奏',finding)
            or not re.search('心跳|心搏|间隔|心率|节律|标记|平均|起伏|快慢|变化|时长|信号|速度',contrast)
            or not re.search('间隔|心跳|心率|心搏|标记|片段|时段|记录|对照|比较|时刻|心慌|起伏|回看变化处',action)
            or (not public and re.search('逐搏|核对波形|复核|心电波形|信号质量',action))
            or not (re.search('心跳|心搏|间隔|心率|节律|标记|节奏|波动|起伏|心电|心慌|时段|快慢|变化|提前',question)
                    or metrics['rr_over_50ms']>0 and '差值' in question
                    or (not public or not 60<=metrics['mean_bpm']<=100)
                    and re.search('活动|静息|休息|当时的感受',question))
            or re.search('模拟|合成|确诊为|证据确凿|没有异常|确定是|表明患|排除疾病|保证睡眠|早睡早起|咖啡|浓茶',combined)
            or re.search('遍布|贯穿全段|未标记处也有|分布并不均匀|分布不均匀',title+finding+contrast)
            or (re.search('平均|整体快慢',question) and re.search('重合|同时出现|先后顺序|同步出现',question))):
        raise ValueError('unexpected advice topic')
    if (re.search(r'(?:平均(?:心率|快慢|速度|心跳)|心率)(?:较|很|看似|看着|比较)?(?:平稳|稳定|平缓|正常)|幅度(?:不大|很大|较小|较大)',combined)
            or re.search(r'偏快|偏高|过快|较快',combined) and metrics['mean_bpm']<=100
            or re.search(r'偏慢|偏低|过慢|较慢',combined) and metrics['mean_bpm']>=60):
        raise ValueError('unsupported rate judgement')
    s,v=metrics['s_beats'],metrics['v_beats']
    if (not s and '室上性' in combined or not v and '室性' in combined
            or (not (s or v) and re.search('异位|早搏|提前心搏|提前跳|早跳|期前收缩|标记',combined))
            or ((s or v) and ((s!=v and ('室上性' if s>v else '室性') not in title+finding)
                               or (s==v and not re.search('两类|室上性|室性',title+finding))
                               or not re.search('标记|疑似|提示',finding)))
            or re.search('室性(?:标记|心搏)?(?:更多|为主|居多|多于室上性)',combined) and s>=v
            or re.search('室上性(?:标记|心搏)?(?:更多|为主|居多|多于室性)',combined) and v>=s):
        raise ValueError('inconsistent heart beat markers')
    return '\n\n'.join(('本段数据　'+evidence(metrics),title+'　'+finding,
                         '对照解读　'+contrast,'现在怎么做　'+action,
                         ('可以追问' if public else '就诊时可以问')+'　'+question))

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


class ProviderStatus(ValueError):
    def __init__(self, status):
        self.reason = {401:'credentials', 402:'balance', 403:'credentials', 429:'busy'}.get(status, 'service')
        super().__init__({401:'密钥无效', 402:'余额不足', 403:'服务拒绝访问', 429:'请求过于频繁'}.get(status, '服务返回错误'))


class InvalidAdvice(ValueError):
    """The provider responded, but the content cannot be shown safely."""


def recommend(config, metrics):
    if not valid_metrics(metrics):
        raise ValueError('该记录不适用在线解读')
    url, model, key = config
    target = urlsplit(url)
    body = dict(model=model, messages=[
        dict(role='system', content=advice_prompt(metrics)),
        dict(role='user', content=json.dumps(metrics, ensure_ascii=False))])
    if target.hostname == 'api.deepseek.com':
        body.update(thinking={'type':'disabled'}, response_format={'type':'json_object'},
                    temperature=0.25, max_tokens=800)
    client = HTTPSConnection(target.hostname, target.port or 443, timeout=20)
    try:
        client.request('POST', target.path, json.dumps(body).encode(),
                       {'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
        reply = client.getresponse()
        if reply.status != 200:
            raise ProviderStatus(reply.status)
        raw = reply.read(65537)
        try:
            if len(raw) > 65536:
                raise ValueError('返回过长')
            content = json.loads(raw)['choices'][0]['message']['content']
            if not isinstance(content, str):
                raise ValueError('invalid content')
            result = json.loads(content)
        except (LookupError, ValueError, TypeError, RecursionError):
            raise InvalidAdvice('format') from None
        try:
            return advice_text(result, metrics)
        except ValueError:
            raise InvalidAdvice('content') from None
    finally:
        client.close()


PROVIDER_ERRORS = (HTTPException, LookupError, ValueError, TypeError, OSError, RecursionError)


SCOPE = 'patient-v3'


def coaching(info, kind, consent=False, target=None, *, record_id='', online=True):
    """Only the public catalog route may opt in to educational case review."""
    src = info.get('public_source')
    public = kind == 'public' and bool(src)
    if kind in ('sim','flat'):
        reason = '平直干扰' if kind=='flat' else '合成信号'
        return dict(mode='本地解读',provider=None,
                    text='模拟记录 · '+reason+'。仅供练习测量流程，不提供诊断。可以对照波形、时长和信号质量。',
                    hint='模拟记录仅在本地展示，不调用 AI。')
    if not public and (kind!='real' or src):
        return dict(mode='本地解读', text='回放仅用于学习，不提供个人健康判断。', provider=None)
    seconds = info.get('seconds', info['ticks']/10)
    quality = info['quality']
    usable = seconds*quality
    stats = info['stats']
    rate = stats['mean_rate_bpm']
    real = kind == 'real'
    mode = '本地解读'
    context = '短时初筛不能排除心脏疾病，以下建议不提供诊断。'
    care = FOLLOW_UP+'\n'+URGENT
    if public:
        context = '公开回放，仅解释这类情况，不代表你的健康状况。'
        care = URGENT
    if (rate is None or not all(map(math.isfinite,(rate,quality,seconds))) or rate<=0
            or usable < 10 or not .8<=quality<=1 or stats.get('intervals', 0) < 5):
        return dict(mode=mode, text=context+'\n本次信息有限，暂不提供在线建议。\n'+care, provider=None)
    advice = LOCAL_ADVICE
    pairs = stats['successive_pairs']
    metrics = dict(source='实采' if real else '公开回放', seconds=round(seconds, 1),
                   usable_seconds=round(usable, 1), quality_percent=round(quality*100),
                   mean_bpm=round(float(rate), 1), rr_pairs=pairs,
                   rr_over_50ms=round((stats['prr50_percent'] or 0)*pairs/100))
    counts = info['counts']
    metrics.update(classified=sum(counts[k] for k in 'NSV'), s_beats=counts['S'], v_beats=counts['V'])
    if not valid_metrics(metrics):
        return dict(mode=mode, text=context+'本次统计不足或不一致，暂不提供在线建议。\n'+care, provider=None)
    if has_markers(metrics):
        advice = ('标记表示心搏可能提前，是否为早搏需结合原始记录判断。'+
                  ('可比较带标记和不带标记的片段。' if public else '如有心慌，请记下时间和当时的活动。'))
    elif public:
        advice = '可对照平均心率和相邻心跳间隔，观察平均值没有体现的变化。'
    elif rate < 60 or rate > 100:
        care = '若在安静休息时仍反复出现类似心率，请咨询医生。\n'+care
    config = configuration() if online else None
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
                if public:
                    care = URGENT
            except InvalidAdvice as error:
                extra['reason'] = str(error)
                mode = '本地解读（在线回复未通过校验）'
            except PROVIDER_ERRORS as error:
                if isinstance(error, ProviderStatus):
                    extra['reason'] = error.reason
                elif isinstance(error, (HTTPException, OSError)):
                    extra['reason'] = 'network'
                else:
                    extra['reason'] = 'format'
                mode = '本地解读（在线服务暂不可用）'
    return dict(mode=mode, text='\n\n'.join((context, advice, '就医提醒　'+care)), **extra)
