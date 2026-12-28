import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.links = []
        self.tags = []
        self.feed(path.read_text(encoding='utf-8'))

    def handle_starttag(self, tag, attributes):
        self.tags.append(tag)
        attrs = dict(attributes)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        for name in ('href', 'src'):
            if name in attrs:
                self.links.append(attrs[name])


class PublishedSpikes(unittest.TestCase):
    def test_every_spike_has_an_indexed_article(self):
        landing = Page(Path('pages/index.html'))
        self.assertEqual(landing.tags.count('article'), landing.tags.count('h3'), 'one title per index entry')
        for source in sorted(Path('docs/spikes').glob('*.md')):
            with self.subTest(spike=source.stem):
                route = f'research/{source.stem}/index.html'
                self.assertIn(route, landing.links)
                article = Page(Path('pages', route))
                self.assertEqual(article.tags.count('h1'), 1)
                self.assertIn('article', article.tags)

    def test_links_downloads_and_fragments_stay_on_site(self):
        root = Path('pages').resolve()
        for path in sorted(root.rglob('*.html')):
            for link in Page(path).links:
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(page=path.relative_to(root), link=link):
                    target = (path.parent / unquote(url.path)).resolve() if url.path else path
                    if target.is_dir():
                        target /= 'index.html'
                    self.assertTrue(target.is_relative_to(root))
                    self.assertTrue(target.is_file())
                    if url.fragment:
                        self.assertIn(unquote(url.fragment), Page(target).ids)


if __name__ == '__main__':
    unittest.main()
