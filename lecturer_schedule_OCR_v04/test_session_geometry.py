import unittest
from unittest.mock import patch
from pathlib import Path
from datetime import date
import numpy as np

from session_geometry_reader import noon_line, position_flags, scan_image


class SessionGeometryTests(unittest.TestCase):
    def test_noon_calibration_with_ocr_outlier(self):
        ticks = [(hour*60, (hour-6)*40+100) for hour in range(6, 20)]
        ticks.append((60, 500))
        self.assertAlmostEqual(noon_line(ticks, 700), 340)

    def test_missing_or_inconsistent_axis_rejected(self):
        for ticks in ([], [(360, 100)], [(360, 100), (420, 250), (480, 110)]):
            with self.subTest(ticks=ticks), self.assertRaises(ValueError):
                noon_line(ticks, 700)

    def test_calendar_showing_only_afternoon(self):
        ticks = [(hour*60, (hour-14)*40+100) for hour in range(14, 20)]
        noon = noon_line(ticks, 700)
        self.assertAlmostEqual(noon, 20)
        self.assertEqual(position_flags(120, noon), ('0','1'))

    def test_noon_can_be_outside_visible_morning_calendar(self):
        ticks = [(hour*60, (hour-6)*40+100) for hour in range(6, 10)]
        self.assertAlmostEqual(noon_line(ticks, 250), 340)

    def test_before_after_and_ambiguous_boundary(self):
        self.assertEqual(position_flags(200, 340), ('1', '0'))
        self.assertEqual(position_flags(400, 340), ('0', '1'))
        self.assertEqual(position_flags(340, 340), ('1', '1'))
        self.assertEqual(position_flags(339, 340), ('1', '1'))

    def test_scan_uses_positions_without_reading_event_text(self):
        img = np.zeros((700, 1050, 3), dtype=np.uint8)
        ticks = [(hour*60, (hour-6)*40+100) for hour in range(6, 20)]
        with patch('session_geometry_reader.np.fromfile', return_value=np.array([0], dtype=np.uint8)), \
                patch('session_geometry_reader.cv2.imdecode', return_value=img), \
                patch('session_geometry_reader.calendar_view', return_value=img), \
                patch('session_geometry_reader.find_header', return_value=('', [date(2026, 9, 28)], '')), \
                patch('session_geometry_reader.axis_ticks', return_value=ticks), \
                patch('session_geometry_reader.event_regions', return_value=[(100, 200, 130, 30), (100, 250, 130, 30), (235, 400, 130, 30)]), \
                patch('ocr_reader.time_candidates', side_effect=AssertionError('Must not OCR event times')):
            meta, events = scan_image(Path('PU0033.png'))
        self.assertEqual(meta['detected_event_count'], 3)
        self.assertEqual([e['date'] for e in events], ['2026-09-28', '2026-09-28', '2026-09-29'])
        self.assertEqual([(e['morning_busy'], e['afternoon_busy']) for e in events], [('1','0'), ('1','0'), ('0','1')])
        self.assertFalse(any('start_time' in e or 'end_time' in e for e in events))


if __name__ == '__main__':
    unittest.main()
