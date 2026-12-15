import unittest
from copy import deepcopy
from html import escape

from moju_panel import render


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.turn = dict(name='第一次', code=0, tokens=1200, seconds=1.5,
                         check='测试结果\n  通过', model='模型甲')
        self.job = dict(goal='整理文档', state='进行中', root='/工作区', job='/任务',
                        limit=3, items={'A1': '核对链接'}, turns=[self.turn])

    def test_empty(self):
        self.assertIn('暂无项目', render([]))
        html = render([dict(self.job, turns=[], items={})])
        self.assertIn('暂无执行记录', html)
        self.assertIn('暂无验收项', html)

    def test_projects(self):
        jobs = [self.job, dict(self.job, state='已完成', job='/任务二')]
        original = deepcopy(jobs)
        html = render(jobs)
        self.assertEqual(jobs, original)
        for i in range(2):
            self.assertIn(f'href="#project-{i}"', html)
            self.assertIn(f'id="project-{i}"', html)
        for value in ['整理文档', '进行中', '已完成', '/工作区', '/任务二', 'A1',
                      '核对链接', '1 / 3 轮', 'type="search"', '<select']:
            self.assertIn(value, html)

    def test_history(self):
        self.job['turns'].append(dict(self.turn, name='第二次', code=2, seconds=3))
        html = render([self.job])
        self.assertLess(html.index('第一次'), html.index('第二次'))
        self.assertIn('class="turn ok">', html)
        self.assertIn('class="turn error" open>', html)
        for value in ['退出码 2', '1,200', '模型甲', '测试结果\n  通过', 'width:50.00%']:
            self.assertIn(value, html)

    def test_missing_values_are_not_zero(self):
        self.turn.update(code=None, tokens=None, seconds=None, check='')
        self.job['turns'].append(dict(self.turn, code=0, tokens=0, seconds=0.0))
        html = render([self.job])
        for value in ['退出码 —', '退出码 0', 'Token <b>—', 'Token <b>0', '0 秒', '未记录检查证据']:
            self.assertIn(value, html)
        self.assertNotIn('None', html)

    def test_untrusted_text_and_offline_document(self):
        text = '\'"&></pre></script><img src=x>'
        self.turn.update(name=text, check=text, model=text)
        self.job.update(goal=text, root=text, job=text, state=text, items={text: text})
        html = render([self.job])
        self.assertGreaterEqual(html.count(escape(text)), 9)
        self.assertNotIn('<img', html)
        self.assertEqual(html.count('</script>'), 1)
        self.assertIn("default-src 'none'", html)
        self.assertNotRegex(html, r'https?://|\bfetch\(|\binnerHTML\b')
