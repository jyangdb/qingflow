import contextlib
import copy
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_faq
from build_faq import load_data, monthly_documents, topic_month


class MonthlyReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()

    def test_every_group_topic_is_in_exactly_one_month(self):
        docs = monthly_documents(self.data)
        expected = {(a, t['id']) for t in self.data['topics'] for a in t['audiences']}
        actual = []
        for path, text in docs.items():
            if path.name == 'README.md' or path == Path('阅读清单.md'):
                continue
            markers = re.findall(r'<!-- read:([\w-]+)/([\w-]+):', text)
            actual.extend(markers)
            for _, topic_id in markers:
                topic = next(t for t in self.data['topics'] if t['id'] == topic_id)
                self.assertEqual(path.stem, topic_month(topic, self.data['records']))
                for rid in topic['ids']:
                    self.assertIn(f'<a id="qa-{rid}"></a>', text)
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(expected))

    def test_topic_uses_latest_source_month_and_handles_unknown_time(self):
        topic = {'ids': ['1', '2']}
        self.assertEqual(topic_month(topic, {'1': {'created': '2026-10-01'}, '2': {'created': '2026-11-01'}}), '2026-11')
        self.assertEqual(topic_month({'ids': ['1']}, {'1': {'created': ''}}), '时间未知')

    def test_index_links_point_to_generated_files(self):
        docs = monthly_documents(self.data)
        for path, text in docs.items():
            if path.name != 'README.md' and path != Path('阅读清单.md'):
                continue
            for link in re.findall(r'\]\(([^)]+)\)', text):
                if link == '使用教程.md':
                    continue
                from posixpath import normpath
                self.assertIn(Path(normpath(str(path.parent / link))), docs)

    def test_legacy_migration_backup_and_restore_after_upstream_replacement(self):
        data = copy.deepcopy(self.data)
        topic = data['topics'][0]
        group = topic['audiences'][0]
        marker = f'- [x] 已读 <!-- read:{group}/{topic["id"]}:{topic["revision"]} -->'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / '阅读清单.md').write_text(marker, encoding='utf-8')
            (root / 'faq.template.html').write_text('__FAQ_DATA__', encoding='utf-8')
            backup = root / 'backup.md'
            def run(*args):
                with patch.object(build_faq, 'ROOT', root), patch.object(build_faq, 'load_data', return_value=data), patch('sys.argv', ['build_faq.py', *args]), contextlib.redirect_stdout(io.StringIO()):
                    build_faq.main()
            def checked_count():
                return len(re.findall(r'^- \[x\]', build_faq.read_state(root / '阅读资料'), re.M))
            run()
            self.assertEqual(checked_count(), 1)
            run('--backup-reading-state', str(backup))
            # Simulate replacing generated monthly files with upstream's unread versions.
            for path in (root / '阅读资料').rglob('*.md'):
                path.write_text(path.read_text().replace('- [x]', '- [ ]'), encoding='utf-8')
            run('--reading-state', str(backup))
            self.assertEqual(checked_count(), 1)
            # When the material changes, the old backed-up check must expire.
            topic['revision'] = 'new-revision'
            run('--reading-state', str(backup))
            self.assertEqual(checked_count(), 0)
