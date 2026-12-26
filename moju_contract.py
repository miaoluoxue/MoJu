"""MoJu v2 contracts. Planning never executes project code or grants verification."""
import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import signal
import subprocess
import sys
import time


def _check(ok, msg):
    if not ok:
        raise ValueError(msg)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, 'Duplicate JSON key: '+key)
        result[key] = value
    return result


def _text(x):
    return isinstance(x, str) and bool(x.strip()) and '\0' not in x


def _number(x, maximum):
    return type(x) is int and 0 < x <= maximum


def _relative(name):
    return (_text(name) and not PureWindowsPath(name).anchor and '\\' not in name and
            ':' not in name and '..' not in name.split('/') and '\n' not in name and '\r' not in name)


def _command(spec):
    _check(isinstance(spec, dict) and _text(spec.get('id')) and
           re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', spec['id']), 'Invalid command id')
    cmd = spec.get('cmd')
    args = shlex.split(cmd) if _text(cmd) else cmd
    _check(isinstance(args, list) and args and all(_text(arg) for arg in args), 'Invalid command')
    _check(_relative(spec.get('cwd', '.')), 'Verification cwd must be project relative')
    _check(_number(spec.get('timeout', 300), 1800), 'Verification timeout must be 1..1800')
    return args


def validate(c):
    _check(isinstance(c, dict) and _text(c.get('goal')), 'Missing goal')
    version = c.get('version', 1)
    _check(type(version) is int and version in (1, 2), 'Unsupported contract version')
    items = c.get('items')
    _check(isinstance(items, dict) and items and all(re.fullmatch('A[1-9][0-9]*', k) for k in items), 'Invalid item ids')
    _check(_number(c.get('limit'), 100), 'Invalid limit')
    if version == 1:
        _check(_text(c.get('scope')) and all(map(_text,items.values())), 'Invalid legacy job')
        return c
    _check(_text(c.get('root')) and Path(c['root']).is_absolute(), 'The project root must be absolute')
    for name, default, maximum in [('token_limit',200000,10**12), ('timeout',1800,1800),
                                   ('max_stall_rounds',2,100), ('max_rounds_per_milestone',6,100),
                                   ('max_strategy_switches',2,100)]:
        _check(_number(c.setdefault(name,default),maximum), 'Invalid budget: '+name)
    scope = c.get('scope')
    _check(isinstance(scope,dict) and scope.get('allow'), 'Missing allowed paths')
    for key in ('allow','forbid'):
        paths = scope.setdefault(key,[])
        _check(isinstance(paths,list), 'Invalid scope rules')
        for pattern in paths:
            _check(_relative(pattern) and not any(x in ('','.','..') for x in pattern.split('/'))
                   and pattern.count('[')==pattern.count(']') and '[]' not in pattern, 'Invalid glob')
    runner = c.setdefault('verify',{})
    _check(isinstance(runner,dict) and isinstance(runner.setdefault('commands',[]),list),'Invalid verify.commands')
    ids = set()
    for spec in runner['commands']:
        _command(spec)
        _check(spec['id'] not in ids, 'Duplicate command id')
        ids.add(spec['id'])
    for name,item in items.items():
        _check(isinstance(item,dict) and _text(item.get('text')), 'Missing description: '+name)
        refs = item.setdefault('verify',[])
        _check(isinstance(refs,list) and all(_text(x) and x in ids for x in refs) and len(set(refs))==len(refs), 'Invalid verification IDs: '+name)
    seen, covered = set(), set()
    _check(isinstance(c.get('milestones'),list) and c['milestones'], 'Missing milestones')
    for m in c['milestones']:
        _check(isinstance(m,dict) and _text(m.get('id')) and re.fullmatch('M[1-9][0-9]*',m['id'])
               and m['id'] not in seen and _text(m.get('title')), 'Invalid milestone')
        deps = m.get('depends_on',[])
        _check(isinstance(deps,list) and all(_text(x) and x in seen for x in deps), 'Invalid dependency')
        seen.add(m['id'])
        _check(isinstance(m.get('items'),list) and m['items'], 'Empty milestone')
        for name in m['items']:
            _check(_text(name) and name in items and name not in covered, 'Missing or repeated milestone item')
            covered.add(name)
    _check(covered==set(items), 'Every item needs a milestone')
    return c


def load(job):
    c = validate(json.loads((Path(job)/'job.json').read_text(encoding='utf-8-sig'),object_pairs_hook=_pairs))
    if c.get('version') == 2:
        _paths(Path(c['root']),Path(job))
    return c


def _paths(root,job):
    root,job = root.resolve(),job.resolve()
    _check(root.is_dir() and not root.is_relative_to(job) and not job.is_relative_to(root),
           'Use an existing project root and a separate job directory')
    return root,job


def _extra(expr):
    name,sep,cmd = expr.partition('=')
    _check(sep and cmd.strip(), 'Use id=command')
    return {'id':name,'cmd':cmd}


def plan(argv):
    parser = argparse.ArgumentParser(prog='moju plan')
    parser.add_argument('goal')
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--auto',action='store_true',help='Skip plan confirmation only')
    for key in ('item','allow','forbid','cmd','non-goal'):
        parser.add_argument('--'+key,action='append')
    for key,n in [('limit',16),('timeout',1800),('token-limit',200000),('max-rounds-per-milestone',6),
                  ('max-stall-rounds',2),('max-strategy-switches',2)]:
        parser.add_argument('--'+key,type=int,default=n)
    a=parser.parse_args(argv)
    root, job = _paths(a.root,a.job)
    commands = [_extra(expr) for expr in (a.cmd or [])]
    items = {}
    for i,line in enumerate(a.item or [a.goal,'按独立样例验证正常路径及反例，确认无新增回归'],1):
        match = re.fullmatch(r'(A[0-9]+)\s*[:：]\s*(.*)',line,re.S)
        key,text = match.groups() if match else (f'A{i}',line)
        _check(key not in items, 'Duplicate item: '+key)
        items[key] = dict(text=text,verify=[cmd['id'] for cmd in commands])
    ms=[]
    for i in range(0,len(items),3):
        names=list(items)[i:i+3]
        ms.append(dict(id=f'M{len(ms)+1}',title=items[names[0]]['text'][:70],items=names,
                       depends_on=[ms[-1]['id']] if ms else []))
    c=validate(dict(version=2,root=str(root),goal=a.goal,limit=a.limit,timeout=a.timeout,
                    max_rounds_per_milestone=a.max_rounds_per_milestone,max_stall_rounds=a.max_stall_rounds,
                    max_strategy_switches=a.max_strategy_switches,token_limit=a.token_limit,items=items,
                    non_goals=a.non_goal or [],milestones=ms,verify={'commands':commands},
                    scope={'allow':a.allow or ['**'],'forbid':a.forbid or ['.github/**','.git/**','.env','.env.*']}))
    job.mkdir(parents=True)
    def write(name,text):
        (job/name).write_text(text+'\n',encoding='utf-8')
    write('job.json',json.dumps(c,ensure_ascii=False,indent=2))
    write('requirement.md', f'# 需求卡\n{a.goal}\n\n目标平台与技术：沿用现有环境（默认假设，需核对）。\n非目标：{c["non_goals"]}\n预算：{a.limit} 轮，每轮 {a.timeout}s，报告用量上限 {a.token_limit}。\n禁止未授权发布、付费、删除已有代码、全局安装或扩权。')
    entries = sorted(x.name for x in root.iterdir() if not x.name.startswith('.'))[:100]
    try:
        r=subprocess.run(['git','--no-optional-locks','-C',str(root),'status','--porcelain'],timeout=15,capture_output=True)
        status=(r.stdout[:8192].decode('utf-8','replace') or 'clean') if not r.returncode else '非 Git 工作区或状态不可用'
    except (OSError,subprocess.TimeoutExpired):
        status='无法读取 Git 基线'
    write('project.md',f'# 勘察\n目录入口（最多100项）：{entries}\n\nGit 基线（最多 8 KiB）\n```\n{status}\n```\n现有约定、技术栈、启动与构建：待核对。\n已配置验证：{commands}\n基线测试：尚未执行；先审查命令并取得授权。')
    lines=['# 路线图草案（正式委派前确认范围、预期和反例）',str(c['scope'])]
    for m in ms:
        lines.append(f"## {m['id']} {m['title']} · 依赖 {m['depends_on']}")
        lines.extend(f"- {k} {items[k]['text']} · 验证 {items[k]['verify'] or '人工复现'}" for k in m['items'])
    write('roadmap.md','\n'.join(lines))
    write('ledger.txt',f'任务：{a.goal} | 合同 v2 | 总轮次 {a.limit} | 报告用量 {a.token_limit}\n顺序：'+', '.join(m['id'] for m in ms)+'\n基线：project.md；验证：roadmap.md；初始验收：全部未验证。')
    write('brief.txt','先复现，保留既有行为。按合同完成本轮，逐项给出真实命令、退出状态与证据位置。')
    return job,a.auto


def verify(root,job,turn,contract,extra,approved):
    """Execute trusted argv only; --auto does not constitute host execution consent."""
    if approved is not True:
        raise PermissionError('Verification requires explicit host execution approval')
    root,job = _paths(Path(root),Path(job))
    _check(_number(turn,999), 'Invalid turn')
    if 'root' in contract:
        _check(Path(contract['root']).resolve()==root,'Wrong verification root')
    specs = list(contract.get('verify',{}).get('commands',[])) + [_extra(x) for x in extra or []]
    if not specs:
        specs=[dict(id='unittest',cmd=[sys.executable,'-X','utf8','-m','unittest','discover','-s','tests'])]
    prepared = {}
    for spec in specs:
        args = _command(spec)
        name = spec['id']
        _check(name not in prepared, 'Duplicate verification id')
        work = (root/spec.get('cwd','.')).resolve()
        _check(work.is_relative_to(root), 'Verification directory outside root')
        prepared[name]=(args,work,spec.get('timeout',300))
    folder=job/f'verify-{turn:03d}'
    attempt=1
    while True:
        try:
            folder.mkdir()
            break
        except FileExistsError:
            attempt+=1
            folder=job/f'verify-{turn:03d}-{attempt:03d}'
    shots=folder/'screenshots'
    shots.mkdir()
    results={}
    for i,(name,(args,work,timeout)) in enumerate(prepared.items(),1):
        _check(work.resolve().is_relative_to(root), 'Verification directory changed')
        path=folder/f'command-{i:03d}.log'
        start=time.monotonic()
        timed_out=False
        code=None
        with path.open('xb') as out:
            try:
                proc=subprocess.Popen(args,cwd=work,shell=False,stdin=subprocess.DEVNULL,stdout=out,
                        stderr=subprocess.STDOUT,env=dict(os.environ,MOJU_SCREENSHOTS=str(shots)),
                        start_new_session=os.name=='posix')
                try:
                    code=proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out=True
                    if os.name=='posix':
                        try:
                            os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    else:
                        proc.kill()
                    proc.wait()
            except OSError as e:
                out.write(str(e).encode('utf-8','replace'))
        size=path.stat().st_size
        with path.open('rb') as source:
            source.seek(max(0,size-4096))
            tail=source.read(4096).decode('utf-8','replace')
        inconclusive=False
        if code==0 and ('unittest' in args or 'pytest' in args or 'pytest' in Path(args[0]).stem):
            inconclusive=bool(re.search(r'Ran 0 tests|skipped=|expected failures=|\d+ skipped|no tests ran',tail))
        results[name]=dict(cmd=args,cwd=str(work.relative_to(root)),exit=None if inconclusive else code,
            process_exit=code,timeout=timeout,timed_out=timed_out,inconclusive=inconclusive,
            seconds=round(time.monotonic()-start,3),tail=tail,truncated=size>4096,
            source=f'{folder.name}/verify.json#{name}',log=f'{folder.name}/{path.name}')
        tmp=folder/'verify.tmp'
        tmp.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        tmp.replace(folder/'verify.json')
        if timed_out:
            break
    return results
