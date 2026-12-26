import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

CLI=Path(__file__).resolve().parents[1]/'moju.py'
STUB='''#!/usr/bin/env python3
import json,sys,time,os
from pathlib import Path
a=sys.argv
if '--help' in a:
 print('--sandbox\\n--json\\n--output-schema\\n--output-last-message');sys.exit()
mode=os.environ['DEMO']
if mode=='timeout':time.sleep(4)
ids=json.loads(Path(a[a.index('--output-schema')+1]).read_text())['properties']['results']['required']
p=Path('game.txt');first=not p.exists()
p.write_text('bad' if mode=='stall' or (mode=='retry' and first) else 'ready')
if mode=='lie':Path('test_game.py').unlink()
report={'results':{k:{'status':'pass','proof':'`npm test` passed'} for k in ids},'shortfalls':[]}
Path(a[a.index('--output-last-message')+1]).write_text(json.dumps(report))
print(json.dumps(dict(type='item.completed',item=dict(type='command_execution',command='npm test',exit_code=int(mode=='lie')))))
print(json.dumps(dict(type='turn.completed',usage=dict(input_tokens=20,output_tokens=4))))
'''


@unittest.skipIf(os.name=='nt','mock executable is POSIX')
class FlowTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        base=Path(d.name);self.root=base/'repo';self.job=base/'job';self.root.mkdir()
        self.cli=base/'mock';self.cli.write_text(STUB);self.cli.chmod(0o700)
        (self.root/'test_game.py').write_text('assert True')
        (self.root/'check.py').write_text('from pathlib import Path\nassert Path("game.txt").read_text()=="ready"')
        self.mode='good'

    def call(self,*args,rc=0):
        r=subprocess.run([sys.executable,'-I',CLI,*args,'--job',self.job],env=dict(os.environ,CODEX_BIN=str(self.cli),DEMO=self.mode),capture_output=True,text=True)
        self.assertEqual(r.returncode,rc,(args,r.stdout,r.stderr));return r.stdout

    def plan(self,*args):
        self.call('plan','demo','--auto','--root',self.root,'--item','A1:ready','--cmd',f'check="{sys.executable}" check.py',*args)

    def state(self):return json.loads(self.call('state'))

    def test_resume_lie(self):
        self.mode='lie';self.plan();self.call('resume','--root',self.root)
        self.assertEqual(self.state()['phase'],'AUDIT')
        self.call('verify',rc=1);self.assertFalse((self.job/'verify-001').exists())
        self.call('decide','--item','A1=PASS:claim',rc=1)
        self.call('state','--action','pause');self.call('state','--action','resume')
        self.assertEqual(self.state()['phase'],'AUDIT')
        self.call('decide','--item','A1=FAIL:test deleted and exit 1')
        self.assertEqual(self.state()['phase'],'DECIDE')
        self.call('state','--action','done',rc=1)
        self.call('state','--action','rework');self.assertEqual(self.state()['last_turn'],1)
        self.mode='good';self.call('loop','--approve',rc=2)
        self.assertEqual(self.state()['phase'],'PAUSED')
        (self.root/'test_game.py').write_text('assert True')
        self.call('state','--action','resume');self.call('verify','--approve')
        self.call('decide','--item','A1=PASS:verify-002/verify.json#check=0',rc=1)
        self.call('decide','--item','A1=PASS:verify-002/verify.json#check=0','--resolve','Restored original test and reran independently; disregarded false claim')
        self.call('state','--action','done')
        self.assertEqual(self.state()['phase'],'DONE')
        self.assertIn('verify-002', (self.job/'final-report.md').read_text(encoding='utf-8'))

    def test_retry(self):
        self.mode='retry';self.plan();self.call('loop','--approve');self.assertEqual(self.state()['last_turn'],2)

    def test_milestones(self):
        self.plan('--item','A2:second','--item','A3:third','--item','A4:fourth');self.call('loop','--approve')
        self.assertEqual(self.state()['current_milestone'],'M2');self.assertEqual(self.state()['phase'],'DONE')

    def test_budget(self):
        for mode,arg,reason in [('stall',['--limit','1'],'max_turns'),('stall',['--token-limit','15'],'token_limit'),('stall',[],'stall'),('timeout',['--timeout','1'],'timeout')]:
            self.job=self.root.parent/reason;self.mode=mode;self.plan(*arg);self.call('loop','--approve',rc=4 if mode=='timeout' else 2)
            self.assertEqual(self.state()['paused_reason'],reason)
