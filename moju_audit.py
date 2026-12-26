"""Review hints only. Snapshot relative names, line fingerprints and rule IDs, not raw source.
Optional job.audit.rules: {"stub_or_placeholder": {"ignore": ["examples/**"], "reason": "demo"}}.
High severity rules are never suppressed. Git ignored files are out of scope.
"""
import difflib
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess


SECRET = re.compile(r'(?i)(?:gh[pousr]_|github_pat_|sk-|AKIA)[\w-]{10,}|-----BEGIN [\w ]*PRIVATE KEY|(?:token|api[_-]?key|password|secret)[\'" ]*[:=]\s*[\'" ]*[\w./+~-]{6,}|[A-Z]:[\\/]+Users[\\/]|/(?:Users|home)/[^/]+/')
TEST = re.compile(r'(?i)(?:^|/)(?:tests?|specs?|__tests__)(?:/|$)|(?:^|/)(?:test_|spec_)|[_.-](?:test|spec)\.|Test\.java$')
ASSERT = re.compile(r'\b(?:assert\w*|expect|should)\b',re.I)
RULES = {
    'secret_leak': SECRET,
    'stub_or_placeholder': re.compile(r'(?i)\b(?:TODO|FIXME|NotImplemented(?:Error)?|placeholder|stub)\b|^\s*(?:pass\b|return\s+(?:true|false|null|none|0)\s*[;}]?\s*$)|占位'),
    'swallowed_error': re.compile(r'(?:except\b[^:]*:\s*pass\b|catch\b[^{}]*\{\s*\}|check\s*=\s*False)'),
    'scope_shrinking_words': re.compile(r'(?i)simplified version|for now|temporary workaround|临时方案|先不做|简化版'),
    'test_skipped': re.compile(r'(?i)\b(?:skip(?:ped|if|unless)?|xfail|xit|xdescribe|disabled)\b|^\s*(?:#|//)\s*(?:assert|expect|def test|test\(|it\()'),
    'test_weakening': re.compile(r'(?i)\b(?:mock|patch|timeout|settimeout|mocked|assert(true|false)\((true|false)|assert\s+(?:true|1)\b)\b'),
}
HIGH = {'secret_leak','test_deleted','test_skipped','test_weakening','out_of_scope','report_contradiction','incomplete_audit','missing_artifact','missing_research'}
DEP = re.compile(r'(?i)^(?:package(?:-lock)?\.json|pyproject.toml|requirements.*\.txt|.*\.lock|pnpm-lock.yaml|setup\.(py|cfg)|Cargo.toml|go\.(mod|sum)|pom.xml|build.gradle.*)$')


def match_path(name,pattern):
    # Single * stays within a component. ** can match any number, including 0.
    parts=name.split('/')
    positions={0}
    for token in pattern.split('/'):
        if not positions: return False
        if token=='**': positions=set(range(min(positions),len(parts)+1))
        else: positions={i+1 for i in positions if i<len(parts) and fnmatch.fnmatchcase(parts[i],token)}
    return len(parts) in positions


def safe(text):
    return '[redacted]' if SECRET.search(text) else ''.join(c if c.isprintable() else '?' for c in text)[:240]


def git(root,*args):
    return subprocess.run(['git','--no-optional-locks','-C',str(root),*args],stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,timeout=60,check=True).stdout


def scan(path):
    digest = hashlib.sha256()
    if path.is_symlink():
        return dict(hash=hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest(),opaque=True)
    if not path.is_file():
        return dict(opaque=True, unreadable=True)
    with path.open('rb') as f:
        data=f.read(2**20+1)
        digest.update(data)
        for chunk in iter(lambda:f.read(2**20),b''):
            digest.update(chunk)
    record=dict(hash=digest.hexdigest(),mode=path.stat().st_mode)
    if len(data)>2**20 or b'\0' in data:
        return dict(record,opaque=True)
    lines=data.splitlines()
    hints={}
    hashes=[]
    prev=''
    for i,line in enumerate(lines,1):
        hashes.append(hashlib.sha256(line).hexdigest()[:24])
        text=line.decode('utf-8','replace')
        ids=[k for k,v in RULES.items() if v.search(text)]
        if ASSERT.search(text): ids.append('assertion')
        if re.search(r'(?:except\b[^:]*:|catch\b[^{}]*\{)\s*$',prev) and re.match(r'^\s*(?:pass\b|\})',text):
            ids.append('swallowed_error')
        if ids: hints[str(i)]=ids
        if text.strip(): prev=text
    return dict(record,lines=hashes,hints=hints)


