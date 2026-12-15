import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from moju_batch import main


class Commands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'project'
        self.share = self.base / 'exchange'
        self.root.mkdir()
        self.share.mkdir()
        self.job = self.base / 'new job'
        self.request = self.share / 'request.json'
        self.result = self.share / 'result.json'
        self.bridge = ['bridge', '--share', str(self.share), '--root', str(self.root),
                       '--job', str(self.job)]
        self.batch = ['batch', '--root', str(self.root), '--out', str(self.job)]
        self.output = io.StringIO()
        self.output.isatty = lambda: True
        for p in (patch('sys.stdout', self.output), patch('sys.stderr', io.StringIO()),
                  patch('sys.stdin', Mock(isatty=lambda: True))):
            p.start()
            self.addCleanup(p.stop)

    def test_parallel_worktrees(self):
        goals = ['one', 'two', 'three', 'four']
        calls = []
        barrier = threading.Barrier(2, timeout=5)
        threads = set()

        def execute(tree, job, goal):
            threads.add(threading.get_ident())
            job.mkdir()
            (tree / 'change').write_text(goal)
            barrier.wait()
            return int(goal == 'two')

        def git(root, *args):
            self.assertEqual(root, self.root)
            if args == ('rev-parse', '--show-prefix'):
                return ''
            if args == ('rev-parse', '--verify', 'HEAD^{commit}'):
                return 'abc'
            self.assertEqual(args[:3], ('worktree', 'add', '--detach'))
            self.assertEqual(args[4:], ('abc',))
            tree = Path(args[3])
            tree.mkdir()
            calls.append(tree)

        argv = self.batch + ['--workers', '2']
        for goal in goals:
            argv.extend(['--task', goal])
        with patch('moju_batch._git', git):
            self.assertEqual(main(argv, execute), 1)
        self.assertEqual(len(threads), 2)
        self.assertEqual([(t / 'change').read_text() for t in calls], goals)
        self.assertTrue(all((t.parent / 'job').is_dir() for t in calls))
        self.assertFalse(list(self.root.iterdir()))

    def test_batch_validation(self):
        execute = Mock()
        with patch('moju_batch._git') as git:
            self.assertEqual(main(self.batch + ['--task', 'a', '--task', ' a'], execute), 2)
            with self.assertRaises(SystemExit):
                main(self.batch + ['--task', 'a', '--workers', '0'], execute)
            self.job.mkdir()
            self.assertEqual(main(self.batch + ['--task', 'a'], execute), 2)
            git.assert_not_called()
        execute.assert_not_called()

    def test_reviewed_snapshot_only(self):
        goal = '  Review "tests"\n& echo hello\x1b  '
        self.request.write_text(json.dumps({'goal': goal}))

        def approve(prompt):
            self.assertIn(json.dumps(goal), self.output.getvalue())
            self.request.write_text('{"goal":"changed"}')
            return 'APPROVE'

        def execute(root, job, brief):
            job.mkdir()
            return 0

        stub = Mock(side_effect=execute)
        with patch('builtins.input', approve), patch('subprocess.run') as run:
            self.assertEqual(main(self.bridge, stub), 0)
            self.assertEqual(main(self.bridge, stub), 2)
            run.assert_not_called()
        stub.assert_called_once_with(self.root, self.job, goal)
        self.assertEqual(json.loads(self.result.read_text()), {'status': 'ok'})

    def test_decline_and_no_replay(self):
        self.request.write_text('{"goal":"review"}')
        stub = Mock()
        with patch('builtins.input', side_effect=['yes', 'APPROVE']) as ask:
            self.assertEqual(main(self.bridge, stub), 1)
            self.assertEqual(main(self.bridge, stub), 2)
            ask.assert_called_once()
        stub.assert_not_called()
        self.assertEqual(json.loads(self.result.read_text()), {'status': 'declined'})

    def test_reject_invalid_requests(self):
        stub = Mock()
        with patch('builtins.input') as ask:
            for raw in ['{"goal":"a","command":"b"}', '{"goal":"a","goal":"b"}',
                        '{"goal":"a","root":"b"}', '{"goal":" "}', '[]', 'x' * 65537]:
                self.request.write_text(raw)
                self.assertEqual(main(self.bridge, stub), 2)
            ask.assert_not_called()
        stub.assert_not_called()
        self.assertFalse(self.result.exists())

    def test_console_required(self):
        self.request.write_text('{"goal":"review"}')
        stub = Mock()
        with patch('sys.stdin', io.StringIO('APPROVE\n')):
            self.assertEqual(main(self.bridge, stub), 2)
        stub.assert_not_called()

    def test_failure_private(self):
        self.request.write_text('{"goal":"review"}')
        with patch('builtins.input', return_value='APPROVE'):
            self.assertEqual(main(self.bridge, Mock(side_effect=RuntimeError('private'))), 1)
        self.assertEqual(json.loads(self.result.read_text()), {'status': 'failed'})
