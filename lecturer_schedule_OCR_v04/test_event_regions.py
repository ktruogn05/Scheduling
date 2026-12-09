"""Regression expectations checked against the supplied screenshots."""
import unittest
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from ocr_reader import event_regions, calendar_view


class EventRegionsTests(unittest.TestCase):
    def test_sample_counts_by_day(self):
        expected = {
            '0442': [0, 0, 0, 1, 0, 0, 0],
            '1026': [3, 3, 3, 3, 2, 2, 0],
            '1075': [0, 0, 0, 1, 0, 2, 0],
            '1450': [2, 2, 0, 1, 2, 4, 1],
            '1786': [2, 2, 2, 3, 2, 1, 0],
        }
        for code, counts in expected.items():
            with self.subTest(code=code):
                path = Path(__file__).parent / 'screenshots' / f'sample_PU{code}.png'
                full_page = not path.exists()
                if not path.exists():
                    path = path.with_name(f'PU{code}.png')
                img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
                self.assertIsNotNone(img)
                if full_page:
                    img = calendar_view(img)
                width = img.shape[1]
                rects = event_regions(img)
                days = Counter(int(((x+rw/2)/width-.09)/(.90/7))
                               for x, y, rw, rh in rects)
                self.assertEqual(len(rects), sum(counts))
                self.assertEqual([days[i] for i in range(7)], counts)

    def test_blank_image(self):
        self.assertEqual(event_regions(np.full((600, 1050, 3), 255, np.uint8)), [])

    def test_touching_headers_without_isolated_reference(self):
        img = np.full((600, 1050, 3), 255, np.uint8)
        img[150:185, 95:1040] = (150, 50, 40)
        self.assertEqual(len(event_regions(img)), 7)


if __name__ == '__main__':
    unittest.main()
