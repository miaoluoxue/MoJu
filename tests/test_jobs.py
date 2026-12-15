import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import moju
import moju_jobs


class Jobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'repo'
        self.root.mkdir()
        self.job = self.root.parent/'job'
        self.app = moju.MoJu(self.root,self.job)
        self.app.create_project('example')

    def fake(self,root,job,ids,**kwargs):
        folder = job / ('turn-%03d' % (len(list(job.glob('turn-*')))+1))
        folder.mkdir()
        (folder/'events.jsonl').write_text(json.dumps(dict(type='turn.completed',usage=dict(input_tokens=20,output_tokens=5))))
        return moju.Result(0,'ok',folder,{})

    def test_pause(self):
        self.app.stop()
        self.assertTrue((self.job/'STOP').exists())
        with patch('moju.run', self.fake):
            self.assertEqual(self.app.resume().code,0)
        self.assertFalse((self.job/'STOP').exists())

    def test_budget(self):
        with patch('moju.run',self.fake):
            self.app.resume()
            self.assertEqual(self.app.resume(token_limit=25).code,2)
        self.assertEqual(len(self.app.status()['turns']),1)

    def test_duplicate(self):
        with self.assertRaises(FileExistsError): self.app.create_project('no')

    def test_retry_stops(self):
        tests=self.root/'tests'; tests.mkdir()
        (tests/'test_sample.py').write_text('import unittest\nclass T(unittest.TestCase):\n def test_a(self):self.fail()\n')
        with patch('moju.run',self.fake):
            self.assertEqual(self.app.resume(verify=True,rounds=3).code,7)
        self.assertEqual(len(self.app.status()['turns']),2)

    def test_no_tests(self):
        (self.root/'tests').mkdir()
        with patch('moju.run',self.fake):
            self.assertEqual(self.app.resume(verify=True).code,5)

    def test_report(self):
        output=self.job/'view.html'
        with patch('moju.run',self.fake): self.app.resume()
        moju_jobs.main(['dashboard',str(self.job),'-o',str(output)])
        self.assertIn('turn-001',output.read_text(encoding='utf-8'))
