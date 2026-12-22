"""Read-only source material for the local course workspace. Never seed public servers."""
import json
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.core.security import generate_token, hash_password
from app.db.models import Article, ArticleRevision, User, Post, PostTag, Comment
from app.seed import seed_challenges, sync_article_fts

REFERENCES = {
    'ecg': ('MedlinePlus · 心电图', 'https://medlineplus.gov/lab-tests/electrocardiogram/'),
    'rate': ('AHA · 心率与脉搏', 'https://www.heart.org/en/health-topics/high-blood-pressure/the-facts-about-high-blood-pressure/all-about-heart-rate-pulse'),
    'rhythm': ('NHLBI · 心律失常', 'https://www.nhlbi.nih.gov/health/arrhythmias'),
    'record': ('NHLBI · 心律失常检查', 'https://www.nhlbi.nih.gov/health/arrhythmias/diagnosis'),
    'sleep': ('CDC · 睡眠', 'https://www.cdc.gov/sleep/about/index.html'),
    'move': ('WHO · 身体活动', 'https://www.who.int/news-room/fact-sheets/detail/physical-activity'),
    'food': ('WHO · 健康饮食', 'https://www.who.int/news-room/fact-sheets/detail/healthy-diet'),
    'mood': ('NIMH · 心理健康', 'https://www.nimh.nih.gov/health/topics/caring-for-your-mental-health'),
    'care': ('NHLBI · 心脏健康生活', 'https://www.nhlbi.nih.gov/health/heart-healthy-living'),
    'alert': ('AHA · 心脏急症警示信号', 'https://www.heart.org/en/health-topics/heart-attack/warning-signs-of-a-heart-attack'),
    'af': ('PhysioNet · AFDB', 'https://physionet.org/content/afdb/1.0.0/'),
}

