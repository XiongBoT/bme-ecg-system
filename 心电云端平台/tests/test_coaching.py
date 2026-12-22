import json
import os
import unittest
from unittest.mock import patch
from course.insights import coaching


class CoachingTests(unittest.TestCase):
    def test_only_send_approved_fields_on_request(self):
        info = dict(ticks=600, quality=.98, stats=dict(mean_rate_bpm=72), note='private')
        with patch.dict(os.environ, ECG_AI_CHAT_URL='https://example.test/v1/chat/completions',
                        ECG_AI_KEY='test', ECG_AI_MODEL='configured'), patch('course.insights.HTTPSConnection') as client:
            local = coaching(info,'real')
            self.assertEqual(local['mode'],'本地解读')
            self.assertIsNone(coaching(dict(info,quality=.2),'real',True)['provider'])
            client.assert_not_called()
            reply = client.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps({'choices':[{'message':{'content':'{"action":"context"}'}}]}).encode()
            self.assertEqual(coaching(info,'real',True,local['target'])['mode'],'AI 辅助解读')
            payload = json.loads(client.return_value.request.call_args.args[2])
            self.assertEqual(set(json.loads(payload['messages'][1]['content'])),
                             {'seconds','usable_seconds','source','quality_percent','mean_bpm'})
            reply.read.return_value = b'{"choices":[{"message":{"content":"arbitrary text"}}]}'
            self.assertIn('本地解读',coaching(info,'sim',True,coaching(info,'sim')['target'])['mode'])
            reply.read.side_effect = TimeoutError()
            self.assertIn('本地解读',coaching(info,'real',True,local['target'])['mode'])

    def test_deepseek_consent_and_safe_fallback(self):
        from course.insights import PRESET
        info = dict(ticks=600, quality=.98, stats=dict(mean_rate_bpm=72))
        with patch('course.insights.configuration', return_value=(*PRESET, 'private-token')), patch('course.insights.HTTPSConnection') as client:
            local = coaching(info, 'sim')
            self.assertNotIn('平均心率', local['text'])
            self.assertNotIn('秒', local['text'])
            self.assertIn('不提供诊断', local['text'])
            self.assertEqual(local['provider'], 'api.deepseek.com')
            self.assertEqual(local['model'], 'deepseek-flash')
            self.assertNotIn('private-token', json.dumps(local))
            self.assertIn('本地解读', coaching(info, 'sim', True, 'stale')['mode'])
            client.assert_not_called()
            reply = client.return_value.getresponse.return_value
            reply.status = 200
            for content, mode in [('{"action":"repeat"}', 'AI'), ('{"action":"journal"}', '本地'),
                                  ('{"action":"review","extra":"text"}', '本地'), ('{}', '本地')]:
                reply.read.return_value = json.dumps({'choices':[{'message':{'content':content}}]}).encode()
                result = coaching(info, 'sim', True, local['target'])
                self.assertTrue(result['mode'].startswith(mode))
            args = client.return_value.request.call_args.args
            self.assertEqual(args[:2], ('POST', '/chat/completions'))
            self.assertEqual(json.loads(args[2])['thinking'], {'type':'disabled'})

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
