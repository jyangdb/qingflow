import copy
import re
import unittest

from build_faq import fingerprint, load_data, markdown


class ReadingChecklistTests(unittest.TestCase):
    def setUp(self):
        self.data = load_data()

    def test_all_sources_have_originals_and_readers(self):
        doc = markdown(self.data)
        self.assertEqual(len(re.findall(r'^### #', doc, re.M)), len(self.data['records']))
        for topic in self.data['topics']:
            self.assertTrue(topic['audiences'])
        for rid in self.data['records']:
            self.assertIn(f'<a id="qa-{rid}"></a>', doc)

    def test_checked_state_survives_rebuild_only_in_its_group(self):
        doc = markdown(self.data)
        changed = doc.replace('\n- [ ]', '\n- [x]', 1)
        rebuilt = markdown(self.data, changed)
        self.assertEqual(rebuilt, changed)
        self.assertEqual(len(re.findall(r'^- \[x\]', rebuilt, re.M)), 1)

    def test_changed_answer_invalidates_previous_read(self):
        doc = markdown(self.data).replace('\n- [ ]', '\n- [x]', 1)
        group, topic_id = re.search(r'\[x\].*read:([\w-]+)/([\w-]+):', doc).groups()
        data = copy.deepcopy(self.data)
        topic = next(t for t in data['topics'] if t['id'] == topic_id)
        data['records'][topic['ids'][0]]['answer'] += '\n新增答复'
        topic['revision'] = fingerprint(topic, data['records'])
        self.assertFalse(re.search(r'^- \[x\]', markdown(data, doc), re.M))

    def test_refreshed_attachment_signature_keeps_read_state(self):
        topic = next(t for t in self.data['topics'] if any(self.data['records'][rid]['attachments'] for rid in t['ids']))
        before = fingerprint(topic, self.data['records'])
        records = copy.deepcopy(self.data['records'])
        for rid in topic['ids']:
            records[rid]['attachments'] = [url.split('?')[0] + '?signature=new' for url in records[rid]['attachments']]
        self.assertEqual(before, fingerprint(topic, records))

    def test_verbatim_feedback_matches_current_source(self):
        for topic in self.data['topics']:
            if topic.get('verbatim'):
                self.assertEqual(topic['summary'], self.data['records'][topic['ids'][0]]['answer'] or '（暂无反馈）')

    def test_generation_is_stable(self):
        first = markdown(self.data)
        self.assertEqual(first, markdown(load_data(), first))


if __name__ == '__main__':
    unittest.main()