# Each line contains a question, an explanation and a concrete observation or exercise.
TOPICS = [
('心电入门','ecg','''心电图记录什么|体表电极捕捉心脏活动产生的电位变化。|观察横轴的时间和纵轴的信号大小。
为什么有多条波形|导联代表观察电活动的不同方向。|对照报告前先确认导联名称。
贴片会发电吗|常规心电检查通过电极接收信号。|检查前可向操作人员询问贴片用途。
心电和血压有什么区别|心电记录电活动，血压描述血液对血管壁的压力。|留意报告单位，别用心率推算血压。
一次记录可以看多久|短时记录只能呈现所选时间范围。|在报告里核对实际时长和开始时间。
心电图能看见心脏形状吗|电活动曲线和心脏结构影像提供不同信息。|带着问题请专业人员解释检查用途。
如何分辨原始波形|原始通道保留输入采样，滤波通道经过处理。|在专业分析里切换两个通道。
为什么波形看起来忽大忽小|画面自动缩放时，相同信号的显示高度也会变。|比较前先核对纵轴刻度。
怎样读懂时间窗|一个窗口只显示记录的一部分。|拖动时间轴，比较相邻几秒。'''),
('信号质量','ecg','''测量时为什么要放松|肌肉紧张可能给体表电信号带来干扰。|找一个手臂有支撑的位置。
移动手臂会怎样|动作可改变电极接触，波形随之出现漂移。|在记录备注中标出动作时间。
为什么要检查接触|电极接触不稳时容易出现断续信号。|按设备说明确认贴片和连线位置。
平直线意味着什么|短时无变化也可能由信号链路异常造成。|先核对设备和数据来源，勿据此判断心脏状态。
预热为何不计时|本程序在滤波器启动阶段暂缓部分统计。|对照有效时长和原始时长。
质量比例高能说明健康吗|质量指信号能否用于计算。|把质量提示与健康问题分开阅读。
缺失的点去哪了|无效片段在质量色带中单独标出。|对比整段波形与可用区间。
滤波后还要看原图吗|滤波可改变某些细节的表现。|在同一时刻对照处理前后波形。
提前结束会影响什么|保留的记录更短，可比较的心搏可能更少。|报告中核对实际保存秒数。'''),
('心率与间期','rate','''每分钟心跳的单位|bpm 表示每分钟搏动次数。|先确认数值旁的单位。
安静心率怎么记录|休息状态与活动状态的心率可能相差很大。|在备注里写下当时姿势。
刚走完楼梯能比较吗|身体活动会改变心率。|分别整理活动后与安静时的记录。
紧张时如何记笔记|情绪是理解当时心率的背景之一。|记录感受，别仅凭数字给情绪下结论。
手测脉搏与屏幕读数|数脉搏与分析心电使用不同信号和时间窗。|对照时注明起止时刻。
为何平均与实时不同|两者观察的时间范围不同。|先看平均值涵盖多少秒。
心率曲线为何变平滑|屏幕可以用多个相邻间期减小瞬时波动。|专业分析可切换逐搏值与平滑曲线。
RR 间期怎么看|两个相邻 R 峰的时间距离可用毫秒表示。|选择两个相邻心搏核对差值。
怎样比较两次测量|活动、体位和测量时长都会影响可比性。|优先对照条件相近的记录。'''),
('心律基础','rhythm','''心率和心律有什么不同|前者描述快慢，后者还涉及节律。|同时观察平均值和逐搏间隔。
为什么要看整段记录|平均值会掩盖短时间内的变化。|查看变化前后的波形。
房颤一词指什么|房颤涉及心房电活动紊乱。|阅读原始标注说明，切勿自行确诊。
早搏的提前指什么|某次搏动早于预计时间出现。|标记感到不适的时刻，交由医生核对。
心悸就是心律失常吗|主观心跳感受与检查结果需要结合理解。|写下持续多久、发生时正在做什么。
节律变化一定有感觉吗|有些心律问题可能没有明显自觉症状。|有疑问时向专业人员咨询。
为什么有未分类心搏|计算可能缺少相邻心搏或连续上下文。|查看报告中列出的未分类原因。
读懂算法字母标签|本项目的 N、S、V 表示模型分组。|把模型输出和医生评估分开记录。
节律与单次心搏|一段节律包含多个心搏，单个标签不足以概括整段。|回放时对照时间范围。'''),
('观察与复查','record','''静息心电与动态记录|两种检查的记录时长与活动环境不同。|确认报告标注的检查类型。
为什么要写症状日记|时间记录有助于把主观感受和检查时刻对应起来。|记下开始、持续时间和结束情况。
如何准备一次复查|以往报告能提供变化背景。|按日期整理记录并注明设备。
间歇出现的感受|短时采样可能错过偶尔发生的情况。|向医生说明发生频率。
为什么需要记录用药情况|专业人员可能需要了解影响心率的因素。|准备完整清单，勿自行调整药物。
家族史怎么描述|问诊时亲属健康情况可能提供线索。|仅在必要时向医生提供相关信息。
追踪活动前后|活动强度和持续时间能帮助还原场景。|对照日记中的活动时间。
多种检查结果如何整理|不同方法关注的问题各有侧重。|保留原报告和专业意见。
一次正常读数的局限|只看一个时段无法排除其他时段的问题。|持续有疑问时安排专业评估。'''),
('公开数据实验','af','''公开回放来自哪里|房颤库提供带节律标注的动态心电记录。|查看报告中的 AFDB 编号。
回放从几点开始|本程序使用 04015 原记录第 390 秒起的片段。|回放位置加 390 秒即可对照原记录。
20 秒附近发生了什么|原库人工标注在片段 20.336 秒处进入 AFIB 区间。|对照前后两段逐搏间隔。
看到 AFIB 是算法识别吗|这里的节律区间来自原始标注文件。|另看专业分析中的本地逐搏输出。
250 Hz 的含义|AFDB 每个原始通道每秒采样 250 次。|核对报告中的原始采样率。
为何变为 360 Hz|回放转换到算法统一的时间网格。|重采样不会恢复原信号缺失的细节。
参考标注为何被截短|报告只显示回放时间范围内的交集。|比较 1 分钟和 3 分钟报告。
为什么只看第一通道|回放端取 ECG1 输入单导联分析链。|比较之前先核对通道。
公开波形属于谁|公开记录来自数据库中的受试者。|这些回放不会加入本人的周报。'''),
('睡眠记录','sleep','''上床时间等于入睡时间吗|躺下后可能还有一段清醒时间。|记录估计入睡时间。
睡眠日记要写什么|起床、入睡及夜间清醒情况能帮助回顾睡眠。|先连续记录几天。
醒来仍觉疲惫|时长只是睡眠体验的一部分。|把晨起感受写进日记。
午睡怎样记录|白天小睡也会影响全天作息。|标明午睡的起止时间。
周末作息怎么比较|工作日与休息日的起床节奏可能不同。|观察两类日期的偏移。
咖啡与作息|咖啡因摄入时间值得关注。|记下当天最后一杯咖啡的时间。
夜间醒来如何记|多次清醒会影响睡眠连续性。|次日简要记下估计次数。
跨夜日记放在哪一天|统一日期规则便于回顾。|可以固定按起床日记账。
缺记一天怎么办|缺失数据会影响周平均数的解释。|想不起时留空，别填零。'''),
('睡前习惯','sleep','''卧室光线|暗一些的环境有助于睡眠准备。|睡前查看房间光源。
电子屏幕|减少临睡前使用电子设备可作为睡前习惯。|提前把通知静音。
固定作息|稳定的作息便于建立日常节奏。|选一个容易坚持的起床时间。
睡前大餐|临睡前进食过多可能影响休息。|留意晚餐时间和睡眠感受。
夜间噪声|安静是舒适睡眠环境的一部分。|记录常见噪声来源。
舒适温度|环境过热或过冷可能打扰休息。|睡前整理被褥和通风。
活动与休息|规律身体活动是睡眠管理的一部分。|记录活动时间和当晚入睡感受。
什么时候寻求帮助|反复睡眠困扰值得专业评估。|就诊时带上睡眠日记。
睡前流程怎样简化|可重复的小步骤更便于记录。|试试把收拾桌面作为休息提示。'''),
('日常活动','move','''通勤也算活动吗|步行和骑车是常见的身体活动。|记下今天步行的路程。
家务中的活动|打扫和整理也能增加活动时间。|单独记录家务时段。
久坐时的小变化|打断长时间静坐有助于减少久坐时间。|课间起身换个姿势。
散步从哪里开始|从适合自己的短距离开始容易安排。|挑选一条熟悉路线。
分段活动有意义吗|一天中的多次活动可以累计。|合计各段分钟数。
活动与锻炼|身体活动涵盖日常移动和有计划的运动。|把两类活动分别写入备注。
同伴散步|结伴活动可以增加日常参与机会。|和朋友约一个合适时间。
室内活动如何安排|天气变化时可以选择适合的室内活动。|准备一个雨天替代方案。
周末回顾活动量|周总量能显示活动在不同日期的分布。|找出最容易安排活动的时段。'''),
('运动计划','move','''先定时长还是速度|时间和强度是不同维度。|先写清想坚持的活动时间。
如何理解强度|同一活动对不同人可能有不同负荷。|记录自己的主观感受。
步数之外还有什么|骑车和游泳很难单靠步数描述。|补记活动种类和时长。
力量活动的记录|抗阻练习与步行的形式不同。|记下动作名称与完成情况。
如何逐步调整|活动安排应结合当前能力。|一次只调整一个目标。
暂停后的重新开始|中断后可重新评估可行的活动量。|从自己能够适应的方式开始。
活动场地怎么选|可达性会影响日常参与机会。|比较附近两条路线的便利程度。
课程表里的活动|课间和通勤都可以成为活动机会。|在计划中勾选合适的星期。
较忙的一周怎么办|计划可以随现实安排调整。|保留一个可执行的小目标。'''),
('饮食选择','food','''如何看一餐的多样性|多样化饮食强调食物种类。|看看今天吃了几种不同食材。
全谷物在哪里|燕麦、糙米等属于常见全谷物。|阅读包装上的配料信息。
豆类怎么记|豆类可以丰富日常食物组合。|记录一餐加入的豆类。
水果与果汁|果汁可能含较多游离糖。|留意饮料标签。
蔬菜怎样准备|新鲜或合适的冷冻蔬菜都可以选择。|查看是否额外添加盐。
零食如何比较|不同包装的每份重量可能不一致。|先换算到相同重量。
饮料中的糖|甜饮料是游离糖来源之一。|比较同容量饮料的标签。
调味品与钠|部分调味品也是钠的来源。|看一下常用酱料的营养表。
饮食日记如何开头|简单记录比遗漏整餐更方便回顾。|先写食物名称与大致份量。'''),
('日常餐桌','food','''外卖与口味|餐馆菜肴中盐的用量不容易估算。|点餐时留意调味选择。
烹调方式|蒸煮和油炸使用的油量不同。|记下两种做法的区别。
看懂配料表|加工食品可能含多种添加糖来源。|核对配料而非只看包装名称。
脂肪有区别吗|不同食物含有不同比例的脂肪类型。|比较常用食用油的标签。
一周采购计划|提前安排食材有助于保持种类多样。|列出蔬菜、谷物和蛋白质来源。
在食堂选主食|主食也有多种搭配方式。|看看窗口是否提供杂粮。
如何比较罐装食品|同类食品的盐和糖含量可能不同。|选择相同份量进行比较。
忙碌时的早餐|提前准备有助于落实多样化搭配。|前一晚想好方便携带的食物。
家庭饮食差异|饮食需求会随生活环境和个人情况变化。|特殊饮食需求交由专业人员评估。'''),
('心情与休息','mood','''心情日记写什么|把感受说清楚有助于回顾一天。|用一个词描述当下感受。
忙的时候怎样休息|短暂的放松活动也是自我照顾。|给自己安排一段安静时间。
一天的小收获|留意积极的经历是一种练习。|写下一件值得感谢的小事。
目标太多怎么办|区分轻重缓急有助于安排精力。|选出今天最重要的一件事。
如何联系朋友|保持联系可以获得情感支持。|约一次简短的问候。
爱好需要打卡吗|休闲活动也可以单纯为了放松。|保留一段没有成绩要求的时间。
记录压力来源|描述具体事件有助于发现重复情境。|把事件与感受分开写。
睡眠和情绪一起看|多项记录可帮助回忆当日状态。|同日变化不能单独证明因果。
什么时候找人聊聊|持续影响日常生活的困扰值得寻求支持。|向可信赖的人或专业人员求助。'''),
('长期管理','care','''为什么要看趋势|单次记录只覆盖有限时段。|回顾时同时核对记录日期。
如何准备健康问题|清楚的问题有助于就医沟通。|提前写下最想咨询的事项。
怎么看计划完成率|完成数的含义取决于计划次数。|先核对这周应执行的天数。
家人如何参与|支持可以是共同安排生活习惯。|分享前征得对方同意。
习惯中断是否要补填|真实记录有助于了解困难。|保留空缺并记下原因。
生活记录如何保护隐私|日记可能包含敏感的健康信息。|公开分享前去掉身份和就诊信息。
个人目标如何选择|日常健康管理涉及饮食、活动和休息等方面。|先选择自己最愿意调整的一项。
周报为什么只看部分日期|本周尚未结束时只能观察已过日期。|比较两周前核对覆盖天数。
如何给计划留出弹性|生活安排可能因考试或出行改变。|提前调整执行日或暂停计划。'''),
('安全与求助','alert','''胸部压迫感需要注意吗|胸部压迫或挤压感可能是急症警示。|疑似急症时立即联系当地急救服务。
不适只在胸前吗|警示症状也可能涉及臂部、背部、颈部或下颌。|出现疑似急症不要等应用出报告。
突然气短怎么办|呼吸困难可伴随或不伴随胸部不适。|严重或突发不适应立即寻求急救。
冷汗和恶心值得重视吗|冷汗和恶心也可能伴随心脏急症。|伴其他警示症状时立即联系急救服务。
不适消失后又出现|部分警示症状可能反复出现。|不要因为短暂缓解而延误急救。
症状一定很剧烈吗|一些心脏急症可能从较轻的不适开始。|有疑虑时及时寻求紧急帮助。
心电助手能排除急症吗|家用短时记录无法排除紧急情况。|不要为了完成测量耽误求助。
陪伴者能做什么|识别警示信号有助于及时呼叫救援。|请按急救调度人员指引行动。
提前准备求助信息|准确描述地点有助于联系救援。|了解所在地的急救号码，中国大陆可拨 120。'''),
]

