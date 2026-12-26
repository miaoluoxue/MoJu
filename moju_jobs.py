"""Local review queue. Only explicit operator options enable host-side tests."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def usage(folder):
    events = folder / 'events.jsonl'
    if not events.is_file():
        return None
    with events.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            try:
                e = json.loads(line)
                if e.get('type') == 'turn.completed':
                    u = e['usage']
                    return sum(int(u[k]) for k in ('input_tokens', 'output_tokens'))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return None


class MoJu:
    def __init__(self, root, job, *, model=None):
        self.root = Path(root).resolve()
        self.job = Path(job).resolve()
        self.model = model
        if not self.root.is_dir() or self.root.is_relative_to(self.job) or self.job.is_relative_to(self.root):
            raise ValueError('Use a project directory and a separate job directory')

    def create_project(self, goal, *, items=None, limit=3):
        if not goal.strip() or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Goal required; limit: 1..100')
        self.job.mkdir(parents=True)
        save(self.job/'job.json', dict(goal=goal, root=str(self.root), limit=limit,
             scope='仅完成目标所需修改，保留已有改动和公开接口。',
             items=items or {'A1':goal, 'A2':'验证主流程并列出回归测试结果及缺口'}))
        (self.job/'brief.txt').write_text('先核对基线，再按验收项实现并验证。报告实际命令和证据。', encoding='utf-8')
        return self.status()

    def status(self):
        config = read(self.job/'job.json')
        if Path(config.get('root', self.root)).resolve() != self.root:
            raise ValueError('Project differs from original job')
        turns = []
        for path in sorted(self.job.glob('turn-[0-9][0-9][0-9]')):
            meta = path/'review.json'
            turns.append(read(meta) if meta.is_file() else dict(name=path.name, code=None,
                         seconds=None, tokens=None, model='—', check='未核对'))
        state = '待开始' if not turns else ('待复核' if turns[-1]['code'] in (0,6) else '需检查')
        if (self.job/'running.lock').exists():
            state = '执行中或中断'
        if (self.job/'STOP').exists():
            state = '请求暂停'
        if config.get('version')==2:
            workflow=read(self.job/'state.json')
            return dict(goal=config['goal'],root=str(self.root),job=str(self.job),limit=config['limit'],
                        items={k:v['text'] for k,v in config['items'].items()},turns=turns,
                        state=workflow['phase'],workflow=workflow)
        return dict(goal=config['goal'], root=str(self.root), job=str(self.job), items=config['items'],
                    limit=config['limit'], state=state, turns=turns)

    def stop(self):
        self.status()
        (self.job/'STOP').touch()

    def start(self, goal=None, **kwargs):
        if goal is not None:
            self.create_project(goal)
        return self.resume(**kwargs)

    def resume(self, *, rounds=1, verify=False, plain=False, timeout=1800, token_limit=None):
        if read(self.job/'job.json').get('version')==2:
            from moju_flow import Flow
            from moju import run
            flow=Flow(self.job)
            if rounds!=1 or verify or token_limit is not None:
                raise ValueError('V2 uses contract budgets, verify or loop --approve')
            return run(self.root,self.job,flow.ids,plain=plain,timeout=timeout,model=self.model)
        if not 1 <= rounds <= 100 or (rounds > 1 and (not verify or plain)):
            raise ValueError('Multi-turn requires --verify and structured mode')
        if token_limit is not None and token_limit <= 0:
            raise ValueError('Token limit must be positive')
        lock = self.job/'running.lock'
        with lock.open('x') as f:
            f.write(str(os.getpid()))
        try:
            self.status()
            (self.job/'STOP').unlink(missing_ok=True)
            return self._loop(rounds, verify, plain, timeout, token_limit)
        finally:
            lock.unlink(missing_ok=True)

    def _loop(self, rounds, verify, plain, timeout, token_limit):
        from moju import run, Result
        previous = None
        for i in range(rounds):
            snap = self.status()
            turns = snap['turns']
            if len(turns) >= snap['limit'] or (self.job/'STOP').exists():
                return Result(2, 'Stopped: turn budget or pause request')
            if token_limit is not None:
                counts = [t['tokens'] for t in turns]
                if None in counts or sum(counts) >= token_limit:
                    return Result(2, 'Stopped: token budget exhausted or usage unknown')
            before = time.monotonic()
            result = run(self.root, self.job, list(snap['items']), plain=plain, timeout=timeout,
                         model=self.model, feedback=turns[-1]['check'][:1200] if turns else None)
            folder = result.directory
            if not folder:
                return result
            check = result.message[-600:]
            retry = False
            if result.code == 0 and verify:
                rc, check = verify_python(self.root, folder, timeout)
                retry = rc == 7
                if rc:
                    result = Result(rc, check, folder, result.report)
            elif result.code == 0:
                check = '模型自报通过，尚未独立测试'
            save(folder/'review.json',dict(name=folder.name, code=result.code, model=self.model or 'CLI 默认',
                 check=check, seconds=round(time.monotonic()-before, 2), tokens=usage(folder)))
            if not retry or previous == check:
                break
            previous = check
        return result


def verify_python(root, folder, timeout):
    log = folder/'unittest.log'
    with log.open('wb') as f:
        try:
            r = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'unittest', 'discover', '-s', 'tests'],
                 cwd=root, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return 4, 'unittest timeout'
    text = log.read_text(encoding='utf-8', errors='replace')
    count = re.search(r'Ran (\d+) tests? in ', text)
    if not count or not int(count[1]) or 'skipped=' in text or 'expected failures=' in text:
        return 5, 'Empty, skipped or incomplete tests; inspect unittest.log'
    if r.returncode:
        names = re.findall(r'^(?:FAIL|ERROR): (.+)$', text, re.M)
        return 7, 'unittest failed: ' + '; '.join(names)[:1000]
    return 0, f'unittest: {count[1]} tests OK; independent review still required'


def snapshot(job):
    data = read(job/'job.json')
    return MoJu(data['root'],job).status()


def main(argv):
    if argv[0] in ('bridge','batch'):
        import moju_batch
        return moju_batch.main(argv, lambda root, job, goal: MoJu(root, job).start(goal).code)
    p = argparse.ArgumentParser(prog='moju '+argv[0])
    cmd = argv[0]
    if cmd == 'dashboard':
        p.add_argument('jobs',type=Path,nargs='+')
        p.add_argument('-o',type=Path,required=True)
        a = p.parse_args(argv[1:])
        import moju_panel
        html = moju_panel.render([snapshot(j) for j in a.jobs])
        with a.o.open('x', encoding='utf-8') as f:
            f.write(html)
        print(a.o.resolve())
        return 0
    p.add_argument('--job', type=Path, required=True)
    if cmd in ('init','start','resume'):
        p.add_argument('--root',type=Path,required=True)
    if cmd in ('init','start'):
        p.add_argument('goal')
        p.add_argument('--limit',type=int,default=3)
        p.add_argument('--item', action='append')
    if cmd in ('start','resume'):
        p.add_argument('--model')
        p.add_argument('--timeout', type=int,default=1800)
        p.add_argument('--rounds', type=int,default=1)
        p.add_argument('--token-limit',type=int)
        p.add_argument('--plain',action='store_true')
        p.add_argument('--verify',action='store_true',help='Run trusted project unittest code ON HOST')
    a = p.parse_args(argv[1:])
    if cmd in ('status','review','stop'):
        data = snapshot(a.job)
        if cmd=='stop':
            MoJu(data['root'],a.job).stop()
            print('Pause requested at next turn boundary')
            return 0
        if cmd=='review' and data['turns']:
            path = a.job/data['turns'][-1]['name']
            if not re.fullmatch('turn-[0-9]{3}',data['turns'][-1]['name']):
                raise ValueError('Invalid turn name')
            for name in ('report.json','report.txt'):
                if (path/name).is_file():
                    data['report']=(path/name).read_text(encoding='utf-8-sig')
        print(json.dumps(data,ensure_ascii=False,indent=2))
        return 0
    agent=MoJu(a.root,a.job,model=getattr(a,'model',None))
    if cmd!='resume':
        agent.create_project(a.goal,items={f'A{i}':s for i,s in enumerate(a.item or [],1)},limit=a.limit)
        if cmd=='init':
            print(agent.job)
            return 0
    result=agent.resume(rounds=a.rounds,verify=a.verify,timeout=a.timeout,plain=a.plain,token_limit=a.token_limit)
    print(result.message)
    return result.code
