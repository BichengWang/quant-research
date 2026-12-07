"""Standard HTML report: a summary, sections of tables, downloads and a glossary of every column.

Every table column is a `Column` with a definition. Headers carry the definition as a tooltip,
and a closing "Columns" section lists each column used in the report once. With `site_root`
the page uses the research site's stylesheet and header; without it, a small inline style keeps
a local report readable.
"""

from dataclasses import dataclass, field
from html import escape
from math import isfinite

KINDS = ("text", "int", "number", "ratio", "percent", "signed_percent", "multiple", "flag")


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    kind: str = "text"
    definition: str = ""

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"unknown column kind: {self.kind}")

    def cell(self, value) -> str:
        if value is None or value == "" or (isinstance(value, float) and not isfinite(value)):
            return "—"
        if self.kind == "text":
            return escape(str(value))
        if self.kind == "flag":
            return "yes" if str(value).lower() in ("true", "1", "yes") else "no"
        number = float(value)
        text = {
            "int": f"{number:,.0f}",
            "number": f"{number:,.2f}",
            "ratio": f"{number:.2f}",
            "percent": f"{number:.2%}",
            "signed_percent": f"{number:+.2%}" if round(number, 4) else "0.00%",
            "multiple": f"{number:.2f}×",
        }[self.kind]
        return text.replace("-", "−")


@dataclass(frozen=True)
class Table:
    columns: tuple[Column, ...]
    rows: list[dict]

    def html(self) -> str:
        head = "".join(f'<th scope="col" title="{escape(c.definition)}">{escape(c.label)}</th>' for c in self.columns)
        body = "\n".join("<tr>" + "".join(f"<td>{c.cell(row.get(c.key))}</td>" for c in self.columns) + "</tr>"
                         for row in self.rows)
        return (f'<div class="table-scroll" role="region" aria-label="Report table" tabindex="0">\n'
                f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody>\n</table>\n</div>\n")


@dataclass(frozen=True)
class Section:
    title: str
    paragraphs: tuple[str, ...] = ()
    table: Table | None = None
    notes: tuple[str, ...] = ()

    @property
    def anchor(self) -> str:
        return "".join(ch if ch.isalnum() else "-" for ch in self.title.lower()).strip("-")


@dataclass(frozen=True)
class Report:
    title: str
    summary: tuple[str, ...]
    sections: tuple[Section, ...]
    downloads: tuple[tuple[str, str], ...] = ()  # (label, relative href)
    kicker: str = "Report"
    footer: str = ""
    extra_columns: tuple[Column, ...] = field(default=())

    def glossary(self) -> Section:
        seen: dict[str, Column] = {}
        for column in [c for s in self.sections if s.table for c in s.table.columns] + list(self.extra_columns):
            seen.setdefault(column.label, column)
        rows = [{"label": c.label, "definition": c.definition} for c in seen.values()]
        columns = (Column("label", "Column", definition="The column heading used in this report"),
                   Column("definition", "What it means", definition="How the value is defined or computed"))
        return Section("Columns", ("Every column in this report, in order of first use.",), Table(columns, rows))

    def html(self, site_root: str | None = None) -> str:
        sections = list(self.sections)
        if self.downloads:
            links = " · ".join(f'<a href="{escape(href)}">{escape(label)}</a>' for label, href in self.downloads)
            sections.append(Section("Downloads", notes=(links,)))
        sections.append(self.glossary())
        contents = "\n".join(f'          <li><a href="#{s.anchor}">{escape(s.title)}</a></li>' for s in sections)
        parts = []
        for section in sections:
            parts.append(f'<h2 id="{section.anchor}">{escape(section.title)}</h2>\n')
            parts += [f"<p>{escape(p)}</p>\n" for p in section.paragraphs]
            if section.table:
                parts.append(section.table.html())
            parts += [f'<p class="meta">{note}</p>\n' for note in section.notes]  # notes may hold links
        if site_root is None:
            head = f"<style>{FALLBACK_CSS}</style>"
            bar = ""
        else:
            head = f'<link rel="stylesheet" href="{site_root}style.css">'
            bar = (f'  <header class="site-bar wrap">\n    <a class="wordmark" href="{site_root}index.html">'
                   f"Research index</a>\n  </header>\n")
        summary = "".join(f"<p>{escape(p)}</p>\n" for p in self.summary)
        footer = f'      <footer>\n        <p class="meta">{escape(self.footer)}</p>\n      </footer>\n' if self.footer else ""
        return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(self.title)}</title>
  {head}
</head>
<body>
{bar}  <main id="main" class="wrap">
    <article class="spike report">
      <header>
        <p class="kicker">{escape(self.kicker)}</p>
        <h1>{escape(self.title)}</h1>
      </header>
{summary}      <nav aria-label="On this page">
        <strong>On this page</strong>
        <ul>
{contents}
        </ul>
      </nav>
{"".join(parts)}{footer}    </article>
  </main>
</body>
</html>
'''


# Shared definitions, so every report describes the engine's statistics the same way.
STANDARD = {c.key: c for c in (
    Column("symbol", "Symbol", definition="Ticker in the roster"),
    Column("outcome", "Outcome", definition="scored: replayed with trades; no_trades: replayed without a fill; "
                                            "unscored: not replayed, see the coverage file"),
    Column("first_day", "First day", definition="First session replayed"),
    Column("last_day", "Last day", definition="Last session replayed"),
    Column("sessions", "Sessions", "int", "Trading sessions replayed"),
    Column("missing_sessions", "Missing sessions", "int",
           "Calendar sessions without a price between the first and last day"),
    Column("trailing_sessions", "Trailing sessions", "int",
           "Calendar sessions after the last price, up to the cutoff"),
    Column("total_return", "Total return", "percent", "Final equity ÷ starting capital − 1"),
    Column("benchmark_return", "Buy-and-hold return", "percent",
           "Total return of holding the same stock over the same days, dividends reinvested"),
    Column("cagr", "CAGR", "percent",
           "Compound annual growth rate: (ending value ÷ starting value) ^ (1 ÷ years) − 1"),
    Column("sharpe", "Sharpe", "ratio",
           "Mean daily return ÷ standard deviation of daily returns × √252, with a 0% risk-free rate"),
    Column("sortino", "Sortino", "ratio",
           "Mean daily return ÷ downside deviation × √252; downside deviation is the root mean square "
           "of daily returns, counting gains as zero"),
    Column("alpha", "Alpha per year", "signed_percent",
           "Annual return beta does not explain: 252 × (mean daily return − beta × mean benchmark return)"),
    Column("beta", "Beta", "ratio",
           "Covariance of daily returns with the benchmark's ÷ variance of the benchmark's; 1 moves with it"),
    Column("max_drawdown", "Max drawdown", "percent", "Largest fall from a running peak, as a share of that peak"),
    Column("orders", "Orders", "int", "Filled orders"),
    Column("final_equity", "Final equity", "number", "Account value at the last close, in dollars"),
)}


FALLBACK_CSS = ("body{font:1rem/1.5 system-ui,sans-serif;margin:1.5rem;color-scheme:light dark}"
                ".table-scroll{overflow-x:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums}"
                "th,td{white-space:nowrap;border-bottom:1px solid GrayText;padding:.4rem;text-align:right}"
                "th:first-child,td:first-child{text-align:left}th{cursor:help}")
