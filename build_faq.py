"""Build the offline FAQ and Markdown reading checklist (standard library only)."""
import argparse
import csv
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent


def fingerprint(topic, records):
    material = {k: v for k, v in topic.items() if k not in ('audiences', 'revision', 'suggested_readers')}
    material['records'] = []
    for rid in topic['ids']:
        record = dict(records[rid])
        # Signed attachment links expire and change at every fetch; the file path identifies the material.
        for field in ('attachments', 'answerAttachments'):
            record[field] = [urlunsplit((*urlsplit(url)[:3], '', '')) for url in record[field]]
        material['records'].append(record)
    return hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def load_data():
    with (ROOT / 'data' / 'RMU2027规则答疑.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    records = {}
    for r in rows:
        keys = list(r)
        rid = r['编号']
        if rid in records:
            raise ValueError(f'Duplicate record: {rid}')
        records[rid] = dict(id=rid, school=r[keys[2]], team=r[keys[3]],
            event=r[keys[4]].split()[0], manual=r[keys[5]].split()[0], question=r[keys[6]],
            attachments=r[keys[7]].splitlines(), answer=r[keys[8]],
            answerAttachments=r[keys[9]].splitlines(), created=r[keys[10]], updated=r[keys[11]])
    topics = json.loads((ROOT / 'topics.json').read_text(encoding='utf-8'))
    topic_ids = {t['id'] for t in topics}
    covered = {str(i) for t in topics for i in t['ids']}
    if covered != set(records):
        raise ValueError(f'Coverage mismatch: {covered ^ set(records)}; update topics.json first')
    if len(topic_ids) != len(topics):
        raise ValueError('Duplicate topic IDs')
    for t in topics:
        t['ids'] = [str(i) for i in t['ids']]
        if len(t['ids']) != len(set(t['ids'])):
            raise ValueError(f'Duplicate records in topic: {t["id"]}')
    audiences = json.loads((ROOT / 'reading_groups.json').read_text(encoding='utf-8'))
    assigned = set()
    if len({a['id'] for a in audiences}) != len(audiences):
        raise ValueError('Duplicate reading group IDs')
    group_ids = {a['id'] for a in audiences}
    for t in topics:
        if set(t.get('suggested_readers', [])) - group_ids:
            raise ValueError(f'Unknown suggested readers: {t["id"]}')
    for a in audiences:
        selected = set(a.get('topics', []))
        if selected - topic_ids:
            raise ValueError(f'Unknown topics in {a["name"]}: {selected - topic_ids}')
        unknown_projects = set(a.get('projects', [])) - {t['project'] for t in topics}
        if unknown_projects:
            raise ValueError(f'Unknown projects: {unknown_projects}')
        for t in topics:
            if t['project'] in a.get('projects', []) or t['id'] in selected or a['id'] in t.get('suggested_readers', []):
                t.setdefault('audiences', []).append(a['id'])
                assigned.add(t['id'])
    if assigned != topic_ids:
        raise ValueError(f'Topics without readers: {topic_ids - assigned}')
    for t in topics:
        t['revision'] = fingerprint(t, records)
    raw = json.loads((ROOT / 'data' / 'RMU2027规则答疑.json').read_text(encoding='utf-8'))
    return dict(records=records, topics=topics, audiences=audiences,
                date=raw['exported_at'][:10], source=raw['source'])


MONTHLY_MARKER = '<!-- generated:qingflow-monthly -->'


def folder_name(audience):
    return audience['name'].replace('／', '与')


def topic_month(topic, records):
    months = [records[rid]['created'][:7] for rid in topic['ids']
              if re.match(r'^\d{4}-\d{2}-', records[rid]['created'])]
    return max(months) if months else '时间未知'


def originals(records):
    lines = ['## 完整问题与反馈原文', '']
    for r in sorted(records.values(), key=lambda r: int(r['id'])):
        lines += [f'<a id="qa-{r["id"]}"></a>', '', f'### #{r["id"]} · {r["event"]}', '',
                  f'{html.escape(r["school"])} / {html.escape(r["team"])} · {r["manual"]}', '',
                  f'共享记录创建：{r["created"]}；更新：{r["updated"]}', '']
        for label, text in [('问题原文', r['question']), ('反馈原文', r['answer'] or '（暂无反馈）')]:
            lines += [f'**{label}**', ''] + ['> ' + html.escape(line) for line in text.splitlines()] + ['']
        for field, label in [('attachments', '问题附件'), ('answerAttachments', '反馈附件')]:
            for i, url in enumerate(r[field], 1):
                if url.startswith(('https://', 'http://')):
                    lines.append(f'- [{label} {i}](<{url}>)')
        lines.append('')
    return lines


def markdown(data, previous='', audience=None, month=None):
    """Render a checklist; stable group/topic markers survive file moves and splits."""
    checked = set(re.findall(r'^- \[[xX]\].*<!-- read:([\w-]+/[\w-]+):([a-f0-9]+) -->$', previous, re.M))
    audiences = [audience] if audience else data['audiences']
    topics = [t for t in data['topics'] if month is None or topic_month(t, data['records']) == month]
    lines = [MONTHLY_MARKER, '', f'# {audience["name"] if audience else "全部组别"} · {month or "全部月份"}', '',
        f'资料快照：{data["date"]}。先读全员通读，再读自己的组别。', '',
        '[返回阅读目录](../../阅读清单.md)' if audience else '', '',
        '读完将 `- [ ]` 改成 `- [x]`，保留行末标记。重新生成时保留未变内容的勾选；内容变化后恢复未读。', '',
        '月份按共享记录创建时间划分，多条原答合并的专题放在其中最新月份。迁移时间不代表最初提问时间；后续修改仍保留在原月份，请留意恢复未读的条目。', '',
        '新增条目为反馈原文，关键词建议分类尚待人工核对；既有专题归纳未据新增答疑全面重审。适用赛事以原答为准。', '',
        f'[轻流共享答疑]({data["source"]}) · 附件链接可能过期。个人笔记请另存；生成文件中的其他修改会被覆盖。', '']
    used_ids = set()
    for a in audiences:
        selected = [t for t in topics if a['id'] in t['audiences']]
        if not selected:
            continue
        lines += [f'## {a["name"]}', '', a['description'], '']
        for t in selected:
            used_ids.update(t['ids'])
            key = f'{a["id"]}/{t["id"]}'
            mark = 'x' if (key, t['revision']) in checked else ' '
            links = '、'.join(f'[#{rid}](#qa-{rid})' for rid in t['ids'])
            label = '反馈原文' if t.get('verbatim') else '归纳'
            summary = html.escape(t['summary']).replace('\n', '\n    > ')
            lines += [f'- [{mark}] **{html.escape(t["title"])}**（{t["kind"]}） <!-- read:{key}:{t["revision"]} -->',
                      f'  - {label}：\n\n    > {summary}\n', f'  - 原答：{links}']
            for field, label in [('note', '说明'), ('status', '跟进')]:
                if t.get(field):
                    lines.append(f'  - {label}：{t[field]}')
        lines.append('')
    lines += originals({rid: data['records'][rid] for rid in used_ids})
    return '\n'.join(line.rstrip() for line in '\n'.join(lines).splitlines()).rstrip() + '\n'


def monthly_documents(data, previous=''):
    documents = {}
    index = ['# RMU 2027 · 阅读目录', '',
             '先读 **全员通读**，再进入自己的组别，按月份阅读并勾选。', '',
             '每个月的文件包含阅读清单和完整原答；同一条目在不同组别分别记录已读。', '',
             '月份按共享记录创建时间；合并专题按关联记录的最新月份。迁移时间不等于最初提问时间，后续修改仍保留在原月份。', '',
             '[个人分支、保存进度与更新教程](使用教程.md)', '']
    for a in data['audiences']:
        directory = Path('阅读资料') / folder_name(a)
        months = sorted({topic_month(t, data['records']) for t in data['topics'] if a['id'] in t['audiences']})
        group_index = [f'# {a["name"]}', '', a['description'], '', '[返回阅读目录](../../阅读清单.md)', '']
        index += [f'## [{a["name"]}]({directory.as_posix()}/README.md)', '']
        for month in months:
            count = sum(a['id'] in t['audiences'] and topic_month(t, data['records']) == month for t in data['topics'])
            name = f'{month}.md'
            documents[directory / name] = markdown(data, previous, a, month)
            group_index.append(f'- [{month}]({name}) · {count} 个条目')
            index.append(f'- [{month}]({directory.as_posix()}/{name}) · {count} 个条目')
        index.append('')
        documents[directory / 'README.md'] = '\n'.join(group_index) + '\n'
    documents[Path('阅读清单.md')] = '\n'.join(index)
    return documents


def read_state(path):
    paths = sorted(path.rglob('*.md')) if path.is_dir() else [path]
    return '\n'.join(p.read_text(encoding='utf-8') for p in paths if p.exists())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reading-state', type=Path, help='Restore checks from a backed-up Markdown file or directory')
    parser.add_argument('--backup-reading-state', type=Path, help='Save current checklist markers and exit')
    args = parser.parse_args()
    if args.reading_state and not args.reading_state.exists():
        parser.error('--reading-state does not exist')
    data = load_data()
    previous = read_state(args.reading_state) if args.reading_state else (
        read_state(ROOT / '阅读资料') + '\n' + read_state(ROOT / '阅读清单.md'))
    if args.backup_reading_state:
        lines = [line for line in previous.splitlines() if re.match(r'^- \[[ xX]\].*<!-- read:', line)]
        args.backup_reading_state.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        print(f'Saved reading state: {args.backup_reading_state}')
        return
    documents = monthly_documents(data, previous)
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
    template = (ROOT / 'faq.template.html').read_text(encoding='utf-8')
    (ROOT / 'index.html').write_text(template.replace('__FAQ_DATA__', payload), encoding='utf-8')
    for relative, content in documents.items():
        target = ROOT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    # Only remove obsolete monthly files owned by this generator, after migrating their read markers.
    for path in (ROOT / '阅读资料').rglob('*.md'):
        if path.relative_to(ROOT) not in documents and path.read_text(encoding='utf-8').startswith(MONTHLY_MARKER):
            path.unlink()
    print(f'Built index.html and {len(documents)} Markdown files: {len(data["records"])} records, '
          f'{len(data["topics"])} topics, {len(data["audiences"])} reading groups; all covered.')


if __name__ == '__main__':
    main()
