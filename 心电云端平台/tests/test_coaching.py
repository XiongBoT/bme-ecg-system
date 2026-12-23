import json
import os
import unittest
from unittest.mock import patch
from course.insights import PRESET, coaching


class CoachingTests(unittest.TestCase):
    def setUp(self):
        self.info = dict(ticks=600, quality=.98, stats=dict(mean_rate_bpm=72, intervals=70, successive_pairs=68, prr50_percent=25),
                         counts=dict(N=51, S=2, V=3), note='private')
        self.advice = dict(interpretation='这段心跳可能有早搏，也就是心脏提前跳了一下，有时会感觉像漏跳了一拍。',
                           factors='睡眠不足或压力可能影响心跳，无法确认具体原因。',
                           daily='先减少咖啡因摄入，记下心慌的时间、持续多久和当时的活动。',
                           follow_up='如反复心慌，可由医生评估是否需要动态心电图。')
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
        self.respond(dict(self.advice, interpretation='这段记录显示心跳间隔有变化，短时记录无法判断长期情况。'))
        result = coaching(info, 'public', True, preview['target'])
        self.assertEqual(result['mode'], 'AI 辅助解读')
        messages = json.loads(self.client.return_value.request.call_args.args[2])['messages']
        self.assertEqual(json.loads(messages[1]['content']), preview['metrics'])
        self.assertEqual(len(preview['metrics']), 10)
        self.assertNotRegex(messages[0]['content'], '异位|早搏|16265|NSRDB')
        self.assertIn('心跳间隔', messages[0]['content'])
        self.respond(dict(self.advice, interpretation='这段记录看不出早搏，短时记录无法判断长期情况。'))
        rejected = coaching(info, 'public', True, preview['target'])
        self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(rejected['text'], preview['text'])
        self.assertNotIn('早搏', rejected['text'])
        self.assertEqual(self.client.return_value.request.call_count, 2)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_only_marked_beats_request_possible_ectopy(self, config):
        for source, s, v in [('real', 0, 0), ('sim', 0, 0), ('flat', 0, 0), ('real', 1, 0), ('real', 0, 1)]:
            with self.subTest(source=source, s=s, v=v):
                info = dict(self.info, counts=dict(N=60, S=s, V=v))
                preview = coaching(info, source)
                coaching(info, source, True, preview['target'])
                prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
                self.assertEqual('可能有早搏' in prompt, bool(s or v))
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
        self.respond(dict(self.advice, factors='睡眠不足可能有关，但不能认定就是它造成，仅凭这段记录无法确定原因。'))
        result = coaching(info, 'public', True, preview['target'])
        self.assertEqual(result['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(result['text'], preview['text'])
        prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
        self.assertIn('factors 只写一句', prompt)
        self.assertNotIn('认定', prompt)
        self.assertNotIn('就是', prompt)

    def test_only_send_approved_fields_on_request(self):
        with patch.dict(os.environ, ECG_AI_CHAT_URL='https://example.test/v1/chat/completions',
                        ECG_AI_KEY='test', ECG_AI_MODEL='configured'):
            local = coaching(self.info, 'real')
            self.assertEqual(local['mode'], '本地解读')
            self.client.assert_not_called()
            actual = coaching(self.info, 'real', True, local['target'])
            self.assertEqual(actual['mode'], 'AI 辅助解读')
            self.assertIn(self.advice['daily'], actual['text'])
            self.assertIn(self.advice['follow_up'], actual['text'])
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
    def test_simulated_advice_and_consent(self, config):
        local = coaching(self.info, 'sim')
        self.assertIn('不提供诊断', local['text'])
        self.assertEqual(local['provider'], 'api.deepseek.com')
        self.assertEqual(local['model'], 'deepseek-flash')
        self.assertNotIn('private-token', json.dumps(local))
        self.assertIn('本地解读', coaching(self.info, 'sim', True, 'stale')['mode'])
        self.client.assert_not_called()
        self.respond(dict(self.advice, interpretation='模拟测量只能展示心跳间隔变化，不能代表个人健康。'))
        result = coaching(self.info, 'sim', True, local['target'])
        self.assertEqual(result['mode'], 'AI 辅助解读')
        self.assertIn('模拟', result['text'])
        self.assertNotIn('s_beats', local['metrics'])
        self.assertNotIn('classified', local['metrics'])
        self.assertEqual(local['scope'], 'patient-v3')
        self.assertNotRegex(result['text'], '平均心率|波形|质量色带|心搏位置')
        args = self.client.return_value.request.call_args.args
        self.assertEqual(args[:2], ('POST', '/chat/completions'))
        self.assertEqual(json.loads(args[2])['thinking'], {'type':'disabled'})
        self.assertEqual(json.loads(args[2])['temperature'], 0)

    @patch('course.insights.configuration', return_value=(*PRESET, 'fixture'))
    def test_marked_educational_reply_keeps_caution_and_avoids_absolutes(self, config):
        info = dict(self.info, counts=dict(N=136, S=0, V=128), public_source=dict(record='e0105'))
        preview = coaching(info, 'public')
        self.respond(dict(self.advice, interpretation='可能有早搏，心脏提前跳动，也有人毫无感觉。'))
        rejected = coaching(info, 'public', True, preview['target'])
        self.assertEqual(rejected['mode'], '本地解读（在线回复未通过校验）')
        self.assertEqual(rejected['text'], preview['text'])
        prompt = json.loads(self.client.return_value.request.call_args.args[2])['messages'][0]['content']
        self.assertIn('也有人没有明显感觉', prompt)
        self.assertNotIn('毫无', prompt)
        self.respond(dict(self.advice, interpretation='可能有早搏，心脏比预期提前跳动，也有人没有明显感觉。'))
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
        self.assertIn('早搏',reply['text'])
        self.assertNotRegex(reply['text'],'原库|模型|复核|数据库')
        for heading in ('可能是什么情况','可能的诱因','现在怎么做','什么时候就医'):
            self.assertIn(heading, reply['text'])
        actual = json.loads(json.loads(self.client.return_value.request.call_args.args[2])['messages'][1]['content'])
        self.assertEqual(actual, full['metrics'])
        self.assertNotIn('record',actual)
        self.assertNotIn('note',actual)

    @patch('course.insights.configuration', return_value=(*PRESET, 'private-token'))
    def test_no_inferred_ectopy_or_personal_diagnosis(self, config):
        for source,counts in [('sim',{}),('real',dict(N=40,S=0,V=0))]:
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
                        dict(self.advice, daily='规律作息，少喝咖啡，核对数据库。'),
                        dict(self.advice, daily='建议规律作息，睡前注意休息。'),
                        dict(self.advice, follow_up='医生会评估是否需要心电图检查。'),
                        dict(self.advice, daily=['睡眠']), dict(self.advice, observe='请点击链接查看。'),
                        dict(self.advice, interpretation='已经确诊为室性早搏，请马上去复核。'),
                        dict(self.advice, factors='睡眠不足就是这次心律失常的病因。'),
                        dict(self.advice, follow_up='不必就医，医生也无需复查心电图。'),
                        dict(self.advice, follow_up='医生建议立即服用阿司匹林后再查心电图。'),
                        dict(self.advice, interpretation='模型发现了七十次疑似心搏异常，建议复核。'),
                        'not JSON', 'x'*70000] + [dict(self.advice, daily=s) for s in (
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
                patch('course.ai_setup.recommend') as provider:
            for key in ai_setup.ENV:
                os.environ.pop(key, None)
            self.assertEqual(action('--status-gui', StringIO()), 'local')
            self.assertEqual(action('--verify-gui', StringIO('partial')), 'invalid')
            provider.assert_not_called()
            self.assertEqual(action('--verify-gui', StringIO('private-token\n')), 'saved')
            self.assertEqual(provider.call_args.args[1]['source'], '模拟')
            provider.side_effect = TimeoutError()
            self.assertEqual(action('--verify-gui', StringIO('updated-token\n')), 'invalid')
            self.assertEqual(ai_setup.load(), (*PRESET, 'private-token'))
            self.assertEqual(action('--clear-gui', StringIO()), 'cancelled')
            self.assertEqual(action('--status-gui', StringIO()), 'saved')
            self.assertEqual(action('--clear-gui', StringIO('CONFIRM\n')), 'cleared')
            self.assertIsNone(ai_setup.load())
