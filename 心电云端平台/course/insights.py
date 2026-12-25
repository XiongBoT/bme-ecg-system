"""Patient-facing coaching for a single report, with local safety guidance."""
import hashlib
import json
import os
import math
import re
from typing import NamedTuple
from urllib.parse import urlsplit

from http.client import HTTPSConnection, HTTPException

# These statements stay local. A provider cannot decide urgency or override them.
FOLLOW_UP = '心慌反复出现、比以前更频繁，或一次持续好几分钟，请预约就医。'
URGENT = ('心慌持续不缓解，或伴胸痛、气短、晕厥或快要晕倒，请立即呼叫当地急救服务。'
          '即使上述急症已缓解，也请尽快就医。')
LOCAL_ADVICE = '若出现心慌，记下开始时间、持续多久和当时在做什么，就诊时带上本人的心电记录。'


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


class CareContext(NamedTuple):
    focus: str
    action_topic: str
    visit_topic: str


def care_context(m):
    """Pick one useful follow-up, never a clinical severity or diagnosis."""
    if m['usable_seconds'] < 30:
        return CareContext(
            '有效片段很短。若有心慌，关键是这几秒是否正好记录到了不适。',
            '记下心慌的起止时间和测量时间，便于医生核对',
            '心慌比记录持续得久时，怎样才能记录到完整过程')
    if m['quality_percent'] < 95:
        return CareContext(
            '有一部分信号未计入分析。如果不适出现在那段时间，汇总可能反映不出来。',
            '记下心慌发生时间和当时的活动，带完整记录给医生',
            '怎样补充心慌时缺少的心电信息')
    if not 60 <= m['mean_bpm'] <= 100:
        direction = '高于' if m['mean_bpm'] > 100 else '低于'
        return CareContext(
            f'平均心率{direction}多数成人的静息参考范围。需要区分当时是在休息、睡眠还是活动。',
            '记下心慌时是在休息还是活动，以及持续多久',
            '如果安静时也反复出现类似心率，就诊时需要提供哪些记录')
    if not m['classified']:
        return CareContext(
            '这次能估算平均心率，无法分辨每次心跳的类型。医生可以结合原始心电图判断。',
            '记下不适的时间，带上原始心电记录给医生',
            '判断心慌的原因还需要补充哪些信息')
    if m['rr_pairs'] >= 5 and 2*m['rr_over_50ms'] > m['rr_pairs']:
        return CareContext(
            '这段心跳间隔长短不一，间隔变化的次数不能当成发作次数。若有心慌，留意是短暂一下还是持续一阵。',
            '记下每次心慌持续多久，是突然开始还是慢慢出现',
            '医生怎样判断心慌和心跳间隔变化是否有关')
    if has_markers(m):
        return CareContext(
            '这里数的是单个心跳，不能按发作次数理解。要判断是否有关，医生需要对照心慌时段的心电图。',
            '记下心慌发生的时间、持续多久，是突然一下还是连续一阵，带本人的心电记录就诊',
            '如果心慌转眼就过去，普通心电图没有捕捉到时，是否需要动态心电图')
    if m['rr_pairs'] < 5:
        return CareContext(
            '可比较的心跳间隔太少，无法看清节奏如何变化。若有心慌，留意测量是否覆盖不适的时段。',
            '记下心慌的时间、持续多久和测量时间',
            '心慌时怎样留下更完整的心电记录')
    return CareContext(
        '测量时有没有心慌很重要。如果不适发生在记录之外，这段心电图无法说明当时的情况。',
        '记下心慌是在测量时还是其他时间出现，以及当时在做什么',
        '心慌反复出现但测量时没有不适，是否需要更长时间的心电监测')


def patient_guide(m):
    """A local reading of the same rounded values shown at consent."""
    count = m['classified']
    marked = m['s_beats'] + m['v_beats']
    if marked:
        finding = f'已分类的 {count} 次心跳中，有 {marked} 次被标为可能提前。'
    elif count:
        finding = f'已分类的 {count} 次心跳中，未标出疑似提前的心跳。'
    else:
        finding = '本次测到了平均心率，未完成心跳分类。'
    return dict(finding=finding, focus=care_context(m).focus,
                summary=f"有效 {m['usable_seconds']:g} 秒 · 平均心率 {m['mean_bpm']:.1f} 次/分")


