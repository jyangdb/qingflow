"""Build the offline FAQ from the exported CSV and reviewed topic definitions."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
with (ROOT / 'RMU2027规则答疑.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
records = {}
for r in rows:
    keys = list(r)
    records[r['编号']] = dict(id=r['编号'], school=r[keys[2]], team=r[keys[3]],
        event=r[keys[4]].split()[0], manual=r[keys[5]].split()[0], question=r[keys[6]],
        attachments=r[keys[7]].splitlines(), answer=r[keys[8]],
        answerAttachments=r[keys[9]].splitlines(), created=r[keys[10]], updated=r[keys[11]])
topics = json.loads((ROOT / 'topics.json').read_text())
covered = {str(i) for t in topics for i in t['ids']}
assert covered == set(records), f'Coverage mismatch: {covered ^ set(records)}'
assert len({t['id'] for t in topics}) == len(topics)
for t in topics:
    assert len(t['ids']) == len(set(t['ids']))
    t['ids'] = [str(i) for i in t['ids']]
data = dict(records=records, topics=topics, date='2026-10-21',
    source=json.loads((ROOT / 'RMU2027规则答疑.json').read_text())['source'])
payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
template = (ROOT / 'faq.template.html').read_text()
out = ROOT.parent / 'index.html'
out.write_text(template.replace('__FAQ_DATA__', payload))
print(f'Built {out.name}: {len(records)} records, {len(topics)} topics; all records covered.')
