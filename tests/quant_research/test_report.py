from html.parser import HTMLParser
from unittest import TestCase

from quant_research.report import Column, Report, Section, Table


class Cells(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.headers, self.cells, self.links, self._tag = [], [], [], None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self._tag = tag
        attrs = dict(attrs)
        if tag == "th":
            self.headers.append(attrs.get("title"))
        for name in ("href",):
            if name in attrs:
                self.links.append(attrs[name])

    def handle_data(self, data):
        if self._tag == "td" and data.strip():
            self.cells.append(data)


class ReportTests(TestCase):
    columns = (Column("name", "Name", definition="What the row is <a>"),
               Column("ret", "Return", "percent", "Total return"),
               Column("alpha", "Alpha", "signed_percent", "Annual alpha"),
               Column("ok", "Feasible", "flag", "Met the limits"))

    def report(self):
        rows = [{"name": "A & B", "ret": -0.1234, "alpha": 0.00001, "ok": "True"},
                {"name": "C", "ret": float("nan"), "alpha": -0.0111, "ok": False}]
        return Report("Demo", ("Summary <b>text</b>",), (
            Section("First", table=Table(self.columns, rows)),
            Section("Second", table=Table(self.columns[:2], rows[:1])),
        ), downloads=(("Rows", "rows.csv"),))

    def test_every_column_is_defined_once_in_the_glossary_and_as_a_header_tooltip(self):
        page = Cells(self.report().html())
        glossary = page.cells[-8:]
        self.assertEqual(glossary[::2], ["Name", "Return", "Alpha", "Feasible"])
        self.assertEqual(glossary[1::2], ["What the row is <a>", "Total return", "Annual alpha", "Met the limits"])
        self.assertIn("What the row is <a>", page.headers)

    def test_values_are_formatted_by_kind_and_text_is_escaped(self):
        page = Cells(self.report().html())
        self.assertEqual(page.cells[:8], ["A & B", "−12.34%", "0.00%", "yes", "C", "—", "−1.11%", "no"])
        self.assertNotIn("<b>", self.report().html())

    def test_site_root_uses_the_site_stylesheet_and_index(self):
        local, published = self.report().html(), self.report().html("../../../")
        self.assertIn("<style>", local)
        self.assertIn('href="../../../style.css"', published)
        self.assertIn("../../../index.html", Cells(published).links)
        self.assertIn("rows.csv", Cells(published).links)