def focus_points(m):
    """Describe the available evidence without assigning a diagnosis or severity."""
    s,v = m['s_beats'],m['v_beats']
    if s or v:
        kind = '室性提示较多' if v>s else '室上性提示较多' if s>v else '两类提示一样多'
        finding = (
            's_beats和v_beats是疑似提前心跳的筛查计数，本段'+kind+'。不复述分类术语。'
            '直说有些心跳可能提前，医学上叫早搏。讲清楚感觉是怎么来的，别只列现象。'
            '首段必须写明可能或提示，不能把提示说成已发生的疾病。标题不要直接使用病名。'
            '解释为什么平均心率不能说明个别心跳或严重程度，需要医生结合原始心电图和症状判断。')
    elif not m['classified']:
        finding = '本次未完成心搏分类。只解释心率与短时记录的局限，不推测心搏种类或疾病。'
    elif m['source']=='公开回放':
        # This is a comparison of counted pairs, never a clinical cutoff.
        pairs, changed = m['rr_pairs'], m['rr_over_50ms']
        finding = (
            '这段教学记录只解释心跳间隔和平均心率。统一使用“心跳间隔”，不要使用“相邻间隔”等技术用语。'
            '不写具体感觉或推测心跳种类。'
            'rr_over_50ms是rr_pairs中间隔差超过统计界限的对数，不能当作发作次数。'
            '不评价快慢是否合适，不用偏慢、偏快、较慢、较快、稳定或幅度大小之类的判断。'
            '不猜测变化出现的顺序。标题要对应这段记录能回答的问题。'
            '行动建议中不要提及样本、示例、回放或教学材料，即使是否定句也不提。'
            '就诊材料只写本人的心电记录或本人记下的症状。')
        if pairs>=5 and changed:
            if changed*10<pairs:
                finding += '只有少数间隔对超过统计界限。解释短时记录的局限，不说全段心跳忽快忽慢。'
            elif changed*2<=pairs:
                finding += '部分间隔对超过统计界限。解释为什么平均快慢看不出每次心跳之间的时间差。'
            else:
                finding += '超过一半的间隔对超过统计界限。解释为什么这不能说明变化会持续多久。'
    else:
        finding = '本次没有特定心搏提示。只解释心跳间隔和整体快慢，不提分类、病名或异常心搏。'
    if m['quality_percent']<95 or m['usable_seconds']<30:
        finding += '说明能参考的时间有限，不能推断未记录的情况。'
    if not 60<=m['mean_bpm']<=100:
        finding += '平均心率受年龄及当时活动影响。建议记下当时在休息还是活动，不假设静息。'
    if m['rr_pairs']<5 or not m['rr_over_50ms']:
        finding += '没有足够依据描述心跳间隔明显变化。'
    elif m['rr_over_50ms']*2>m['rr_pairs']:
        finding += '相邻心跳间隔有变化，单凭变化次数无法知道原因。'
    return finding


def daily_topics(m):
    # Choose educational examples, never infer an actual trigger or habit.
    if m['quality_percent'] >= 95 and m['usable_seconds'] >= 30:
        if not 60 <= m['mean_bpm'] <= 100:
            return {'activity'}
        if has_markers(m):
            return {'drink', 'sleep'}
    return {'sleep'}


def daily_topic(m):
    sleep = '若最近常晚睡，设定睡前提醒，到点放下手机，尽量固定上床时间'
    topics = daily_topics(m)
    if 'activity' in topics:
        return ('只写一个以若开头的日常建议。若平时留意心率，把安静休息时和刚活动后的数值分开记录。'
                '不要安排运动或要求复测')
    if 'drink' in topics:
        return ('写两个独立的条件句，用句号分开。如果平时喝咖啡后容易心慌，把下午那杯咖啡换成白水。'
                +sleep+'。每句都用如果或若开头，只谈符合自身习惯时能试的改变')
    return '只写一个以若开头的具体作息建议，例如'+sleep+'。不暗示作息与这段心电有因果关系'


