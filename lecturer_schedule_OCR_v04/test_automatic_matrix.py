import unittest
from unittest.mock import patch
from pathlib import Path
import pandas as pd
import numpy as np
from main import availability_matrix, IMAGE_COLUMNS, EVENT_COLUMNS
from geometry_reader import detect


class AutomaticMatrixTests(unittest.TestCase):
    def setUp(self):
        crop_patch = patch('geometry_reader.calendar_view', side_effect=lambda img: img)
        crop_patch.start()
        self.addCleanup(crop_patch.stop)
        self.manifest = pd.DataFrame([['one.png', 'PU0001', '2026-09-28', '1']], columns=IMAGE_COLUMNS)
        self.lecturers = pd.DataFrame({'lecturer_id': ['PU0001', 'PU0002']})
        self.mapping = pd.DataFrame({'date': ['2026-09-28', '2026-10-05'], 'day_index': ['0', '1']})
        self.events = pd.DataFrame([['one.png', 'PU0001', '2026-09-28', '2026-09-28',
                                     '1', '0', '09:30']], columns=EVENT_COLUMNS)

    def test_busy_free_and_missing_week(self):
        result = availability_matrix(self.manifest, self.events, self.lecturers, self.mapping)
        self.assertEqual(result.iloc[0].tolist(), ['PU0001', 0, 1, 0, 0])
        self.assertEqual(result.iloc[1].tolist(), ['PU0002', 0, 0, 0, 0])

    def test_edited_start_overrides_old_flags(self):
        for value, expected in [('00:00', [0,1]), ('12:09', [0,1]),
                                ('12:10', [1,0]), ('23:59', [1,0]), ('', [0,0])]:
            with self.subTest(value=value):
                self.events['estimated_start'] = value
                result = availability_matrix(self.manifest, self.events, self.lecturers, self.mapping)
                self.assertEqual(result.iloc[0].tolist()[1:3], expected)
        self.events['estimated_start'] = '25:00'
        with self.assertRaises(ValueError):
            availability_matrix(self.manifest, self.events, self.lecturers, self.mapping)

    def test_empty_week(self):
        self.manifest['detected_event_count'] = '0'
        result = availability_matrix(self.manifest, self.events.iloc[:0], self.lecturers, self.mapping)
        self.assertEqual(result.iloc[0].tolist(), ['PU0001', 1, 1, 0, 0])

    def test_mismatched_count_rejected(self):
        self.manifest['detected_event_count'] = '2'
        with self.assertRaises(ValueError):
            availability_matrix(self.manifest, self.events, self.lecturers, self.mapping)

    def test_duplicate_events_union(self):
        self.manifest['detected_event_count'] = '2'
        events = pd.concat([self.events, self.events])
        result = availability_matrix(self.manifest, events, self.lecturers, self.mapping)
        self.assertEqual(result.iloc[0].tolist(), ['PU0001', 0, 1, 0, 0])

    def test_ocr_session_boundaries_and_unreadable(self):
        from datetime import date
        for text, expected in [('09:30-12:10', ('1', '0')), ('12:10-15:40', ('0', '1')),
                               ('11:00-13:00', ('1', '0')), ('unreadable', ('1', '1'))]:
            with self.subTest(text=text), \
                 patch('geometry_reader.cv2.imread', return_value=np.zeros((600, 1050, 3), np.uint8)), \
                 patch('geometry_reader.find_header', return_value=('PU0001', [date(2026, 9, 28)], '')), \
                 patch('geometry_reader.axis_ticks', return_value=[]), \
                 patch('geometry_reader.event_regions', return_value=[(95, 150, 133, 34)]), \
                 patch('geometry_reader.ocr', return_value=text), \
                 patch('geometry_reader.time_candidates', return_value=[]):
                _, events, _ = detect(Path('one.png'))
                self.assertEqual((events[0]['morning_busy'], events[0]['afternoon_busy']), expected)

    def test_afternoon_geometry_rejects_wrong_ocr_hour(self):
        from datetime import date
        with patch('geometry_reader.cv2.imread', return_value=np.zeros((600, 1050, 3), np.uint8)), \
             patch('geometry_reader.find_header', return_value=('PU0001', [date(2026, 9, 28)], '')), \
             patch('geometry_reader.axis_ticks', return_value=[]), \
             patch('geometry_reader.axis_fit', return_value=(0.5, -300)), \
             patch('geometry_reader.event_regions', return_value=[(95, 150, 133, 34)]), \
             patch('geometry_reader.ocr', return_value='05:45-18:25'):
            _, events, _ = detect(Path('one.png'))
            self.assertNotIn('start_time', events[0])
            self.assertEqual(events[0]['estimated_start'], '15:00')
            self.assertEqual((events[0]['morning_busy'], events[0]['afternoon_busy']), ('0', '1'))


if __name__ == '__main__':
    unittest.main()
