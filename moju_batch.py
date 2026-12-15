"""CLI extension: the host passes main(argv, execute), including the command.

    batch --root REPO --out NEW_DIR [--workers 2] --task "A" --task "B"
    bridge --share EXCHANGE --root PROJECT --job NEW_JOB

Batch starts detached Git worktrees from one committed HEAD, ignoring local
edits. Keep NEW_DIR outside REPO. Review NEW_DIR/task-NNN/tree and its sibling
job manually; nothing is merged or removed. Workers: 1-8.

Bridge uses a fresh local shared directory per exchange. Claude writes only
request.json (UTF-8, <=64 KiB): {"goal":"brief"}. Choose local root and job
outside the share. Review the JSON-quoted brief at the console and type APPROVE.
result.json contains only status: ok, failed or declined. An existing result
blocks reuse; an empty result means interrupted/in progress. No polling.

execute(root: Path, job: Path, goal: str) -> int creates job itself. It must
support concurrent calls for batch and treat goal as data, not a shell command.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


def _directory(path):
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError(f'Not a directory: {path}')
    return path


def _new(path):
    if os.path.lexists(path) or path.is_reserved():
        raise ValueError(f'Expected an unused path: {path}')
    return _directory(path.parent) / path.name


def _goal(text):
    if not isinstance(text, str) or not text.strip() or '\x00' in text:
        raise ValueError('Expected a nonempty text brief')
    text.encode('utf-8')  # reject unpaired JSON surrogates
    return text


def _git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


def _batch(args, execute):
    root = _directory(args.root)
    out = _new(args.out)
    goals = [_goal(t) for t in args.task]
    if len({t.strip() for t in goals}) != len(goals):
        raise ValueError('Tasks must be distinct')
    if _git(root, 'rev-parse', '--show-prefix') or root in out.parents:
        raise ValueError('Use the repository root and an external output directory')
    base = _git(root, 'rev-parse', '--verify', 'HEAD^{commit}')
    out.mkdir()
    tasks = []
    # Serialize repository metadata changes before starting any callbacks.
    for index, goal in enumerate(goals, 1):
        folder = out / f'task-{index:03d}'
        folder.mkdir()
        tree = folder / 'tree'
        _git(root, 'worktree', 'add', '--detach', str(tree), base)
        tasks.append((tree, folder / 'job', goal))

    def run(task):
        tree, job, goal = task
        try:
            code = execute(tree, job, goal)
        except Exception as exc:
            print(f'{tree}: {exc}', file=sys.stderr)
            return 1
        print(f'{tree}: exit {code}')
        return code

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        codes = list(pool.map(run, tasks))
    return int(any(code != 0 for code in codes))


def _brief(pairs):
    if len(pairs) != 1 or pairs[0][0] != 'goal':
        raise ValueError('Request must contain only goal')
    return dict(pairs)


def _bridge(args, execute):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Bridge requires an interactive console')
    share = _directory(args.share)
    root = _directory(args.root)
    job = _new(args.job)
    if root == share or share in root.parents or root in share.parents or share in job.parents:
        raise ValueError('Keep the exchange separate from the project and job')
    request = share / 'request.json'
    if not stat.S_ISREG(request.lstat().st_mode) or request.resolve() != request:
        raise ValueError('Expected a regular request.json')
    with request.open('rb') as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError('Request exceeds 64 KiB')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_brief)
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    goal = _goal(data['goal'])
    # Exclusive creation claims this exchange before approval. Never reopen
    # the request or interpolate its content into a command or file name.
    with (share / 'result.json').open('x', encoding='ascii') as result:
        print(f'Root: {root}\nJob: {job}')
        print('Exact brief (JSON quoted):', json.dumps(goal, ensure_ascii=not goal.isprintable()))
        status = 'declined'
        try:
            if input('Type APPROVE to run this brief: ') != 'APPROVE':
                return 1
            status = 'failed'
            try:
                code = execute(root, job, goal)
            except Exception as exc:
                print(f'Task failed: {exc}', file=sys.stderr)
                return 1
            if code == 0:
                status = 'ok'
            return code
        finally:
            json.dump({'status': status}, result)


def main(argv, execute):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    batch = commands.add_parser('batch')
    batch.add_argument('--out', type=Path, required=True)
    batch.add_argument('--task', action='append', required=True)
    batch.add_argument('--workers', type=int, choices=range(1, 9), default=2)
    batch.set_defaults(handler=_batch)
    bridge = commands.add_parser('bridge')
    bridge.add_argument('--share', type=Path, required=True)
    bridge.add_argument('--job', type=Path, required=True)
    bridge.set_defaults(handler=_bridge)
    for command in (batch, bridge):
        command.add_argument('--root', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return args.handler(args, execute)
    except (OSError, ValueError, subprocess.CalledProcessError, EOFError, RecursionError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2
