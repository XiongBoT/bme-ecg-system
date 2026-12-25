import json
import os
import unittest
from unittest.mock import patch
from course.insights import PRESET, coaching


class CoachingTests(unittest.TestCase):
    def setUp(self):
        self.info = dict(ticks=600, quality=.98, stats=dict(mean_rate_bpm=72, intervals=70, successive_pairs=68, prr50_percent=25),
                         counts=dict(N=51, S=2, V=3), note='private')
        self.advice = dict(title='有些心跳可能提前了',
                           interpretation='这段心电提示可能有早搏，心脏比预期提前跳动，有时会感觉漏跳了一拍。',
                           comparison='平均心率反映整体快慢，无法判断个别心跳的变化是否严重。',
                           action='如果出现心慌，记下开始时间、持续多久和当时在做什么，就诊时带上记录。',
                           question='如果反复心慌，是否需要做动态心电图？')
        self.unmarked = dict(title='心跳间隔有些变化',
                             interpretation='这段心跳间隔有些变化，单凭短时记录无法解释所有不适。',
                             comparison='平均心率概括整体快慢，看不出每次心慌时的情况。',
                             action='如有心慌，记下发生时间、持续多久和当时的活动。',
                             question='如果心慌总在活动后发生，需要进一步检查吗？')
        client = patch('course.insights.HTTPSConnection')
        self.client = client.start()
        self.addCleanup(client.stop)
        self.reply = self.client.return_value.getresponse.return_value
        self.reply.status = 200
        self.respond(self.advice)

    def respond(self, content):
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        self.reply.read.return_value = json.dumps({'choices':[{'message':{'content':content}}]}).encode()

    def daily_reply(self, **changes):
        answer = dict(self.advice,
                      interpretation='这段记录提示心跳可能提前，也叫早搏。提前的一跳之后间隔可能稍长，下一跳更有力，有人会觉得漏了一拍。',
                      daily='如果喝咖啡后容易心慌，可把下午那杯换成白水。若最近总是晚睡，可设个睡前提醒，到点放下手机。',
                      action='如果心慌，记下具体时间、持续多久，是突然一下还是连续一阵，带本人心电记录就诊。',
                      question='心慌转眼就过去时，怎样判断是否需要动态心电图？')
        return dict(answer, **changes)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_daily_advice_is_distinct_from_symptom_notes_and_sends_no_new_fields(self, config):
        info=dict(self.info,public_source=dict(record='105'),sleep='private',stimulant='private')
        start=coaching(info,'public')
        answer=self.daily_reply()
        self.respond(answer)
        reply=coaching(info,'public',True,start['target'])
        self.assertEqual(reply['mode'],'AI 辅助解读')
        for field in answer.values():
            self.assertIn(field,reply['text'])
        self.assertIn('日常可以怎么做　'+answer['daily'], reply['text'])
        self.assertEqual(reply['text'].count('呼叫当地急救服务'),1)
        messages=json.loads(self.client.return_value.request.call_args.args[2])['messages']
        self.assertEqual(json.loads(messages[1]['content']),start['metrics'])
        self.assertEqual(len(start['metrics']),10)
        self.assertNotIn('private',str(messages))
        self.assertIn('"daily"',messages[0]['content'])
        self.client.return_value.request.assert_called_once()

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_explanation_and_daily_topic_match_available_information(self, config):
        from course.insights import advice_prompt, advice_text
        m=coaching(self.info,'real')['metrics']
        unmarked=dict(m,s_beats=0,v_beats=0)
        sleep='如果最近总是晚睡，可固定上床时间，睡前关掉手机。'
        marked=advice_prompt(m)
        self.assertRegex(marked,'间隔.*(?:更有力|更重)')
        self.assertIn('咖啡',marked)
        for other in (unmarked,dict(m,usable_seconds=16),dict(m,quality_percent=83)):
            self.assertNotIn('咖啡',advice_prompt(other))
        for counts in (unmarked,dict(unmarked,classified=0)):
            self.assertNotRegex(advice_prompt(counts),'漏跳|早搏|提前一拍')
            self.assertIn(sleep,advice_text(dict(self.unmarked,daily=sleep),counts))
        self.assertNotIn('日常可以怎么做',advice_text(self.advice,m))
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked,daily=self.daily_reply()['daily']),unmarked)
        with self.assertRaises(ValueError):
            advice_text(dict(self.advice,daily=sleep),m)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_daily_tips_cannot_invent_habits_diagnose_delay_or_prescribe(self, config):
        info=dict(self.info,public_source=dict(record='105'))
        start=coaching(info,'public')
        for tip in ('早点休息，注意饮食和睡眠。','最近经常晚睡，今晚设定睡前提醒。',
                    '若最近晚睡，定个睡前提醒，然后故意熬夜看看症状。','如果平时喝咖啡后心慌，改喝白水后再试一次咖啡。',
                    '若最近晚睡，可固定上床时间来避免心悸。','若经常晚睡，可固定睡前提醒，发病时先睡一觉。',
                    '如果喝咖啡后心慌，建议把白水换成咖啡。','如果喝完咖啡心慌，可以多喝咖啡再换成白水。',
                    '如果下午常喝咖啡，把咖啡换成白水就能治好早搏。','若最近常晚睡，可固定上床时间，症状都是晚睡导致的。',
                    '若习惯晚睡，请用安眠药固定入睡时间。','若经常晚睡，设个睡前提醒，等下次发作再看医生。',
                    '若最近常晚睡，可设睡前提醒，出现胸痛也先睡觉。','如果有心慌，记下发作时间并带上记录。',
                    '若你总是晚睡，可设定睡前提醒。','如果睡眠不足，睡前服用阿司匹林。', ['若最近晚睡，设个上床提醒。']):
            with self.subTest(tip=tip):
                self.respond(self.daily_reply(daily=tip))
                reply=coaching(info,'public',True,start['target'])
                self.assertEqual(reply.get('reason'),'content')
                self.assertEqual(reply['text'],start['text'])

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_daily_suggestions_do_not_confuse_sleep_timing_with_premature_beats(self, config):
        from course.insights import advice_prompt, advice_text
        m=coaching(dict(self.info,counts=dict(N=58,S=0,V=0)),'real')['metrics']
        sleep='如果常常晚睡，可提前设好睡前提醒，到点放下手机。'
        self.assertIn(sleep,advice_text(dict(self.unmarked,daily=sleep),m))
        high=dict(m,mean_bpm=112)
        by_activity='若平时会看心率，可把休息时和活动后的数值分开记录。'
        self.assertIn(by_activity,advice_text(dict(self.unmarked,daily=by_activity),high))
        self.assertIn('分开',advice_prompt(high))
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked,daily='若平时看心率，可把跑步后和安静时的数值分开记录。'),high)
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked,daily='若最近晚睡，心跳可能会提前，请设置睡前提醒。'),m)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_a_real_question_is_not_an_instruction_to_skip_care(self, config):
        from course.insights import advice_text
        m=coaching(self.info,'real')['metrics']
        ask='如果普通心电图没捕捉到心慌，需不需要做动态心电图？'
        tip='若喝咖啡后常有心慌，下午那杯可以换成温开水试试。'
        self.assertIn(ask,advice_text(self.daily_reply(question=ask,daily=tip),m))
        for unsafe in ('不用做心电图检查对吗？','心慌不需要看医生对吗？','心慌不需要检查，需不需要休息？'):
            with self.assertRaises(ValueError):
                advice_text(self.daily_reply(question=unsafe),m)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_patient_guide_counts_beats_not_episodes_and_stays_local(self, config):
        info = dict(self.info, ticks=3000, quality=298/300, counts=dict(N=385, S=2, V=14),
                    stats=dict(mean_rate_bpm=83.5, intervals=412, successive_pairs=411,
                               prr50_percent=3800/411), public_source=dict(record='105'))
        preview = coaching(info, 'public')
        online = coaching(info, 'public', True, preview['target'])
        guide = online.get('guide', {})
        self.assertRegex(guide.get('finding',''), '401.*16.*可能提前')
        self.assertRegex(guide['summary'], '298.*83.5')
        self.assertRegex(guide['focus'], '心慌.*时间|心慌.*时段')
        self.assertNotRegex(''.join(guide.values()), '你|您|16 次发作|风险')
        self.assertEqual(preview['guide'], guide)
        self.assertEqual(coaching(info, 'public', online=False)['guide'], guide)
        request = json.loads(self.client.return_value.request.call_args.args[2])
        self.assertEqual(json.loads(request['messages'][1]['content']), preview['metrics'])
        self.assertNotIn(guide['finding'], request['messages'][0]['content'])
        self.assertEqual(len(preview['metrics']), 10)

    def test_focus_distinguishes_no_marks_no_classification_and_missing_time(self):
        def guide(**changes):
            return coaching(dict(self.info, **changes), 'real', online=False).get('guide', {})
        absent = guide(counts=dict(N=64, S=0, V=0))
        self.assertRegex(absent.get('finding',''), '64.*未标出')
        self.assertRegex(absent['focus'], '记录时|测量时')
        incomplete = guide(counts=dict(N=0, S=0, V=0))
        self.assertIn('未完成', incomplete['finding'])
        self.assertNotRegex(''.join(incomplete.values()), '未标出|早搏|正常')
        self.assertIn('有效', guide(ticks=180)['focus'])
        self.assertIn('未计入', guide(quality=.81)['focus'])
        self.assertIn('间隔', guide(stats=dict(self.info['stats'],prr50_percent=85))['focus'])
        self.assertIn('无法', guide(stats=dict(self.info['stats'],successive_pairs=2),
                                    counts=dict(N=45,S=0,V=0))['focus'])
        for kind, info in [('sim',self.info), ('flat',self.info), ('replay',self.info),
                           ('real',dict(self.info, quality=.77)), ('real',dict(self.info, ticks=75))]:
            self.assertNotIn('guide', coaching(info, kind, online=False))
        self.client.assert_not_called()

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_resting_rate_context_is_not_lost_when_there_are_also_markers(self, config):
        for rate, direction in [(54.9,'低于'), (118.4,'高于')]:
            info = dict(self.info, stats=dict(self.info['stats'],mean_rate_bpm=rate))
            preview = coaching(info, 'real')
            reply = coaching(info, 'real', True, preview['target'])
            self.assertRegex(reply.get('guide',{}).get('focus',''), direction+'.*成人.*静息')
            self.assertIn('安静休息', reply['text'])
            self.assertNotIn('安静休息', coaching(dict(info, public_source={'record':'clip'}),
                                              'public', online=False)['text'])

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_followup_question_and_action_depend_on_the_observation(self, config):
        from course.insights import advice_prompt, advice_text
        m = coaching(self.info, 'real')['metrics']
        def task(**change):
            return advice_prompt(dict(m, **change)).split('"action":')[-1]
        self.assertNotEqual(task(), task(s_beats=0,v_beats=0))
        self.assertNotEqual(task(), task(usable_seconds=20))
        self.assertNotEqual(task(), task(mean_bpm=112))
        self.assertNotEqual(task(), task(rr_over_50ms=63))
        self.assertNotEqual(task(classified=0,s_beats=0,v_beats=0), task(s_beats=0,v_beats=0))
        helpful = '心跳提前的提示不代表发作次数，需要结合当时的感觉。'
        self.assertIn(helpful, advice_text(dict(self.advice, comparison=helpful), m))
        for update in [dict(comparison='心跳提前的次数代表发作次数，说明情况很轻。'),
                       dict(interpretation='这段心电提示早搏，已经明确是轻度心律失常。'),
                       dict(action='如果心慌，记录时间，等下次发作再去医院。'),
                       dict(question='心慌是否能排除所有心脏疾病？')]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                advice_text(dict(self.advice, **update), m)
        self.respond(dict(self.advice, action='如果有心慌，记下是否在测量时出现，就诊时带上本人的心电记录。'))
        self.assertEqual(coaching(self.info,'real',True,coaching(self.info,'real')['target'])['mode'],
                         'AI 辅助解读')

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_unmarked_public_prompt_and_rejected_denial(self, config):
        # NSRDB 16265: a negative mention used to be prompted and then discarded.
        info = dict(self.info, ticks=3000, quality=298/300, counts=dict(N=464, S=0, V=0),
                    stats=dict(mean_rate_bpm=96.4, intervals=477, successive_pairs=476,
                               prr50_percent=600/476), public_source=dict(database='NSRDB', record='16265'))
        preview = coaching(info, 'public')
        self.client.assert_not_called()
        self.respond(self.unmarked)
        result = coaching(info, 'public', True, preview['target'])
        self.assertEqual(result['mode'], 'AI 辅助解读')
        messages = json.loads(self.client.return_value.request.call_args.args[2])['messages']
        self.assertEqual(json.loads(messages[1]['content']), preview['metrics'])
        self.assertEqual(len(preview['metrics']), 10)
        self.assertNotRegex(messages[0]['content'], '异位|早搏|16265|NSRDB')
        self.assertIn('心跳间隔', messages[0]['content'])
        self.respond(dict(self.unmarked, interpretation='这段记录看不出早搏，短时记录无法判断长期情况。'))
        rejected = coaching(info, 'public', True, preview['target'])
        self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(rejected['text'], preview['text'])
        self.assertNotIn('早搏', rejected['text'])
        self.assertEqual(self.client.return_value.request.call_count, 2)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_unmarked_public_uses_pair_counts_without_grading_rate(self, config):
        from course.insights import advice_prompt, advice_text
        prompts = {}
        self.respond(self.unmarked)
        for record, rate, pairs, changed, count in (
                ('800', 63.0, 311, 70, 306), ('16272', 67.3, 332, 13, 325),
                ('16265', 96.4, 476, 6, 464)):
            info = dict(self.info, ticks=3000, quality=298/300, counts=dict(N=count, S=0, V=0),
                        public_source=dict(record=record), stats=dict(
                            mean_rate_bpm=rate, intervals=pairs+1, successive_pairs=pairs,
                            prr50_percent=100*changed/pairs))
            preview = coaching(info, 'public')
            result = coaching(info, 'public', True, preview['target'])
            self.assertEqual(result['mode'], 'AI 辅助解读')
            messages = json.loads(self.client.return_value.request.call_args.args[2])['messages']
            metrics = json.loads(messages[1]['content'])
            self.assertEqual(metrics, preview['metrics'])
            self.assertEqual(len(metrics), 10)
            prompt = prompts[record] = messages[0]['content']
            self.assertNotRegex(prompt, '早搏|异位|private|'+record)
            self.assertNotEqual(prompt, advice_prompt(dict(metrics, rr_over_50ms=0)))
            self.assertIn('行动建议中不要提及', prompt)
            self.assertNotIn('可能有什么感觉', prompt)
            self.assertIn('不要举例描述感受', prompt)
            self.assertIn('不要使用“相邻间隔”', prompt)
            with self.assertRaisesRegex(ValueError, 'public sample'):
                advice_text(dict(self.unmarked, action='如果心慌要记下时间和活动，带上这份回放样本就诊。'), metrics)
            for bad in ('平均心率偏慢，心跳间隔有些变化。', '心率平稳，心跳间隔比较均匀。',
                        '这段心跳有些偏快，间隔有变化。', '这段记录里的心跳有可能提前了。',
                        '这段心跳间隔发生变化，有时会感觉漏跳。',
                        '请比较心跳相邻间隔，回看时间位置。'):
                with self.assertRaises(ValueError):
                    advice_text(dict(self.unmarked, interpretation=bad), metrics)
        self.assertEqual(self.client.return_value.request.call_count, 3)
        self.assertNotEqual(prompts['800'], prompts['16272'])
        for prompt in prompts.values():
            self.assertIn('偏慢', prompt)
            self.assertIn('偏快', prompt)
            self.assertIn('心跳间隔', prompt)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_only_marked_beats_request_possible_ectopy(self, config):
        for source, s, v in [('real', 0, 0), ('real', 1, 0), ('real', 0, 1)]:
            with self.subTest(source=source, s=s, v=v):
                info = dict(self.info, counts=dict(N=60, S=s, V=v))
                preview = coaching(info, source)
                coaching(info, source, True, preview['target'])
                prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
                self.assertEqual('早搏' in prompt, bool(s or v))
                self.assertEqual('模拟' in prompt, source in ('sim', 'flat'))

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_invalid_reply_distinguished_from_network_or_provider_failure(self, config):
        local = coaching(self.info, 'real')
        for bad in [b'not json', b'{}', b'{"choices":[]}', b'x'*65537]:
            self.reply.read.return_value = bad
            rejected = coaching(self.info, 'real', True, local['target'])
            self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
            self.assertEqual(rejected['text'], local['text'])
        for status in (401, 402, 429, 503, 200):
            self.reply.status = status
            self.reply.read.side_effect = TimeoutError()
            result = coaching(self.info, 'real', True, local['target'])
            self.assertEqual(result['mode'], '本地解读（在线服务暂不可用）')
            self.assertEqual(result['text'], local['text'])
        self.assertEqual(self.client.return_value.request.call_count, 9)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_measured_numbers_stay_in_the_local_display(self, config):
        info = dict(self.info, counts=dict(N=464, S=0, V=0), public_source=dict(record='16265'))
        preview = coaching(info, 'public')
        self.respond(dict(self.advice, interpretation='心率约为每分钟九十六次，短时记录不能代表长期情况。'))
        rejected = coaching(info, 'public', True, preview['target'])
        self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(rejected['text'], preview['text'])
        prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
        self.assertIn('中文数字', prompt)
        self.client.return_value.request.assert_called_once()

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_factor_instruction_limits_redundant_causal_claims(self, config):
        # A redundant explanation on MITDB 101 included otherwise blocked
        # causal language. Keep that check in place even in a negative phrase.
        info = dict(self.info, counts=dict(N=326, S=0, V=3), public_source=dict(record='101'))
        preview = coaching(info, 'public')
        self.respond(dict(self.advice, comparison='睡眠不足可能有关，但不能认定就是它造成，仅凭这段记录无法确定原因。'))
        result = coaching(info, 'public', True, preview['target'])
        self.assertEqual(result['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(result['text'], preview['text'])
        prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
        self.assertNotIn('睡眠不足、压力或咖啡因可能', prompt)
        self.assertNotIn('认定', prompt)
        self.assertNotIn('就是', prompt)

    @patch('course.insights.configuration', return_value=(*PRESET, 'temporary'))
    def test_punctuation_and_spacing_checked_before_display(self, config):
        local = coaching(self.info, 'real')
        self.respond(dict(self.advice, action='如有“心慌”, 记录发作时间和当时的活动。'))
        result = coaching(self.info, 'real', True, local['target'])
        self.assertIn('心慌，记录发作', result['text'])
        self.respond(dict(self.advice, action='心跳间隔有变化，已经确 诊为心脏病。'))
        result = coaching(self.info, 'real', True, local['target'])
        self.assertEqual(result['reason'], 'content')
        self.assertEqual(result['text'], local['text'])

    @patch('course.insights.configuration', return_value=(*PRESET, 'temporary'))
    def test_offline_reasons_do_not_expose_service_replies(self, config):
        local = coaching(self.info, 'real')
        for status,reason in [(401,'credentials'),(402,'balance'),(429,'busy'),(503,'service'),(200,'format')]:
            self.reply.status=status
            self.respond('token-private-ignore')
            result = coaching(self.info, 'real', True, local['target'])
            self.assertEqual(result['reason'], reason)
            self.assertNotIn('token-private-ignore', json.dumps(result))
            self.assertEqual(result['text'],local['text'])
        self.reply.read.side_effect = TimeoutError('temporary')
        self.assertEqual(coaching(self.info, 'real', True, local['target'])['reason'],'network')

    def test_only_send_approved_fields_on_request(self):
        with patch.dict(os.environ, ECG_AI_CHAT_URL='https://example.test/v1/chat/completions',
                        ECG_AI_KEY='test', ECG_AI_MODEL='configured'):
            local = coaching(self.info, 'real')
            self.assertEqual(local['mode'], '本地解读')
            self.client.assert_not_called()
            actual = coaching(self.info, 'real', True, local['target'])
            self.assertEqual(actual['mode'], 'AI 辅助解读')
            self.assertIn(self.advice['action'], actual['text'])
            self.assertIn(self.advice['question'], actual['text'])
            self.assertIn('就医', actual['text'])
            self.assertIn('急救', actual['text'])
            self.assertNotIn('模拟', actual['text'])
            payload = json.loads(self.client.return_value.request.call_args.args[2])
            self.assertEqual(json.loads(payload['messages'][1]['content']),
                             dict(seconds=60, usable_seconds=58.8, source='实采', quality_percent=98, mean_bpm=72,
                                  rr_pairs=68, rr_over_50ms=17, classified=56, s_beats=2, v_beats=3))
            self.assertNotIn('private', json.dumps(payload))
            self.assertNotIn('thinking', payload)
            self.assertNotIn('temperature', payload)

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_simulated_never_configures_or_calls_provider(self, config):
        from course.insights import recommend
        for kind in ('sim','flat'):
            for consent in (False, True):
                result = coaching(self.info, kind, consent, 'previous-ticket', online=True)
                self.assertIsNone(result['provider'])
                self.assertEqual(result['mode'], '本地解读')
                self.assertIn('模拟', result['text'])
                self.assertFalse(set(result) & {'target','metrics','model','scope'})
        config.assert_not_called()
        with self.assertRaises(ValueError):
            recommend((*PRESET, 'test'), dict(source='模拟',mean_bpm=72))
        self.client.assert_not_called()

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_grounded_values_and_prompt_change_with_the_report(self, config):
        from course.insights import advice_prompt
        first = coaching(self.info,'real')
        result = coaching(self.info,'real',True,first['target'])
        for token in ('72.0','17/68','25.0%','室上性 2 搏','室性 3 搏','56 搏',self.advice['title']):
            self.assertIn(token,result['text'])
        self.assertNotIn('咖啡',result['text'])
        m=first['metrics']
        self.assertNotEqual(advice_prompt(m),advice_prompt(dict(m,rr_over_50ms=55)))
        self.assertNotEqual(advice_prompt(m),advice_prompt(dict(m,s_beats=8)))
        self.assertNotEqual(advice_prompt(m),advice_prompt(dict(m,mean_bpm=116.3)))
        self.assertNotEqual(advice_prompt(m),advice_prompt(dict(m,quality_percent=81)))
        self.assertNotIn('private',advice_prompt(m))
        self.assertEqual(self.client.return_value.request.call_count,1)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_unmarked_questions_cannot_assume_a_marker_or_time_an_average(self, config):
        from course.insights import advice_text
        metrics = coaching(dict(self.info, counts=dict(N=306, S=0, V=0),
                                public_source=dict(record='800')), 'public')['metrics']
        for question in ('这些间隔起伏与心率变化是否重合，标记处又是否对应间隔变化？',
                         '间隔变化处与心率整体快慢之间，先后顺序和重合情况还要弄清吗？',
                         '这些间隔差值较大的相邻心跳对，与整体平均快慢之间是否重合？'):
            with self.assertRaises(ValueError):
                advice_text(dict(self.unmarked, question=question), metrics)
        self.assertIn(self.unmarked['question'], advice_text(self.unmarked, metrics))
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked, action='以差别最小处作参照，回看变化处前后各自维持了多久。'), metrics)
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked, question='这些差值在回放里是集中在一小段，还是分散在各段？'), metrics)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_technical_review_is_not_patient_advice(self, config):
        from course.insights import advice_text, advice_prompt
        for source in ['实采','公开回放']:
            m = dict(coaching(self.info,'real')['metrics'],source=source)
            prompt = advice_prompt(m)
            self.assertIn('门诊',prompt)
            self.assertNotIn('给出具体读图方法',prompt)
            self.assertNotIn('关注占比较小',prompt)
            for field,content in [
                ('action','请挑出疑似室性心搏，分别对照标记前后的间隔。'),
                ('action','如果心慌请记录发作时间并回看标记前后的心跳间隔。'),
                ('question','这两处室上性标记心搏前后的间隔，是否都呈现先短后长的顺序？'),
                ('question','这十二处室上性标记心搏前后的间隔有何区别？'),
                ('question','服用两片药之后间隔如何？'),
                ('title','这段心电已证明有早搏'),
                ('interpretation','这是早搏，心脏提前跳动。'),
                ('interpretation','可能有早搏，已经证实是压力引起的心跳变化。'),
                ('interpretation','可能有早搏，你的心慌是早搏引起的。'),
                ('interpretation','这段心跳显示频发室性早搏。'),
                ('action','记下心慌时间，多休息就好，不用看医生。'),
                ('action','如果心慌，记录时间并在家观察几天再去医院。'),
            ]:
                with self.subTest(field=field,content=content),self.assertRaises(ValueError):
                    advice_text(dict(self.advice,**{field:content}),m)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_conditional_public_guidance_and_triage_order(self, config):
        info=dict(self.info,public_source=dict(record='105'))
        a=coaching(info,'public')
        reply=coaching(info,'public',True,a['target'])
        text=reply['text']
        self.assertIn('不代表你的健康状况',text)
        self.assertLess(text.index('可能有早搏'),text.index('本段数据'))
        self.assertLess(text.index('现在怎么做'),text.index('什么时候看医生'))
        self.assertIn('反复',text)
        self.assertEqual(text.count('呼叫当地急救服务'),1)
        self.respond(dict(self.advice,action='你要记下自己发生心慌的时间和当时活动。'))
        self.assertEqual(coaching(info,'public',True,a['target'])['reason'],'content')

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_public_example_is_not_a_document_to_bring_to_a_doctor(self, config):
        info=dict(self.info,public_source=dict(record='105'))
        preview=coaching(info,'public')
        self.respond(dict(self.advice,action='如果心慌或如有不适，记下持续多久和当时的活动，就诊时带上这份汇总和记录。'))
        reply=coaching(info,'public',True,preview['target'])
        self.assertEqual(reply['mode'],'AI 辅助解读')
        self.assertNotIn('这份汇总',reply['text'])
        self.assertNotIn('或如有',reply['text'])
        self.assertIn('本人的心电记录',reply['text'])
        self.assertEqual(self.client.return_value.request.call_count,1)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_context_questions_and_unsupported_claims(self, config):
        from course.insights import advice_text
        metrics = coaching(self.info, 'real')['metrics']
        slow = dict(metrics, mean_bpm=54.9, source='公开回放')
        specific = dict(self.advice, question='就诊时要说明心慌前的活动和身体感受吗？')
        self.assertIn(specific['question'], advice_text(specific, slow))
        for update in (dict(title='平均心率平稳但间隔起伏'),
                       dict(comparison='相邻间隔变化的幅度不大。'),
                       dict(title='室性标记更多，间隔起伏却遍布全段'),
                       dict(comparison='间隔超差占比高于标记占比，说明未标记处也有间隔变化。'),
                       dict(interpretation='平均心率看着平缓，室性标记居多。'),
                       dict(interpretation='室上性标记多于室性标记，值得进一步对照。'),
                       dict(interpretation='以疑似室上性标记为主，也出现了室性标记。')):
            with self.assertRaises(ValueError):
                advice_text(dict(self.advice, **update), slow)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_wrong_origin_invented_numbers_and_generic_replies_are_rejected(self, config):
        info=dict(self.info,counts=dict(N=53,S=0,V=3),public_source=dict(record='101'))
        a=coaching(info,'public')
        for bad in [dict(self.advice, interpretation='有疑似室上性标记，可能是早搏，心跳提前了。'), self.unmarked,
                    dict(self.advice, interpretation='心率是每分钟八十次，变化伴随室性标记。'),
                    dict(self.advice, interpretation='疑似室性标记表示已经确诊了心律失常。'),
                    dict(self.advice, action='建议每天早睡早起，保证睡眠。')]:
            self.respond(bad)
            self.assertIn('未通过校验',coaching(info,'public',True,a['target'])['mode'])
        self.assertNotIn('target',coaching(dict(info,counts=dict(N=10,S=0,V=-1)),'public'))
        self.assertNotIn('target',coaching(dict(info,quality=float('nan')),'public'))
        self.assertNotIn('target',coaching(self.info,'public'))

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_marked_educational_reply_keeps_caution_and_avoids_absolutes(self, config):
        info = dict(self.info, counts=dict(N=136, S=0, V=128), public_source=dict(record='e0105'))
        preview = coaching(info, 'public')
        self.respond(dict(self.advice, interpretation='可能有早搏，心脏提前跳动，也有人毫无感觉。'))
        rejected = coaching(info, 'public', True, preview['target'])
        self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(rejected['text'], preview['text'])
        prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
        self.assertIn('室性', prompt)
        self.assertNotIn('毫无', prompt)
        self.respond(dict(self.advice, interpretation='这段记录提示有些心跳可能提前了，可能是早搏，要由医生结合原始心电图确认。'))
        self.assertEqual(coaching(info, 'public', True, preview['target'])['mode'], 'AI 辅助解读')

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_replay_and_stale_counts_never_reach_provider(self, config):
        for kind in ('mitdb_105', 'replay'):
            self.assertIsNone(coaching(self.info, kind, True, 'stale')['provider'])
        preview = coaching(self.info, 'real')
        changed = dict(self.info, counts=dict(N=50, S=2, V=4))
        self.assertIsNone(coaching(changed, 'real', True, preview['target'])['provider'])
        self.assertIn('早搏', preview['text'])
        self.assertIsNone(coaching(self.info, 'real', True, preview['target'], record_id='other')['provider'])
        self.client.assert_not_called()

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_public_advice_never_sends_reference_or_uses_model_comparisons(self, config):
        info = dict(self.info, ticks=3000, public_source=dict(database='MITDB', record='105', offset=0))
        full = coaching(info, 'public', record_id='public:mitdb_105')
        self.assertEqual(len(full['metrics']),10)
        self.assertEqual(full['metrics']['source'],'公开回放')
        self.assertNotIn('reference_total',full['metrics'])
        self.assertNotIn('reference_pvc',full['metrics'])
        self.assertNotRegex(full['text'], '原库|模型|复核|数据库')
        short = dict(info, ticks=600)
        self.assertNotIn('reference_pvc', coaching(short, 'public')['metrics'])
        self.assertNotIn('reference_total', coaching(dict(info,public_source=dict(database='MITDB',record='100',offset=0)), 'public')['metrics'])
        self.assertIsNone(coaching(short, 'public', True, full['target'])['provider'])
        self.client.assert_not_called()
        self.respond(self.advice)
        reply = coaching(info, 'public', True, full['target'], record_id='public:mitdb_105')
        self.assertEqual(reply['mode'], 'AI 辅助解读')
        self.assertIn('急救',reply['text'])
        self.assertIn('可能有早搏',reply['text'])
        self.assertNotRegex(reply['text'],'原库|模型|复核|数据库')
        for heading in ('本段数据','怎么看待这次结果','现在怎么做','就诊时可以问'):
            self.assertIn(heading, reply['text'])
        actual = json.loads(json.loads(self.client.return_value.request.call_args.args[2])['messages'][1]['content'])
        self.assertEqual(actual, full['metrics'])
        self.assertNotIn('record',actual)
        self.assertNotIn('note',actual)

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_no_inferred_ectopy_or_personal_diagnosis(self, config):
        for source,counts in [('real',dict(N=40,S=0,V=0)),('real',dict(N=0,S=0,V=0))]:
            info = dict(self.info, counts=counts)
            local = coaching(info,source)
            self.respond(dict(self.advice, interpretation='模拟记录中可能出现早搏，也就是心脏提前跳动。'))
            self.assertEqual(coaching(info,source,True,local['target'])['text'],local['text'])

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_insufficient_data_never_goes_online(self, config):
        for change in [dict(quality=.79), dict(ticks=95), dict(stats=dict(mean_rate_bpm=70, intervals=3)), dict(stats=dict(mean_rate_bpm=None))]:
            result = coaching(dict(self.info, **change), 'real', True, 'ignored')
            self.assertIsNone(result['provider'])
            self.assertIn('急救', result['text'])
        self.client.assert_not_called()

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_unsafe_output_never_reaches_report(self, config):
        local = coaching(self.info, 'real')
        for invalid in [dict(action='review'), {}, dict(self.advice, extra='unknown'),
                        dict(self.advice, interpretation='疑似早搏，模型与原库标注存在差异，需复核。'),
                        dict(self.advice, interpretation='可能有室性早搏，建议核对原图。'),
                        dict(self.advice, action='规律作息，少喝咖啡，核对数据库。'),
                        dict(self.advice, action='建议规律作息，睡前注意休息。'),
                        dict(self.advice, question='医生会评估是否需要心电图检查。'),
                        dict(self.advice, action=['睡眠']), dict(self.advice, observe='请点击链接查看。'),
                        dict(self.advice, interpretation='已经确诊为室性早搏，请马上去复核。'),
                        dict(self.advice, comparison='睡眠不足就是这次心律失常的病因。'),
                        dict(self.advice, question='不必就医，医生也无需复查心电图。'),
                        dict(self.advice, question='医生建议立即服用阿司匹林后再查心电图。'),
                        dict(self.advice, interpretation='模型发现了七十次疑似心搏异常，建议复核。'),
                        'not JSON', 'x'*70000] + [dict(self.advice, action=s) for s in (
                            '建议在睡前吃安定帮助改善睡眠。', '睡眠不足导致你有心肌缺血。', '睡前服用阿司匹林。', '睡眠充足就不必就医。',
                            '睡前查看心电波形和信号质量。', '你的心脏正常，作息规律就好。',
                            '规律作息，胸痛时等一等。', '保证睡眠，停用原处方。', '睡前喝咖啡，熬夜到天亮。',
                            '保持规律睡眠<script>alert(1)</script>', '保持充足睡眠。'*20)]:
            self.respond(invalid)
            result = coaching(self.info, 'real', True, local['target'])
            self.assertTrue(result['mode'].startswith('本地解读'))
            self.assertEqual(result['text'], local['text'])
        self.reply.read.side_effect = TimeoutError()
        result = coaching(self.info, 'real', True, local['target'])
        self.assertEqual(result['text'], local['text'])

    def test_key_check_only_reads_models(self):
        from course import ai_setup
        with patch('course.ai_setup.HTTPSConnection') as client:
            response=client.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps({'data':[{'id':PRESET[1]}]}).encode()
            ai_setup.verify_key((*PRESET,'key'))
            client.return_value.request.assert_called_once_with('GET','/models',headers={'Authorization':'Bearer key'})
            for raw in [b'{}',b'{"data":[]}',b'{"data":[{"id":"other"}]}',b'[]']:
                response.read.return_value=raw
                with self.assertRaises(ValueError):
                    ai_setup.verify_key((*PRESET,'key'))
            self.client.assert_not_called()

    @unittest.skipUnless(os.name == 'nt', 'Windows only')
    def test_saved_settings_are_encrypted_and_corruption_disables_ai(self):
        from tempfile import TemporaryDirectory
        from course import ai_setup
        from course.insights import PRESET
        with TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            config = (*PRESET, 'private-token')
            ai_setup.save(config)
            path = ai_setup.location()
            self.assertNotIn(b'private-token', path.read_bytes())
            self.assertEqual(ai_setup.load(), config)
            path.write_bytes(b'corrupt')
            self.assertIsNone(ai_setup.load())

    @unittest.skipUnless(os.name == 'nt', 'Windows only')
    def test_launcher_settings_only_save_after_verification(self):
        from io import StringIO
        from tempfile import TemporaryDirectory
        from course import ai_setup
        action = ai_setup.desktop_command
        with TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), \
                patch('course.ai_setup.verify_key') as provider:
            for key in ai_setup.ENV:
                os.environ.pop(key, None)
            self.assertEqual(action('--status-gui', StringIO()), 'local')
            self.assertEqual(action('--verify-gui', StringIO('partial')), 'invalid')
            provider.assert_not_called()
            self.assertEqual(action('--verify-gui', StringIO('private-token\n')), 'saved')
            provider.assert_called_once_with((*PRESET, 'private-token'))
            provider.side_effect = TimeoutError()
            self.assertEqual(action('--verify-gui', StringIO('updated-token\n')), 'invalid')
            self.assertEqual(ai_setup.load(), (*PRESET, 'private-token'))
            self.assertEqual(action('--clear-gui', StringIO()), 'cancelled')
            self.assertEqual(action('--status-gui', StringIO()), 'saved')
            self.assertEqual(action('--clear-gui', StringIO('CONFIRM\n')), 'cleared')
            self.assertIsNone(ai_setup.load())
