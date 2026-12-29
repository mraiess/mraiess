from datetime import date, timedelta
import unittest
from xml.etree import ElementTree as ET

import refresh_profile as p

def fixture(counts, missing=None):
    start=date(2025, 1, 1)
    chunks=[]
    for i,count in enumerate(counts):
        day=start+timedelta(days=i)
        key=f"contribution-day-component-{i}"
        chunks.append(f'<td id="{key}" data-date="{day}" data-level="{int(bool(count))}"></td>')
        if i != missing:
            label="No contributions" if count==0 else f"{count} contribution"+("s" if count!=1 else "")
            chunks.append(f'<tool-tip for="{key}">{label} on January 1st.</tool-tip>')
    return ''.join(chunks)

class RefreshTests(unittest.TestCase):
    def test_complete_calendar_and_streak(self):
        days=p.parse_calendar(fixture([0]*359+[1,2,0,1,1,0]))
        self.assertEqual(sum(d[2] for d in days),5)
        self.assertEqual(p.streaks(days),(2,2))
    def test_week_aligned_calendar(self):
        for length in range(365, 373):
            with self.subTest(length=length):
                days=p.parse_calendar(fixture([1]+[0]*(length-2)+[2]))
                self.assertEqual(len(days),length)
                self.assertEqual(sum(d[2] for d in days),3)
    def test_oversized_calendar_fails(self):
        with self.assertRaises(ValueError):
            p.parse_calendar(fixture([0]*373))
    def test_gapped_calendar_fails(self):
        html=fixture([0]*367).replace('data-date="2025-01-02"','data-date="2025-01-03"',1)
        with self.assertRaises(ValueError):
            p.parse_calendar(html)
    def test_missing_tooltip_fails(self):
        with self.assertRaises(ValueError):
            p.parse_calendar(fixture([0]*365,missing=99))
    def test_partial_calendar_fails(self):
        with self.assertRaises(ValueError):
            p.parse_calendar(fixture([0]*364))
    def test_mismatched_count_fails(self):
        with self.assertRaises(ValueError):
            p.parse_calendar(fixture([0]*365).replace('data-level="0"','data-level="1"',1))
    def test_svg_valid_and_escaped(self):
        days=p.parse_calendar(fixture([0]*364+[2]))
        for theme in p.THEMES.values():
            pr={"repository_url":"https://api.github.com/repos/test/example","number":1,"title":"A < B & C","state":"open","pull_request":{}}
            for svg in (p.activity(days,theme),p.stats([{"language":"C++"}],[pr],theme),p.oss([pr],theme),p.footer(theme)):
                ET.fromstring(svg)
                self.assertIn("prefers-reduced-motion",svg)
            self.assertIn("A &lt; B &amp; C",p.oss([pr],theme))
    def test_merged_not_counted_as_closed(self):
        pr={"state":"closed","pull_request":{"merged_at":"2026-12-01T00:00:00Z"}}
        s=p.stats([], [pr], p.THEMES["dark"])
        self.assertIn("1 merged, 0 closed",s)

if __name__=="__main__":
    unittest.main()
