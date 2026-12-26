"""Render a self-contained, read-only MoJu project snapshot."""

from html import escape


def _text(value):
    return escape(str(value)) if value is not None and value != '' else '—'


def _amount(value):
    return f'{value:,}' if isinstance(value, int) else ('—' if value is None else str(value))


def _workflow(data):
    if not data:
        return ''
    spent, budget = data.get('spent', {}), data.get('budget', {})
    current = data.get('current_milestone')
    milestone = data.get('milestones', {}).get(current, {})
    metrics = [
        ('阶段', data.get('phase')), ('里程碑', current),
        ('Token', f"{_amount(spent.get('tokens_reported'))} / {_amount(budget.get('token_limit'))}"),
        ('停滞', f"{_amount(milestone.get('stall'))} / {_amount(budget.get('max_stall_rounds'))}"),
        ('策略切换', milestone.get('strategy_switches')),
    ]
    labels = ''.join(f'<span>{name} <b>{_text(value)}</b></span>' for name, value in metrics)
    lines = ''.join(f'<dt>{label}</dt><dd>{_text(data.get(key))}</dd>'
                    for label, key in [('暂停原因','paused_reason'), ('下一步','next_action')]
                    if data.get(key))
    return f'<div class="metrics workflow">{labels}</div>' + (f'<dl>{lines}</dl>' if lines else '')


def _turn(turn, number, longest, latest):
    code, seconds, tokens = (turn[k] for k in ('code', 'seconds', 'tokens'))
    status = 'unknown' if code is None else 'ok' if code == 0 else 'error'
    verdict = turn.get('verdict')
    if verdict:
        status = {'PASS': 'ok', 'FAIL': 'error'}.get(str(verdict).upper(), 'unknown')
    decision = f'<small class="decision">裁决：{_text(verdict)}</small>' if verdict else ''
    duration = '—' if seconds is None else f'{seconds:g} 秒'
    width = 0 if not longest or seconds is None else 100 * seconds / longest
    count = '—' if tokens is None else f'{tokens:,}'
    proof = escape(turn['check']) if turn['check'].strip() else '本轮未记录检查证据。'
    return f'''<details class="turn {status}"{' open' if latest else ''}>
<summary><b class="index">{number:02}</b><strong>{_text(turn['name'])}{decision}</strong>
<span class="code">退出码 {_text(code)}</span><span class="time">{duration}
<i style="width:{width:.2f}%"></i></span></summary>
<div class="record"><div class="metrics"><span>模型 <b>{_text(turn['model'])}</b></span>
<span>Token <b>{count}</b></span></div>
<h3>检查证据</h3><pre tabindex="0">{proof}</pre></div></details>'''


def _project(job, index):
    turns = job['turns']
    goal = escape(job['goal']) or '未命名项目'
    state = escape(job['state']) or '未标注'
    count = f"{len(turns)} / {job['limit']} 轮"
    link = f'''<a href="#project-{index}" data-state="{state}"><strong>{goal}</strong>
<small>{_text(job['job'])}</small><span>{state}</span><small>{count}</small></a>'''
    workflow = job.get('workflow') or {}
    items = ''
    for key, desc in job['items'].items():
        item = workflow.get('items', {}).get(key, {})
        items += f'<dt>{_text(key)}</dt><dd>{_text(desc)}'
        if item:
            items += f'<small class="proof">{_text(item.get("status"))} · {_text(item.get("evidence"))}</small>'
        items += '</dd>'
    longest = max((t['seconds'] or 0 for t in turns), default=0)
    history = ''.join(_turn(t, i, longest, i == len(turns))
                      for i, t in enumerate(turns, 1))
    controls = '''<button type="button" hidden>展开全部证据</button>''' if len(turns) > 1 else ''
    article = f'''<article id="project-{index}" tabindex="-1">
<div class="line"><span class="state">{state}</span><span>{count}</span></div>
<h1>{goal}</h1><dl><dt>工作目录</dt><dd>{_text(job['root'])}</dd>
<dt>任务目录</dt><dd>{_text(job['job'])}</dd></dl>
<details class="items"><summary>验收项（{len(job['items'])}）</summary>
<dl>{items or '<dt>暂无验收项</dt>'}</dl></details>
{_workflow(workflow)}<div class="line heading"><h2>执行历史</h2>{controls}</div>
{'<p>色条表示本轮耗时相对最长一轮的比例。退出码不代表验收结果。</p>' if history else ''}
<div class="rail">{history or '<p>暂无执行记录。执行首轮后重新生成面板。</p>'}</div>
</article>'''
    return link, article


