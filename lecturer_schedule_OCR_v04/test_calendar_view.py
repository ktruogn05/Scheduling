import unittest
from unittest.mock import patch
from pathlib import Path
from collections import Counter
import cv2
import numpy as np
from ocr_reader import calendar_view, find_header, event_regions


class CalendarViewTests(unittest.TestCase):
    def test_full_browser_screenshot(self):
        path = Path(__file__).parent / 'screenshots' / 'PU0033.png'
        img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertIsNotNone(img)
        cropped = calendar_view(img)
        self.assertLess(cropped.shape[1], img.shape[1])
        code, dates, _ = find_header(cropped)
        self.assertEqual(code, 'PU0033')
        self.assertEqual([d.isoformat() for d in dates],
                         ['2026-09-28', '2026-09-29', '2026-09-30',
                          '2026-10-01', '2026-10-02', '2026-10-03', '2026-10-04'])
        width = cropped.shape[1]
        days = Counter(int(((x+rw/2)/width-.09)/(.90/7))
                       for x, y, rw, rh in event_regions(cropped))
        self.assertEqual([days[i] for i in range(7)], [1, 1, 0, 3, 2, 1, 1])

    def test_no_date_row_keeps_image(self):
        img = np.zeros((600, 1000, 3), np.uint8)
        with patch('ocr_reader.pytesseract.image_to_data', return_value={'text': []}):
            self.assertIs(calendar_view(img), img)

    def test_existing_cropped_layout_keeps_image(self):
        img = np.zeros((700, 1040, 3), np.uint8)
        data = {'text': ['28/09/2026', '29/09/2026', '30/09/2026', '01/10/2026'],
                'left': [120, 254, 388, 522], 'width': [80]*4, 'top': [55]*4}
        with patch('ocr_reader.pytesseract.image_to_data', return_value=data):
            self.assertIs(calendar_view(img), img)


if __name__ == '__main__':
    unittest.main()
