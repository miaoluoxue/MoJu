import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import moju


class TestMoju(unittest.TestCase):
    def test_ids(self):
        with self.assertRaises(ValueError): moju.run('.', '.', ['bad'])

    def test_bad_timeout(self):
        with self.assertRaises(ValueError): moju.run('.', '.', ['A1'], timeout=0)

    @unittest.skipIf(os.name=='nt','POSIX mock CLI')
    def test_mock_cli(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);cli=base/'mock';root=base/'工作区';job=base/'任务 1'
            root.mkdir();job.mkdir()
            (job/'job.json').write_text('{"items":{"A1":"x"},"goal":"g","scope":"s","limit":2}')
            (job/'brief.txt').write_text('test')
            cli.write_text('''#!/usr/bin/env python3
import sys,json,os
a=sys.argv
if '--version' in a: print('mock');sys.exit()
if '--help' in a: print('--sandbox\\n--skip-git-repo-check\\n--ephemeral'+('' if os.getenv('LEGACY') else '\\n--output-schema\\n--json'));sys.exit()
if '--json' not in a:print('WH_OK');sys.exit()
r={'result':'WH_OK'} if 'read-only' in a else {'results':{'A1':{'status':'pass','proof':'test'}},'shortfalls':[]}
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps(r)}}))
print('{"type":"turn.completed"}')
''');cli.chmod(0o700)
            with patch.dict(os.environ,CODEX_BIN=str(cli),LEGACY=''):
                self.assertTrue(moju.doctor()['structured'])
                self.assertEqual(moju.probe().code,0)
                result=moju.run(root,job,['A1'])
                self.assertEqual(result.code,0,result.message)
                self.assertEqual(result.report['results']['A1']['proof'],'test')
                os.environ['LEGACY']='1'
                self.assertFalse(moju.doctor()['structured'])
                self.assertEqual(moju.run(root,job,'A1').code,2)
                self.assertEqual(moju.probe(plain=True).code,0)
                plain=moju.run(root,job,'A1',plain=True)
                self.assertEqual(plain.code,6)
                self.assertEqual(plain.report.strip(),'WH_OK')
                self.assertEqual(moju.run(root,job,'A1',plain=True).code,2)
