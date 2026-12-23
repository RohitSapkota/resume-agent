import unittest
from html.parser import HTMLParser

from resume_agent_crewai.portfolio import render_site


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def attributes(self, name):
        return [attrs[name] for _, attrs in self.elements if name in attrs]


class PortfolioTests(unittest.TestCase):
    def test_links_and_highlights_have_matching_targets(self):
        text = """Zoë García
PLATFORM ENGINEER
zoe+work@example.org | (+61) 416 000 000 | github.com/zoe
Professional Summary
Infrastructure & tooling
Experience
Engineer | 2021 - Present
- Improved throughput by 35%.
- Built an API for 7 teams.
Projects
Cloud tooling
• Automated reporting.
Projects
● Automated reporting.
"""
        chosen = "Improved throughput by 35%."
        site = render_site(text, highlights=[chosen, chosen, "Fictional project"])
        self.assertEqual(set(site), {"index.html", "styles.css", "script.js"})
        html = site["index.html"]
        page = Page(html)
        hrefs = page.attributes("href")
        self.assertIn("mailto:zoe+work@example.org", hrefs)
        self.assertIn("tel:+61416000000", hrefs)
        self.assertIn("https://github.com/zoe", hrefs)
        self.assertEqual(len(page.attributes("id")), len(set(page.attributes("id"))))
        for link in hrefs:
            if link.startswith("#"):
                self.assertIn(link[1:], page.attributes("id"))
        self.assertIn("Zoë García", html)
        self.assertIn("Infrastructure &amp; tooling", html)
        self.assertEqual(html.count(chosen), 2)  # Once in the highlights and once in context.
        self.assertNotIn("Fictional project", html)
        self.assertIn("<small>2021 - Present</small>", html)
        self.assertIn("@media print", site["styles.css"])

    def test_only_trusted_code_and_assets_can_run(self):
        bullet = '<script>alert("bad")</script>'
        text = f"""<svg onload="bad">
javascript:alert(1) | data:text/html,test | example.org/"bad
Skills
- <b>Languages</b>: Python & C++
Projects
<img src=x onerror=bad>
- {bullet}
"""
        site = render_site(text, highlights=[bullet])
        page = Page(site["index.html"])
        self.assertEqual(page.attributes("src"), ["script.js"])
        self.assertTrue(
            all(h.startswith("#") or h == "styles.css" for h in page.attributes("href"))
        )
        self.assertEqual(sum(tag == "script" for tag, _ in page.elements), 1)
        self.assertFalse(any(k.startswith("on") for _, attrs in page.elements for k in attrs))
        self.assertNotIn("<img", site["index.html"])
        self.assertIn("&lt;script&gt;", site["index.html"])
        self.assertEqual(site["script.js"], render_site("Sample", highlights=[])["script.js"])

    def test_resume_without_standalone_headings_keeps_all_content(self):
        text = "Alex Sample\nEngineer\n- Wrote reports.\nWorked across two offices."
        site = render_site(text, highlights=[])
        self.assertEqual(site, render_site(text, highlights=[]))
        self.assertIn("Wrote reports.", site["index.html"])
        self.assertIn("Worked across two offices.", site["index.html"])
        self.assertNotIn("<aside", site["index.html"])

    def test_empty_text_is_rejected(self):
        with self.assertRaises(ValueError):
            render_site("   \n ", highlights=[])
