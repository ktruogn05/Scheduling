import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import main


class LecturerSyncTests(unittest.TestCase):
    def test_preserves_existing_data_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(main, 'INPUT', Path(directory)):
            path = Path(directory) / 'lecturers.csv'
            path.write_text('lecturer_id,lecturer_name,note\nPU1786,Existing name,keep\n', encoding='utf-8')
            manifest = [{'lecturer_id': value} for value in ['PU0033', 'PU1786', 'PU0033']]
            main.sync_lecturers(manifest)
            first = path.read_bytes()
            main.sync_lecturers(manifest)
            self.assertEqual(path.read_bytes(), first)
            rows = pd.read_csv(path, keep_default_na=False)
            self.assertEqual(rows.lecturer_id.tolist(), ['PU1786', 'PU0033'])
            self.assertEqual(rows.lecturer_name.tolist(), ['Existing name', ''])
            self.assertEqual(rows.note.tolist(), ['keep', ''])

    def test_scan_creates_roster_and_builds_matrix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = root / 'input'
            inputs.mkdir()
            (inputs / 'day_mapping.csv').write_text('date,day_index\n2026-09-28,0\n', encoding='utf-8')
            (root / 'screenshots').mkdir()
            (root / 'screenshots' / 'unnamed.png').touch()
            metadata = dict(source_image='unnamed.png', lecturer_id='PU0033',
                            week_monday='2026-09-28', detected_event_count=0)
            with patch.object(main, 'ROOT', root), patch.object(main, 'INPUT', inputs), \
                 patch.object(main, 'OUT', root / 'output'), \
                 patch.object(main, 'detect', return_value=(metadata, [], [])):
                main.scan()
            roster = pd.read_csv(inputs / 'lecturers.csv', keep_default_na=False)
            self.assertEqual(roster.to_dict('records'), [{'lecturer_id': 'PU0033', 'lecturer_name': ''}])
            matrix = pd.read_csv(root / 'output' / 'a_pij.csv')
            self.assertEqual(matrix.iloc[0].tolist(), ['PU0033', 1, 1])


if __name__ == '__main__':
    unittest.main()