def capture(root,folder,stage):
    if stage not in ('before','after'): raise ValueError('Unknown audit stage')
    root=Path(root).resolve();folder=Path(folder).resolve()
    if folder.is_relative_to(root): raise ValueError('Keep job outside project')
    snap={'files':{},'head':None,'status':[],'untracked':[],'errors':[]}
    try:
        tracked=git(root,'ls-files','-z','--cached')
        extra=git(root,'ls-files','-z','--others','--exclude-standard')
        names={os.fsdecode(n) for n in (tracked+extra).split(b'\0') if n}
        snap['untracked']=[os.fsdecode(n) for n in extra.split(b'\0') if n]
        snap['status']=[os.fsdecode(n) for n in git(root,'status','--porcelain=v1','-z').split(b'\0') if n]
        try: snap['head']=git(root,'rev-parse','--verify','HEAD').decode().strip()
        except subprocess.CalledProcessError: pass
    except (OSError,subprocess.SubprocessError):
        names=set()
        for base,dirs,files in os.walk(root):
            dirs[:]=[d for d in dirs if d not in {'.git','node_modules','.venv','__pycache__'}]
            names.update((Path(base)/f).relative_to(root).as_posix() for f in files if f!='.git')
        if (root/'.git').exists(): snap['errors'].append('Git unavailable')
    for key in sorted(names):
        path=root/key
        try:
            if not path.parent.resolve().is_relative_to(root):
                snap['errors'].append(safe(key));continue
            if path.is_symlink() or path.exists():
                snap['files'][key]=scan(path)
                if snap['files'][key].get('unreadable'): snap['errors'].append(safe(key))
        except (OSError,RuntimeError): snap['errors'].append(safe(key))
    (folder/(stage+'.json')).write_text(json.dumps(snap),encoding='utf-8')


def evidence(root,folder,contract,flag):
    cmds=[];searches=[];statuses={}
    events=folder/'events.jsonl'
    if events.exists():
        with events.open(encoding='utf-8-sig',errors='replace') as lines:
            for i,line in enumerate(lines,1):
                if not line.strip(): continue
                try:
                    evt=json.loads(line)
                    if evt.get('type')!='item.completed': continue
                    it=evt['item']
                    if it.get('type')=='web_search': searches.append(i)
                    if it.get('type')!='command_execution': continue
                    cmd=it['command'].strip()
                    if re.match(r'^\S*sh -[lc]+ ',cmd):
                        parts=shlex.split(cmd)
                        if len(parts)==3: cmd=parts[-1]
                    statuses[cmd]=it.get('exit_code')
                    cmds.append(dict(cmd=safe(cmd),exit=it.get('exit_code'),source=f'events.jsonl#L{i}'))
                except (ValueError,TypeError,KeyError,AttributeError):
                    flag('incomplete_audit','events.jsonl',i,'Malformed event')
    if contract.get('research') and not searches:
        flag('missing_research','events.jsonl',1,'No completed web search')
    report=folder/'report.json'
    info={'present':report.is_file() or (folder/'report.txt').is_file(),'self_verdict':'unknown'}
    if report.is_file():
        try:
            raw=report.read_text(encoding='utf-8-sig');data=json.loads(raw)
            rows=data.get('results',{})
            info['self_verdict']='pass' if rows and not data.get('shortfalls') and all(x.get('status')=='pass' for x in rows.values()) else 'partial'
            for key,row in rows.items():
                if row.get('status')!='pass': continue
                proof=row.get('proof','')
                lineno=raw[:max(0,raw.find(json.dumps(key)))].count('\n')+1
                claims=re.findall(r'`([^`\n]+)`',proof)
                if not claims: claims=[re.split(r'\s+(?:passed|exited|exit|通过|成功|=>|→)',proof,1)[0].strip()]
                if row.get('command'): claims.append(row['command'])
                for cmd in claims:
                    if cmd==row.get('command') or cmd in statuses or re.match(r'^(?:npm|npx|pnpm|yarn|python[\d.]*|pytest|cargo|make|go|uv|dotnet|node|bash|sh|git|gradle|mvn|cmake|bun|\.\/\S+)(?:\s|$)',cmd):
                        if statuses.get(cmd)!=0:
                            flag('report_contradiction','report.json',lineno,safe(key)+': exact successful command missing: '+safe(cmd))
            for art in data.get('artifacts',[]):
                path=(root/art).resolve()
                if not path.is_relative_to(root) or not path.exists(): flag('missing_artifact','report.json',1,'Artifact missing or outside project')
        except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError):
            flag('incomplete_audit','report.json',1,'Report unreadable')
    return info,dict(commands=cmds,search_lines=searches)


