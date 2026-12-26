import json
import shutil
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from build_skill import BASE, build
from moju_panel import render


class WorkflowTests(unittest.TestCase):
    def test_with_verdict(self):
        workflow = dict(phase='PAUSED', paused_reason='A < B', current_milestone='M2',
                        milestones={'M2': dict(stall=1, strategy_switches=0)},
                        spent=dict(tokens_reported=1024), budget=dict(token_limit=200000, max_stall_rounds=2),
                        items={'A1': dict(status='FAIL', evidence='verify-001/<bad>')})
        turn = dict(name='one', code=0, check='', model='model', seconds=1.0, tokens=10, verdict='FAIL')
        s = render([dict(workflow=workflow, state='暂停', items={'A1':'check'}, goal='example',
                         limit=16, job='job', root='repo', turns=[turn])])
        for text in ['1,024 / 200,000','1 / 2','PAUSED','A &lt; B','裁决：FAIL','M2','verify-001/&lt;bad&gt;', 'turn error']:
            self.assertIn(text, s)

    def test_portable_archives(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            shutil.copytree(BASE/'.claude-plugin', base/'.claude-plugin')
            for filename in ('LICENSE','THIRD_PARTY_NOTICES','moju.py','moju_example.py',
                             'skills/moju/SKILL.md','skills/moju/references/a/b.md','skills/moju/templates/a.txt'):
                path = base/filename
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(filename)
            build(base)
            with ZipFile(base/'dist/moju.skill') as skill, ZipFile(base/'dist/moju-plugin.zip') as plugin:
                for name in ('SKILL.md','references/a/b.md','templates/a.txt','scripts/moju_example.py','LICENSE'):
                    self.assertEqual(skill.read('moju/'+name), plugin.read('skills/moju/'+name))
                self.assertEqual(json.loads(plugin.read('.claude-plugin/marketplace.json'))['plugins'][0]['name'],
                                 json.loads(plugin.read('.claude-plugin/plugin.json'))['name'])