def advice_prompt(metrics):
    context = care_context(metrics)
    if has_markers(metrics):
        interpretation = ('用两三句说清可能的早搏。心跳提前后，到下一跳的间隔可能稍长，'
                          '接下来那一跳会显得更有力，有人因此觉得像漏跳了一拍。用一般情形解释，'
                          '不能声称看到了这种先后顺序，不能说心脏停了')
    elif not metrics['classified']:
        interpretation = '解释只能看到一段时间的平均快慢，不推断心跳类型或症状'
    else:
        interpretation = '用日常语言解释心跳间隔和记录时长的局限，不要举例描述感受或推断症状'
    source = ('这是公开教学样本，解释同类情况。不称呼你或您，不把样本当作读者的检查结果。就诊时只能建议带本人的心电记录，不能带这份教学样本。'
              if metrics['source']=='公开回放' else
              '这是本人的记录。针对本人给出下一步，不假设已有不适。')
    return (
        '用心内科门诊给普通人解释报告的口吻，简短、具体，不自称医生。'
        +source+focus_points(metrics)+
        '只有一次短时心电汇总，没有波形或病史。不要分级、确诊、断言病因或严重性。'
        '不讨论心搏分类、标记、时间位置、比例和算法，不让读者自己读图。'
        '不要说心率正常、平稳或没有问题。不能据此推测全天发作频率。'
        '标题和解释要能一起回答读者的问题。直接解释，不用这份汇总提示之类的开场。'
        '不要把单个心跳或间隔变化说成发作次数，不猜测发作频率。'
        '没有任何生活习惯信息。仅在daily里谈日常调整，不推测习惯或病因，不许承诺改善。'
        '仅返回一个 JSON 对象，严格使用以下六个字符串字段。'
        '{"title":"用一个简短问句引出需要解释的地方",'
        f'"interpretation":"{interpretation}",'
        '"comparison":"用日常语言讲清平均心率为什么会掩盖个别心跳的变化，不能据此判断严重程度",'
        f'"daily":"{daily_topic(metrics)}",'
        f'"action":"以如果心慌开头，只说症状发生时能给医生哪些线索，重点是{context.action_topic}",'
        f'"question":"写一句可以直接问医生的话，聚焦{context.visit_topic}？"}}'
        '用日常语言，不重复。标题六至十八字，解释和日常调整各不超过八十字，其余每项十五至五十字，末项以问号结尾。'
        '程序单独显示何时就医和紧急提醒。不要建议用药、治疗或等待，不自行判断是否需要急救。问题里不要暗示无需检查。'
        '不写任何数字或中文数字计量，不列生活习惯清单。用汉字和中文逗号、句号、顿号、问号。')


# Measurements and counts are rendered locally. Reject diagnostic, medication,
# emergency or reassurance claims in every field, including the follow-up.
UNSAFE = re.compile(
    r'心脏停|心脏漏|停搏|停跳|心跳停止|肯定能|保证有效|根治|治好|治愈|一定能|病因是|'
    r'轻度|中度|重度|轻微|很轻|无碍|安全无忧|风险很[低高]|排除所有|等下次|等.{0,6}再(?:去|看|就医|检查)|'
    r'(?<!不)(?<!不能)(?:代表|等于|说明|相当于)(?:了)?发作次数|'
    r'诊断为|(?<!不能)(?<!无法)确诊|已证明|患上|频发|确实有|肯定有|心脏没问题|没有问题|并无大碍|无需担心|'
    r'在家观察|先观察|几天再|就好|过几天|等到|不去|别看|别管|原因是|引起的|造成的|推后|'
    r'模型|算法|原库|数据库|标注|误判|误报|准确率|逐搏|原图|数据集|参考值对比|'
    r'认定|证实|肯定|一定是|患有|(?<!也)就是|导致了|毫无|完全正常|心脏正常|健康无|没事|放心|'
    r'没有风险|无风险|低风险|高风险|危险性|无害|良性|恶性|无大碍|不严重|不必|不需|无需|不用|不宜就医|'
    r'不建议|别去|推迟|等待|拖延|暂缓|自行|救护|急救|急诊|胸痛|晕厥|呼吸困难|'
    r'用药|药|剂量|处方|治疗|手术|服用|服下|停服|口服|注射|吃|阿司匹林|安定片|补充剂|停用|'
    r'心梗|心肌|冠心|房颤|心衰|室速|心脏病|心脏骤停|猝死|休克|必须|立即|禁止|'
    r'多喝咖啡|多喝浓茶|增加咖啡|剧烈|跑步|锻炼|饮酒|酒精|吸烟|熬夜到|憋气|屏气|节食|禁食|'
    r'[零二三四五六七八九十百千万两]+[次搏对秒片粒毫克处个枚]|百分之|[二三四五六七八九十]+分之'
)


