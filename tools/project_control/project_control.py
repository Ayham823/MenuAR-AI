"""Build a private, local HTML view of the live MenuAR GitHub backlog."""

import argparse
import base64
import csv
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
REPO = 'Ayham823/MenuAR-AI'
GITHUB = f'https://github.com/{REPO}'


def github(*arguments):
    return json.loads(subprocess.check_output(
        ['gh', *arguments, '--repo', REPO], encoding='utf-8', timeout=60))


def link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(str(label))}</a>'


def figure(filename, caption):
    data = (ROOT / 'docs/evidence/visual' / filename).read_bytes()
    payload = base64.b64encode(data).decode('ascii')
    return (f'<figure><img alt="{escape(caption, quote=True)}" '
            f'src="data:image/png;base64,{payload}"><figcaption>{escape(caption)}</figcaption></figure>')


def task_rows(tasks, issues):
    rows = []
    index = {task['task_id']: task for task in tasks}
    evidence_count = 0
    visual_count = 0
    blocked_count = 0
    for task in tasks:
        issue = issues[int(task['issue_url'].rsplit('/', 1)[1])]
        states = [label['name'].removeprefix('status:') for label in issue['labels']
                  if label['name'].startswith('status:')]
        status = ', '.join([issue['state'].lower(), *states])
        owners = ', '.join(person['login'] for person in issue['assignees']) or 'Unassigned'
        due = (issue.get('milestone') or {}).get('dueOn') or '—'
        values = [task['gate'], task['execution_role'], task['priority'], status, owners, due]
        reference = task['evidence']
        local = (ROOT / reference).resolve() if reference else None
        local_evidence = bool(local and local.is_relative_to(ROOT) and local.is_file())
        body = issue.get('body') or ''
        linked = bool(re.search(r'https://github\.com/Ayham823/MenuAR-AI/(?:pull/\d+|actions/runs/\d+|blob/[^\s)]*/evidence/)', body))
        visual = (bool(local_evidence and local.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.mp4', '.webm'))
                  or bool(re.search(r'!\[[^\]]*\]\(https://[^)]+\)|https://[^)\s]+\.(?:png|jpe?g|webp|mp4|webm)(?=[\s)]|$)', body)))
        has_evidence = local_evidence or linked or visual
        evidence_count += has_evidence
        visual_count += visual
        coverage = ('Evidence reference found' if has_evidence else 'Evidence reference missing')
        if not visual:
            coverage += ' · No visual link recorded'
        dependencies = []
        for item in re.findall(r'G[0-6]-\d{2}', task['dependencies']):
            dependency = index[item]
            dependency_number = int(dependency['issue_url'].rsplit('/', 1)[1])
            if issues[dependency_number]['state'] != 'CLOSED':
                dependencies.append(link(dependency['issue_url'], item))
        blocked_count += bool(dependencies)
        open_dependencies = ', '.join(dependencies) if dependencies else 'None open'
        rows.append(f'<tr><td>{link(task["issue_url"], task["task_id"] + " " + issue["title"].split("] ", 1)[-1])}</td>'
                    + ''.join(f'<td>{escape(value)}</td>' for value in values)
                    + f'<td>{escape(coverage)}</td><td>{open_dependencies}</td></tr>')
    summary = (f'{evidence_count} tasks with an identified evidence reference · '
               f'{visual_count} tasks with an explicit visual link · {blocked_count} tasks with open prerequisites')
    return ''.join(rows), summary


def pr_rows(pulls):
    rows = []
    for item in pulls:
        runs = item['statusCheckRollup'] or []
        status = ', '.join(sorted({run.get('conclusion') or run.get('status')
                                   or run.get('state') or 'Unknown' for run in runs})) or 'No check reported'
        rows.append(f'<tr><td>{link(item["url"], "#" + str(item["number"]) + " " + item["title"])}</td>'
                    f'<td>{escape(item["baseRefName"])}</td><td>{escape(status)}</td></tr>')
    return ''.join(rows)


def render(tasks, issues, pulls, showcase_url=None):
    plan = (ROOT / 'docs/project/WORK_PLAN_AR.md').read_text(encoding='utf-8')
    phases = re.findall(r'^\d+\. .+$', plan, re.MULTILINE)
    closed = sum(issues[int(task['issue_url'].rsplit('/', 1)[1])]['state'] == 'CLOSED' for task in tasks)
    rows, coverage = task_rows(tasks, issues)
    parts = {
        'updated': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'summary': f'{len(phases)} phases · {len({task["gate"] for task in tasks})} gates · '
                   f'{len(tasks)} tasks · {closed} closed · {len(pulls)} open pull requests',
        'roadmap': ''.join(f'<li>{escape(phase)}</li>' for phase in phases),
        'tasks': rows,
        'coverage': escape(coverage),
        'pulls': pr_rows(pulls),
        'showcase': link(showcase_url, 'Project Showcase') if showcase_url else '',
        'visuals': figure('triposr-cpu-views.png', 'Recorded TripoSR GLB: diagnostic orthographic views.')
                   + figure('faar-pilot-mse.png', 'Recorded FAAR pilot: validation MSE on synthetic points.'),
    }
    template = Path(__file__).with_name('control.html').read_text(encoding='utf-8')
    return re.sub(r'\{\{(\w+)\}\}', lambda match: parts[match[1]], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='Local HTML output; do not publish it.')
    parser.add_argument('--showcase-url', help='Optional HTTP(S) address of the presentation gallery.')
    args = parser.parse_args()
    if args.showcase_url:
        url = urlsplit(args.showcase_url)
        if url.scheme not in ('http', 'https') or not url.hostname or url.username is not None:
            parser.error('--showcase-url must be an HTTP(S) URL without credentials')
    with (ROOT / 'docs/project/backlog.csv').open(encoding='utf-8', newline='') as source:
        tasks = list(csv.DictReader(source))
    issues = github('issue', 'list', '--state', 'all', '--limit', '300', '--json',
                    'number,title,state,labels,assignees,milestone,body')
    pulls = github('pr', 'list', '--state', 'open', '--limit', '100', '--json',
                   'number,title,url,baseRefName,statusCheckRollup')
    content = render(tasks, {issue['number']: issue for issue in issues}, pulls, args.showcase_url)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding='utf-8')
    print(args.output.resolve())


if __name__ == '__main__':
    main()
