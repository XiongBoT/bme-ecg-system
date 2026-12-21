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
            self.assertEqual(coaching(info,'real')['mode'],'本地解读')
            self.assertIsNone(coaching(dict(info,quality=.2),'real',True)['provider'])
            client.assert_not_called()
            reply = client.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps({'choices':[{'message':{'content':'{"action":"context"}'}}]}).encode()
            self.assertEqual(coaching(info,'real',True)['mode'],'AI 辅助解读')
            payload = json.loads(client.return_value.request.call_args.args[2])
            self.assertEqual(set(json.loads(payload['messages'][1]['content'])),
                             {'seconds','usable_seconds','source','quality_percent','mean_bpm'})
            reply.read.return_value = b'{"choices":[{"message":{"content":"arbitrary text"}}]}'
            self.assertIn('本地解读',coaching(info,'sim',True)['mode'])
            reply.read.side_effect = TimeoutError()
            self.assertIn('本地解读',coaching(info,'real',True)['mode'])