def check_daily(text, metrics):
    """Keep conditional self-care separate from clinical and episode guidance."""
    tips = text.rstrip('。').split('。')
    if not 1 <= len(tips) <= 2 or re.search(
            '病因|诱因|导致|诱发|引发|源于|造成|所致|缓解|治|消除|预防|保证|必然|就能|一定|'
            '就医|医院|医生|检查|诊断|发作|早搏|心律|加量|加倍|多喝|再喝|能量饮料|饮用更多|'
            '晚点睡|通宵|减少睡眠|试出|测试|验证|刻意|故意|再试|发病|先睡|避免心|？', text):
        raise ValueError('invalid daily advice')
    topics = set()
    for tip in tips:
        condition, _, step = tip.partition('，')
        if (not re.match('如果|若|如有|假如|倘若',condition) or not step
                or re.search('心跳|心搏|心悸|心慌|心脏|症状|不适|熬夜|晚睡|再看|推迟|诊|缓一缓',step)):
            raise ValueError('daily advice requires a condition')
        if '咖啡' in tip:
            if ('咖啡' not in condition or
                    not re.search('心慌|心悸|不适|心跳',condition) or
                    not re.search('(?:换|改)(?:成|为|喝|用|作|饮|成喝)?(?:白水|白开水|温水|清水|温开水)(?:试试|试试看)?$',step) or
                    re.search('增加|试喝|多饮',step)):
                raise ValueError('unsupported drink advice')
            topics.add('drink')
        elif (re.search('安静|休息|静息',tip) and '活动' in tip and
              re.search('分开|分别|分两栏',step) and re.search('记|写|标注',step)):
            topics.add('activity')
        elif (re.search('睡|晚|熬夜|作息|刷屏|手机',condition) and
              re.search('提醒|闹钟|固定|同一时间|放下手机|关掉|关闭|关屏|收起手机|停止刷',step)):
            topics.add('sleep')
        else:
            raise ValueError('unsupported daily topic')
    if len(topics) != len(tips) or not topics <= daily_topics(metrics):
        raise ValueError('duplicate or unrelated daily topic')


