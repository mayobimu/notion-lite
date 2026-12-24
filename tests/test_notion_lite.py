import json
import unittest

import notion_lite


class NotionLiteTests(unittest.TestCase):
    def test_rest_flatten(self):
        page = {"object": "page", "properties": {
            "品名": {"id": "x", "type": "title", "title": [{"plain_text": "収納スペース"}]},
            "tags": {"type": "multi_select", "multi_select": [{"name": "A"}, {"name": "B"}]},
            "when": {"type": "date", "date": {"start": "2024-01-01", "end": "2024-01-02"}},
        }}
        self.assertEqual(notion_lite.parse_input(json.dumps(page)), [{"品名": "収納スペース", "tags": "A, B", "when": "2024-01-01→2024-01-02"}])

    def test_fields_and_missing(self):
        self.assertEqual(notion_lite.render([{"a": "x"}], ["missing", "a"]), "missing\ta\n\tx")

    def test_empty_results(self):
        self.assertEqual(notion_lite.render(notion_lite.parse_input('{"results":[]}')), "")

    def test_rows_dates_and_json_values(self):
        data = {"results": [{"date:日付:start": "2024-01-01", "date:日付:end": "2024-01-03", "tags": '["収納スペース"]'}]}
        row = notion_lite.parse_input(json.dumps(data))[0]
        self.assertEqual(row, {"tags": ["収納スペース"], "日付": "2024-01-01→2024-01-03"})

    def test_fetch_properties(self):
        # Real fetch payloads carry the page's own title/url at the top level.
        text = '<page url="https://example"><properties>{"品名":"氷"}</properties>schema noise</page>'
        payload = {"title": "Page A", "url": "https://example", "text": text}
        envelope = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        self.assertEqual(notion_lite.parse_input(json.dumps(envelope)), [{"品名": "氷", "title": "Page A", "url": "https://example"}])

    def test_fetch_ignores_ancestor_attrs(self):
        # Regression: ancestor-path holds other pages' title/url attributes;
        # they must not shadow the fetched page's own title/url.
        text = ('<page url="https://example/own"><ancestor-path>'
                '<parent-page url="https://example/parent" title="Parent"/>'
                '</ancestor-path><properties>{"品名":"氷"}</properties></page>')
        payload = {"title": "Own", "url": "https://example/own", "text": text}
        row = notion_lite.parse_input(json.dumps(payload))[0]
        self.assertEqual(row["title"], "Own")
        self.assertEqual(row["url"], "https://example/own")

    def test_rows_scalar_like_strings_stay_strings(self):
        # Regression: text values that merely look like JSON scalars
        # ("123" / "true" / "null") must not be type-converted.
        data = {"results": [{"code": "123", "flag": "true", "note": "null", "name": "通常の文字列"}]}
        row = notion_lite.parse_input(json.dumps(data))[0]
        self.assertEqual(row, {"code": "123", "flag": "true", "note": "null", "name": "通常の文字列"})

    def test_negative_max_chars_rejected(self):
        with self.assertRaises(SystemExit):
            notion_lite.main(["--max-chars", "-1"])

    def test_jsonl_max_chars(self):
        out = notion_lite.render([{"a": "1234567890"}], ["a"], fmt="jsonl", max_chars=4)
        self.assertEqual(json.loads(out), {"a": "1234…"})


if __name__ == "__main__": unittest.main()
