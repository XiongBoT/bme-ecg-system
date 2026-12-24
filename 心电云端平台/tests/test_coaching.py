import json
import os
import unittest
from unittest.mock import patch
from course.insights import PRESET, coaching


class CoachingTests(unittest.TestCase):
    def setUp(self):
        self.info = dict(ticks=600, quality=.98, stats=dict(mean_rate_bpm=72, intervals=70, successive_pairs=68, prr50_percent=25),
                         counts=dict(N=51, S=2, V=3), note='private')
        self.advice = dict(title='两类标记和间隔变化有关吗？',
                           interpretation='这段记录同时有疑似室上性和室性标记。平均心率无法描述个别心搏提前的程度。',
                           comparison='间隔差值描述相邻心跳的时间变化，不能说明标记出现在何处。',
                           action='对照标记前后的心跳间隔，在记录上找出变化出现的位置。',
                           question='间隔改变与这两类标记是否出现在同一时段？')
        self.unmarked = dict(title='平均心率能反映间隔的起伏吗？',
                             interpretation='心跳间隔之间有差异，平均心率只能概括这段记录的整体速度。',
                             comparison='仅凭差值比例无法确定间隔变化是集中出现还是分散在各处。',
                             action='选择不同时间段，比较前后相邻心跳间隔的变化。',
                             question='间隔的变化集中在记录开头还是末尾？')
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
        self.respond(dict(self.advice, action='对照“标记”前后的心跳间隔, 记录变化出现的位置。'))
        result = coaching(self.info, 'real', True, local['target'])
        self.assertIn('心跳间隔，记录变化', result['text'])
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
        action = '以差别最小处作参照，回看变化处前后各自维持了多久。'
        self.assertIn(action, advice_text(dict(self.unmarked, action=action), metrics))
        question = '这些较大差值在回放里是集中在一小段，还是分散在各段？'
        self.assertIn(question, advice_text(dict(self.unmarked, question=question), metrics))
        with self.assertRaises(ValueError):
            advice_text(dict(self.unmarked, question=question), dict(metrics, rr_over_50ms=0))

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_a_count_in_a_marker_reference_is_verified_then_omitted(self, config):
        from course.insights import advice_text
        m = dict(coaching(self.info,'real')['metrics'],source='公开回放')
        question = '这两处室上性标记心搏前后的间隔，是否都呈现先短后长的顺序？'
        answer = dict(self.advice,question=question)
        self.assertIn('这些室上性标记心搏',advice_text(answer,m))
        for wrong in (dict(m,s_beats=12),dict(m,s_beats=1),dict(m,s_beats=0)):
            with self.assertRaises(ValueError):
                advice_text(answer,wrong)
        for bad in ('这十二处室上性标记心搏前后的间隔有何区别？','服用两片药之后间隔如何？'):
            with self.assertRaises(ValueError):
                advice_text(dict(answer,question=bad),m)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_context_questions_and_unsupported_claims(self, config):
        from course.insights import advice_text
        metrics = coaching(self.info, 'real')['metrics']
        slow = dict(metrics, mean_bpm=54.9, source='公开回放')
        specific = dict(self.advice, question='这段记录时的活动和身体状态背景是什么？')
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
        for bad in [self.advice, self.unmarked,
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
        self.respond(dict(self.advice, title='疑似室性标记代表什么？',
                          interpretation='疑似室性标记占已分类心搏的较大部分，需要结合间隔观察。',
                          question='这些标记附近的心跳间隔有何变化？'))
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
        self.assertIn('疑似室上性',reply['text'])
        self.assertNotRegex(reply['text'],'原库|模型|复核|数据库')
        for heading in ('本段数据','对照解读','现在怎么做','可以追问'):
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
