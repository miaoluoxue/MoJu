import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from moju_audit import capture, audit


class Audit(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name)/'repo'; self.root.mkdir()
        self.turn=Path(d.name)/'turn-001'; self.turn.mkdir()
        subprocess.run(['git','init','-q'],cwd=self.root,check=True)
        self.test=self.root/'test_it.py'
        self.test.write_text('assert True\n')
        subprocess.run(['git','add','test_it.py'],cwd=self.root,check=True)
        (self.root/'dirty').write_text('TODO')
        capture(self.root,self.turn,'before')

    def run_audit(self,**kwargs):
        capture(self.root,self.turn,'after')
        return audit(self.root,self.turn,kwargs,0)

    def test_dirty_baseline(self):
        self.assertFalse(self.run_audit()['flags'])
        self.test.unlink()
        findings=self.run_audit(scope={'allow':['**'],'forbid':['test*']})
        self.assertEqual({'test_deleted','test_weakening','out_of_scope'},{x['rule'] for x in findings['flags']})

    def test_patterns(self):
        credential='example'+'0'*12
        self.test.write_text('pytest.skip()\nexcept Exception:\n    pass\npassword = '+credential+'\n')
        result=self.run_audit()
        rules={x['rule']:x['line'] for x in result['flags']}
        self.assertEqual(rules['test_skipped'],1)
        self.assertEqual(rules['stub_or_placeholder'],3)
        self.assertEqual(rules['swallowed_error'],3)
        self.assertEqual(rules['secret_leak'],4)
        for path in self.turn.iterdir(): self.assertNotIn(credential,path.read_text())

    def test_claims(self):
        cmd={'type':'command_execution','command':"bash -lc 'npm test'",'exit_code':1}
        report={'results':{'A1':{'status':'pass','proof':'`npm test` and `npm run build`'}},'artifacts':['missing']}
        (self.turn/'report.json').write_text(json.dumps(report))
        log=self.turn/'events.jsonl'
        log.write_text(json.dumps({'type':'item.completed','item':cmd}))
        result=self.run_audit(research=True)
        rules=[x['rule'] for x in result['flags']]
        self.assertEqual(rules.count('report_contradiction'),2)
        self.assertIn('missing_artifact',rules);self.assertIn('missing_research',rules)
        self.assertEqual(result['evidence']['commands'][0]['source'],'events.jsonl#L1')

    def test_ignore(self):
        (self.root/'example.py').write_text('TODO')
        options={'stub_or_placeholder':{'ignore':['example.*'],'reason':'sample'},'out_of_scope':{'ignore':['*'],'reason':'x'}}
        result=self.run_audit(scope={'allow':['tests/*']},audit={'rules':options})
        self.assertIn('out_of_scope',[x['rule'] for x in result['flags']])
        self.assertEqual(result['ignored'][0]['reason'],'sample')