def populate(db):
    """Course-only, idempotent. Reserved accounts have no known credentials or operator roles."""
    # Existing installations may already contain the articles but no challenges.
    now = datetime.now(timezone.utc)
    seed_challenges(db, now.date(), now)
    if db.scalar(select(Article.id).where(Article.slug == 'course-15-09')):
        db.commit()
        return
    # Keep the original rehearsal's featured posts first in that isolated profile.
    now = (datetime(2026, 11, 24, tzinfo=timezone.utc)
           if db.scalar(select(User.id).where(User.account=='demo_editor', User.is_demo.is_(True)))
           else datetime.now(timezone.utc))
    authors = []
    for i, label in enumerate(('小禾','晴天','阿澄','松子','晓北','小满','远山','一帆')):
        name = f'@library-{i}'
        user = db.scalar(select(User).where(User.account == name))
        if not user:
            user = User(account=name, nickname=label+' · 虚拟作者', is_demo=True,
                        roles='member', password_hash=hash_password(generate_token(32)))
            db.add(user)
            db.flush()
        authors.append(user)
    threads = ('读完这篇有个问题', '大家会怎么记录', '今天想试试', '一起读报告', '一个容易忽略的细节', '周末回顾')
    questions = ('大家最想弄清哪个词？', '你习惯在当下记录，还是晚上整理？',
                 '如果只能留一条提醒，大家会怎么写？', '哪些信息最值得标出来？',
                 '翻看过去的笔记时，你最希望自己留下什么？', '这个话题还有哪些地方值得展开聊？')
    for n, (category, source, contents) in enumerate(TOPICS, 1):
        org, url = REFERENCES[source]
        sources = json.dumps([dict(title=org,url=url,accessed_at='2026-12-21')],ensure_ascii=False)
        review = json.dumps(dict(reviewer='课程资料整理',review_type='参考阅读',reviewed_at='2026-12-21',
                                 note='附原始参考资料，未作临床审核。'),ensure_ascii=False)
        for j, line in enumerate(contents.splitlines(), 1):
            title, summary, action = line.split('|')
            stamp = now - timedelta(hours=(j-1)*15+n)
            slug = f'course-{n:02}-{j:02}'
            body = summary+'\n\n'+action+'\n\n延伸阅读 · '+org
            if not db.scalar(select(Article.id).where(Article.slug==slug)):
                article = Article(slug=slug, editor_id=authors[0].id, status='published', title=title,
                    summary=summary, category=category, body=body, author_byline='心伴 · 课程阅读卡',
                    scope_note='供日常学习参考，不能用于诊断。',sources_json=sources,review_record_json=review,
                    revision=1,is_demo=True,published_at=stamp,created_at=stamp,updated_at=stamp)
                db.add(article)
                db.flush()
                db.add(ArticleRevision(article_id=article.id,editor_id=authors[0].id,revision=1,title=title,
                    body=body,sources_json=sources,review_record_json=review,created_at=stamp))
                sync_article_fts(db,article)
            if j>6:
                continue
            idx=(n+j)%6
            author=authors[(n+3*j)%len(authors)]
            reply=authors[(n+3*j+1)%len(authors)]
            subject=threads[idx]+' · '+title
            if db.scalar(select(Post.id).where(Post.author_id==author.id,Post.title==subject)):
                continue
            channel = ('运动与习惯' if source in ('move','food','mood','care') else
                       '睡眠与休息' if source=='sleep' else '心脏健康科普交流')
            post=Post(author_id=author.id, category=channel, title=subject,
                body='今天读到《'+title+'》。'+summary+'\n\n'+questions[idx],status='visible',
                version=1,is_demo=True,created_at=stamp,updated_at=stamp)
            db.add(post)
            db.flush()
            db.add(PostTag(post_id=post.id,tag=category))
            db.add(Comment(post_id=post.id,author_id=reply.id,body=action,status='visible',
                           request_id=slug,created_at=stamp+timedelta(minutes=15),
                           updated_at=stamp+timedelta(minutes=15)))
    db.commit()