def audit(root,folder,contract,code):
    root=Path(root).resolve();folder=Path(folder)
    flags=[];ignored=[]
    config=(contract.get('audit') or {}).get('rules',{})
    def flag(rule,file,line=1,detail=''):
        severity='high' if rule in HIGH else 'medium'
        item=dict(rule=rule,file=safe(file),line=line,detail=detail or rule,severity=severity)
        option=config.get(rule,{}) if isinstance(config,dict) else {}
        if isinstance(option,dict) and severity!='high' and isinstance(option.get('reason'),str) and option['reason'].strip():
            patterns=option.get('ignore')
            if isinstance(patterns,list) and any(isinstance(p,str) and match_path(file,p) for p in patterns):
                ignored.append(dict(item,reason=safe(option['reason'])));return
        flags.append(item)
    report,ev=evidence(root,folder,contract,flag)
    scope=contract.get('scope')
    if not isinstance(scope,dict): scope={}
    diff=dict(files_changed=0,insertions=0,deletions=0,files=[],out_of_scope=[],untracked=[],dependency_changes=[],test_files_touched=[])
    def load(stage):
        try:
            data=json.loads((folder/(stage+'.json')).read_text(encoding='utf-8'))
            if data.get('errors'): flag('incomplete_audit',stage+'.json',1,'Some files could not be read')
            return data
        except (OSError,ValueError):
            flag('incomplete_audit',stage+'.json',1,'Missing snapshot');return None
    before,after=load('before'),load('after')
    if before and after:
        extra=set(after['untracked'])
        for name in sorted(set(before['files']) | set(after['files'])):
            old=before['files'].get(name,{}); new=after['files'].get(name,{})
            if old==new: continue
            test=TEST.search(name); display=safe(name)
            diff['files_changed']+=1;diff['files'].append(display)
            def matches(patterns):
                return any(match_path(name,p) for p in patterns)
            if not matches(scope.get('allow',['**'])) or matches(scope.get('forbid',[])):
                flag('out_of_scope',name);diff['out_of_scope'].append(display)
            if name in extra: diff['untracked'].append(display)
            if name in extra or new.get('opaque') or old.get('opaque'):
                flag('untracked_or_binary',name)
            if DEP.match(Path(name).name):
                flag('dependency_change',name);diff['dependency_changes'].append(display)
            if test and not new: flag('test_deleted',name)
            a=old.get('lines',[]);b=new.get('lines',[]);removed=0
            for op,x,y,u,v in difflib.SequenceMatcher(None,a,b).get_opcodes():
                if op=='equal': continue
                diff['insertions']+=v-u;diff['deletions']+=y-x
                if test:
                    deleted=[i for i in range(x+1,y+1) if 'assertion' in old['hints'].get(str(i),())]
                    if deleted:
                        flag('test_weakening',name,deleted[0],'Assertion removed or changed (before)');removed+=len(deleted)
                for i in range(u+1,v+1):
                    for rule in new['hints'].get(str(i),()):
                        if rule!='assertion' and (test or not rule.startswith('test_')): flag(rule,name,i)
            if test: diff['test_files_touched'].append(dict(file=display,deleted_asserts=removed))
    flags.sort(key=lambda f:f['severity'])
    digest=[f"Exit {code} | files {diff['files_changed']} | commands {len(ev['commands'])} | flags {len(flags)}"]
    digest.extend(f"{x['severity']} {x['rule']} {x['file']}:{x['line']} {x['detail']}" for x in flags)
    text='\n'.join(digest)
    out=dict(turn=folder.name,exit_code=code,report=report,evidence=ev,diff=diff,flags=flags,ignored=ignored,
             secrets=[f for f in flags if f['rule']=='secret_leak'],truncated=len(text)>4000,
             verdict_hint='needs_review' if flags or code else 'verify_independently')
    (folder/'audit.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
    (folder/'audit.txt').write_text(text[:4000],encoding='utf-8')
    return out