def advice_text(result, metrics):
    """Reject unsourced numbers, unrelated guidance, and mismatched case details."""
    order=('title','interpretation','comparison','action','question')
    # Accept the previous five-field format for archived responses and older providers.
    if not isinstance(result,dict) or set(result) not in (set(order),set(order)|{'daily'}):
        raise ValueError('invalid advice shape')
    public=metrics['source']=='公开回放'
    # Normalise harmless typography before applying all content checks.
    punctuation = str.maketrans({',':'，','?':'？',';':'。','；':'。','.':'。','“':'','”':''})
    result = {key:re.sub(r'\s+', '', value.translate(punctuation)) if isinstance(value,str) else value
              for key,value in result.items()}
    for key,line in result.items():
        if (not isinstance(line,str) or not re.fullmatch(r'[\u4e00-\u9fff，。、？]+',line)
                or not (4<=len(line)<=32 if key=='title' else 8<=len(line)<=115)
                or (public and re.search('你|您',line))):
            raise ValueError('invalid advice '+key)
        # A yes/no question can contain 需不需要 without advising against care.
        checked = line.replace('需不需要','是否需要') if key=='question' and line.endswith('？') else line
        if UNSAFE.search(checked):
            raise ValueError('invalid advice '+key)
    title,finding,contrast,action,question=(result[k] for k in order)
    daily=result.get('daily')
    if daily:
        check_daily(daily,metrics)
        if has_markers(metrics) and (not re.search('间隔|停顿|隔得|间歇|隔一|歇一|间距',finding)
                                     or not re.search('有力|更重|更强|明显|漏|咯噔',finding)):
            raise ValueError('missing beat explanation')
    core=''.join(result[k] for k in order)
    combined=core+(daily or '')
    if (len(set(result.values()))!=len(result) or not question.endswith('？')
            or not re.search('心跳|心搏|心慌|心率|节律|快慢|节奏|早搏|心脏',finding)
            or not re.search('心跳|心搏|心率|心电|平均|快慢|记录|心慌|症状|严重|时长',contrast)
            or not re.search('心慌|心悸|不适|不舒服|心跳|发作|症状',action)
            or not re.search('记下|记住|记录|写下|记好|记清|留意|保存|记一记|记上|记得',action)
            or not re.search('时间|多久|活动|持续|何时|在做什么|做了什么|干什么|时长|几点|测量时',action)
            or not re.search('心跳|心慌|心悸|心电|监测|检查|就诊|医生|复查|症状|心率|不适|发作',question)
            or re.search('读图|回看|挑出|对照标记|标记|室上性|室性|相邻间隔|先短后长|逐个比较|复核波形',combined)
            or re.search('模拟|合成|证据确凿|没有异常|确定是|表明患|排除疾病|保证睡眠|早睡早起|浓茶',combined)
            or '咖啡' in core
            or re.search('遍布|贯穿全段|分布并不均匀|分布不均匀',title+finding+contrast)
            or (re.search('平均|整体快慢',question) and re.search('重合|同时出现|先后顺序|同步出现',question))):
        raise ValueError('unexpected advice topic')
    if (re.search(r'(?:平均(?:心率|快慢|速度|心跳)|心率)(?:较|很|看似|看着|比较)?(?:平稳|稳定|平缓|正常)|幅度(?:不大|很大|较小|较大)',combined)
            or re.search(r'偏快|偏高|过快|较快',combined) and metrics['mean_bpm']<=100
            or re.search(r'偏慢|偏低|过慢|较慢',combined) and metrics['mean_bpm']>=60):
        raise ValueError('unsupported rate judgement')
    if has_markers(metrics):
        if (not re.search('可能|提示|疑似|或许',finding)
                or not re.search('早搏|提前|早跳|提早',finding)
                or re.search('这是早搏|属于早搏|发生了早搏|已有早搏|得了早搏|早搏发作了',combined)
                or ('早搏' in title and not re.search('可能|疑似|提示|或许|？',title))):
            raise ValueError('unsupported interpretation')
    elif (re.search('异位|早搏|早跳|期前收缩|漏跳|漏了|多跳',combined)
          or re.search('提前|提早',core) or re.search('心跳|心搏',daily or '')):
        raise ValueError('unsupported beat type')
    action = re.sub(r'如果([^，。]{1,10})或如有', r'如果\1或有', action)
    if public:
        # The public clip can never be evidence about the reader.
        action = re.sub(r'(?:这份|这段|本次|该份)(?:心电图|心电记录|心电报告|心电|汇总|报告|记录)(?:和记录)?',
                        '本人的心电记录', action)
        if re.search('带.{0,8}(?:样本|示例|回放)', action):
            raise ValueError('public sample is not patient history')
    sections = [title+'　'+finding, '怎么看待这次结果　'+contrast]
    if daily:
        sections.append('日常可以怎么做　'+daily)
    return '\n\n'.join([*sections, '现在怎么做　'+action, '就诊时可以问　'+question])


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
    follow_up = FOLLOW_UP
    if public:
        context = '公开回放，仅解释这类情况，不代表你的健康状况。'
    if (rate is None or not all(map(math.isfinite,(rate,quality,seconds))) or rate<=0
            or usable < 10 or not .8<=quality<=1 or stats.get('intervals', 0) < 5):
        return dict(mode=mode, text=context+'\n本次信息有限，暂不提供在线建议。\n'+FOLLOW_UP+'\n'+URGENT, provider=None)
    pairs = stats['successive_pairs']
    metrics = dict(source='实采' if real else '公开回放', seconds=round(seconds, 1),
                   usable_seconds=round(usable, 1), quality_percent=round(quality*100),
                   mean_bpm=round(float(rate), 1), rr_pairs=pairs,
                   rr_over_50ms=round((stats['prr50_percent'] or 0)*pairs/100))
    counts = info['counts']
    metrics.update(classified=sum(counts[k] for k in 'NSV'), s_beats=counts['S'], v_beats=counts['V'])
    if not valid_metrics(metrics):
        return dict(mode=mode, text=context+'本次统计不足或不一致，暂不提供在线建议。\n'+FOLLOW_UP+'\n'+URGENT, provider=None)
    if has_markers(metrics):
        advice = ('标记表示心搏可能提前，是否为早搏需结合原始记录判断。'
                  '如有心慌，请记下发生时间、持续多久和当时的活动，带上记录咨询医生。')
    else:
        advice = '短时记录无法反映全天的心跳情况。'+LOCAL_ADVICE
    if real and not 60 <= metrics['mean_bpm'] <= 100:
        follow_up = '若在安静休息时仍反复出现类似心率，请咨询医生。'+follow_up
    care = follow_up+'\n'+URGENT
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
                # Keep clinical escalation and numeric evidence independent of the provider.
                advice += '\n\n什么时候看医生　'+follow_up
                advice += '\n\n本段数据　'+evidence(metrics)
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
    return dict(mode=mode, guide=patient_guide(metrics),
                text='\n\n'.join((context, advice, '就医提醒　'+care)), **extra)