def render(jobs):
    """Return standalone Chinese HTML without reading or writing any files."""
    projects = [_project(job, i) for i, job in enumerate(jobs)]
    links = ''.join(link for link, _ in projects)
    articles = ''.join(article for _, article in projects)
    return _HEAD + f'''<header><div><b>MoJu</b> 项目面板<small>离线快照</small></div></header>
<main><aside><div class="line"><h2>项目</h2><output aria-live="polite">{len(jobs)}</output></div>
<div id="filters" hidden><input type="search" aria-label="搜索项目" placeholder="搜索目标、路径或证据">
<select aria-label="按项目状态筛选"><option value="">全部状态</option></select></div>
<nav aria-label="项目列表">{links}</nav></aside>
<section>{articles}<p id="empty"{' hidden' if jobs else ''}>
{'没有匹配的项目。请调整关键词或状态。' if jobs else '暂无项目。添加任务后重新生成面板。'}</p></section></main>''' + _SCRIPT


_HEAD = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MoJu 项目面板</title><style>
:root{--ink:#132644;--fog:#edf3fa;--blue:#2451bb;--jade:#007760;--amber:#985400;--muted:#526784;--rule:#d4dfed}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--fog);color:var(--ink);font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
header{background:var(--ink);color:white}
header div,main{max-width:1320px;margin:auto;padding:0 4vw}
header div,.line,.metrics{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header div{min-height:68px}header b{font-size:25px;letter-spacing:-1px}header small{margin-left:auto;color:#c5d7f9}
main{display:grid;grid-template-columns:clamp(240px,24vw,320px) minmax(0,1fr);gap:3vw;margin:32px auto;align-items:start}
aside{position:sticky;top:20px;max-height:calc(100vh - 40px);overflow:auto;padding:5px}
.line{justify-content:space-between}h1,h2,h3{margin:0;line-height:1.4}h2{font-size:19px}h1{font-size:clamp(24px,3vw,36px);margin:16px 0}h3{font-size:14px;margin:16px 0 7px}
small,p,dt,output,.metrics,.line span{color:var(--muted);font-size:13px}
input,select,button{font:inherit;color:inherit;background:white;border:1px solid #bbcce1;padding:9px 12px;border-radius:6px;max-width:100%}
input,select{width:100%;margin-top:10px}button,summary,select{cursor:pointer}button{color:var(--blue);font-size:14px;padding:7px 12px}
:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
nav{margin-top:18px}a{display:grid;grid-template-columns:1fr auto;gap:5px 12px;padding:16px;color:inherit;text-decoration:none;border-bottom:1px solid var(--rule)}
a strong,a small:first-of-type{grid-column:1/-1}a span,.line .state{color:var(--blue);font-weight:600;font-size:14px}
a:hover,button:hover,summary:hover{background:#f4f8ff}a[aria-current]{background:white;box-shadow:inset 4px 0 var(--blue)}
article,#empty{background:white;padding:clamp(18px,3vw,44px);border-top:4px solid var(--blue);margin:0 0 22px;scroll-margin:12px}
dl{display:grid;grid-template-columns:minmax(60px,auto) 1fr;gap:6px 14px;font-size:14px}dd{margin:0;white-space:pre-wrap}
.items{border-block:1px solid var(--rule);margin:24px 0 32px}.items summary{color:var(--blue);padding:12px 0;font-weight:600}.items dt{color:var(--blue);max-width:9em}
.workflow{gap:6px 20px;border-left:4px solid var(--blue);padding-left:12px;margin-bottom:12px}
.workflow~.heading{margin-top:22px}.decision,.proof{display:block;font-weight:500}.decision{color:var(--tone)}
.heading+p{margin:8px 0 18px}.rail{position:relative}.turn{--tone:var(--muted);position:relative;padding-left:46px}.ok{--tone:var(--jade)}.error{--tone:var(--amber)}
.turn:not(:last-child):before{content:"";position:absolute;top:34px;bottom:-34px;left:17px;width:2px;background:var(--rule)}
.turn summary{display:grid;grid-template-columns:minmax(0,1fr) auto 90px 14px;align-items:center;gap:16px;min-height:68px;padding:12px 6px;border-bottom:1px solid var(--rule);list-style:none}
.turn summary::-webkit-details-marker{display:none}.turn summary:after{content:"";width:7px;height:7px;border:solid var(--muted);border-width:0 2px 2px 0;transform:rotate(45deg)}
.turn[open] summary:after{transform:rotate(225deg)}.turn[open] strong{color:var(--blue)}
.index{position:absolute;left:0;top:16px;border-radius:50%;background:white;color:var(--tone);border:2px solid;width:36px;line-height:32px;text-align:center;font-size:13px}
.turn[open] .index{background:var(--blue);border-color:var(--blue);color:white;box-shadow:0 0 0 4px var(--fog)}
.time,.code{font-size:13px}.code{color:var(--tone);font-weight:600}.time{background:linear-gradient(var(--rule),var(--rule)) left bottom/100% 3px no-repeat}.time i{display:block;height:3px;background:var(--tone);margin-top:4px}
.record{padding:16px 6px 22px}.metrics b{color:var(--ink)}pre{background:var(--ink);color:#edf3fa;padding:18px;margin:0;white-space:pre-wrap;overflow:auto;max-height:50vh;font:14px/1.75 Consolas,monospace;tab-size:4}
@media(max-width:800px){main{display:block;margin-top:16px}aside{position:static;max-height:none;margin-bottom:16px}nav{max-height:210px;overflow:auto;margin-top:10px}#filters{display:grid;grid-template-columns:3fr 2fr;gap:8px}a{padding:10px 14px}}
@media(max-width:560px){.turn{padding-left:40px}.turn summary{grid-template-columns:1fr 70px 12px;gap:6px}.turn strong{grid-column:1/-1}.record{margin-left:-4px;padding-right:0}pre{padding:12px;font-size:13px}.metrics{gap:6px 12px}}
</style></head><body>'''

_SCRIPT = '''<script>
'use strict';
const find = selector => document.querySelector(selector);
const links = Array.from(document.querySelectorAll('nav a'));
const pages = Array.from(document.querySelectorAll('article'));
const query = find('input'), state = find('select');
const texts = pages.map(page => page.textContent.toLowerCase());
for (const value of new Set(links.map(link => link.dataset.state))) {
  state.add(new Option(value, value));
}
function selectProject(index) {
  pages.forEach((page, i) => {
    page.hidden = i !== index;
    if (i === index) links[i].setAttribute('aria-current', 'true');
    else links[i].removeAttribute('aria-current');
  });
  find('#empty').hidden = index !== -1;
}
function filter() {
  const term = query.value.trim().toLowerCase();
  links.forEach((link, i) => {
    link.hidden = (state.value && state.value !== link.dataset.state) || !texts[i].includes(term);
  });
  const visible = links.filter(link => !link.hidden);
  find('output').textContent = visible.length + ' / ' + links.length;
  const current = visible.find(link => link.hasAttribute('aria-current'));
  selectProject(links.indexOf(current || visible[0]));
}
links.forEach((link, i) => {
  link.onclick = event => {
    event.preventDefault();
    selectProject(i);
    pages[i].focus({preventScroll:true});
    if (pages[i].getBoundingClientRect().top < 0 || matchMedia('(max-width:800px)').matches)
      pages[i].scrollIntoView();
  };
});
for (const page of pages) {
  const button = page.querySelector('button');
  if (!button) continue;
  const turns = Array.from(page.querySelectorAll('.turn'));
  const allOpen = () => turns.every(turn => turn.open);
  const label = () => { button.textContent = allOpen() ? '收起全部证据' : '展开全部证据'; };
  turns.forEach(turn => turn.ontoggle = label);
  button.onclick = () => {
    const open = !allOpen();
    turns.forEach(turn => turn.open = open);
  };
  button.hidden = false;
}
query.oninput = state.onchange = filter;
find('#filters').hidden = !links.length;
filter();
</script></body></html>'''
