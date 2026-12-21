import unittest
from ui.measurement import auto_upload_allowed


class PersonalUploadTests(unittest.TestCase):
    def test_only_authorised_saved_serial_session(self):
        summary = dict(owner_id='a', source='serial', status='complete', sample_count=36)
        state = dict(recipients=[dict(id='a')], phase='idle', connection='online')
        self.assertTrue(auto_upload_allowed(summary,state,'a'))
        self.assertFalse(auto_upload_allowed(summary,state,None))
        for change in [dict(owner_id='b'),dict(status='failed'),dict(sample_count=0),
                       dict(source='demo'),dict(source='replay'),dict(error='broken')]:
            self.assertFalse(auto_upload_allowed({**summary,**change},state,'a'))
        for change in [dict(connection='unauthorized'),dict(phase='uploading'),dict(recipients=[])]:
            self.assertFalse(auto_upload_allowed(summary,{**state,**change},'a'))
