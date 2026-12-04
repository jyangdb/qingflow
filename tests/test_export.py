import unittest
from export_table import fetch_pages, table


class ExportTests(unittest.TestCase):
    def fixture(self):
        return [{'data': {'total': 1, 'list': [{
            'applyId': 'record-1', 'applyBaseInfo': {'applyTime': '2026-12-03T17:59:36'},
            'lastUpdateTime': '1796291977000',
            'answers': [{'queId': 1, 'queTitle': '编号', 'values': [{'dataValue': '659'}]},
                        {'queId': 2, 'queTitle': '反馈 Answer', 'values': [{'dataValue': '第一行\n第二行'}]}]
        }]}}]

    def test_missing_time_columns_use_metadata_and_preserve_multiline(self):
        headers, rows = table(self.fixture())
        self.assertEqual(headers[-2:], ['申请时间', '更新时间'])
        self.assertEqual(rows[0][:3], ['659', '第一行\n第二行', '2026-12-03 17:59:36'])
        self.assertEqual(rows[0][-1], '2026-12-03 17:59:37')

    def test_inconsistent_total_is_rejected(self):
        pages = self.fixture()
        pages[0]['data']['total'] = 2
        with self.assertRaises(ValueError):
            table(pages)

    def test_invalid_source_is_rejected_before_network(self):
        with self.assertRaises(ValueError):
            fetch_pages('https://example.com/appView/app/shareView/view')
