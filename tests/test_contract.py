import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from moju_contract import load,plan,verify,validate


class Contracts(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)/'repo'
        self.root.mkdir()
        self.job,auto=plan(['--root',str(self.root),'--job',str(self.root.parent/'job'),'test','--item','A1:x','--auto'])
        self.assertTrue(auto)
        self.c=load(self.job)

    def run_commands(self,*specs):
        self.c['verify']['commands']=list(specs)
        return verify(self.root,self.job,1,self.c,[],True)

    def test_schema(self):
        for key,value in [('limit',False),('scope',{'allow':['../foo']}),('items',{'A1':{'text':'foo','verify':['no']}}),('milestones',[{'id':'M1','title':'x','items':['A2']}])]:
            with self.assertRaises(ValueError): validate(dict(self.c,**{key:value}))

    def test_legacy(self):
        c={'goal':'a','items':{'A1':'x'},'scope':'x','limit':1}
        self.assertEqual(validate(c),c)

    def test_duplicate(self):
        (self.job/'job.json').write_text('{"a":0,"a":1}')
        with self.assertRaisesRegex(ValueError,'Duplicate'):load(self.job)

    def test_consent(self):
        with patch('subprocess.Popen') as p:
            with self.assertRaises(PermissionError):verify(self.root,self.job,1,self.c,[],False)
            p.assert_not_called()
        self.assertFalse((self.job/'verify-001').exists())

    def test_tails(self):
        a=self.run_commands(dict(id='x',cmd=[sys.executable,'-c','print("x"*6000);exit(3)']))
        self.assertEqual(a['x']['exit'],3)
        self.assertEqual(len(a['x']['tail']),4096)
        self.assertEqual(json.loads((self.job/'verify-001'/'verify.json').read_text()),a)
        b=self.run_commands(dict(id='x',cmd=[sys.executable,'-V']))
        self.assertNotEqual(a['x']['source'],b['x']['source'])
        self.assertEqual(b['x']['exit'],0)

    def test_cwd(self):
        with self.assertRaises(ValueError):self.run_commands(dict(id='x',cmd='pwd',cwd='..'))

    def test_timeout(self):
        a=self.run_commands(dict(id='x',cmd=[sys.executable,'-c','import time;time.sleep(5)'],timeout=1))
        self.assertIsNone(a['x']['exit'])
        self.assertTrue(a['x']['timed_out'])
