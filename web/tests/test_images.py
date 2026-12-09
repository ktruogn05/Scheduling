from pathlib import Path
import sys
import types
import unittest
import tempfile
import threading
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import data,images
from test_services import fixture


class ImageTests(unittest.TestCase):
    def test_multiple_events_in_one_session_merge_into_one_busy_cell(self):
        core=data.load_core(*fixture())
        module=types.ModuleType('session_geometry_reader')
        meta=dict(lecturer_id='P1',week_monday='2026-11-02')
        found=[dict(date='2026-11-02',morning_busy='1',afternoon_busy='0') for _ in range(2)]
        found.append(dict(date='2026-11-03',morning_busy='0',afternoon_busy='1'))
        module.scan_image=lambda path:(meta,found)
        with patch.dict(sys.modules,session_geometry_reader=module):
            frame,_,events,errors=images.scan(['P1.png'],core,['2026-11-02','2026-11-03'])
        self.assertFalse(errors)
        self.assertEqual(len(events),3)
        self.assertEqual(frame.iloc[0,2:].tolist(),['BUSY','UNKNOWN','UNKNOWN','BUSY'])

    def test_parallel_scan_preserves_order_and_reports_failed_image(self):
        core=data.load_core(*fixture())
        module=types.ModuleType('session_geometry_reader')
        barrier=threading.Barrier(3)
        def reader(path):
            barrier.wait(timeout=5)
            if path.stem=='broken':
                raise ValueError('Unreadable image')
            return dict(lecturer_id=path.stem,week_monday='2026-11-02'), []
        module.scan_image=reader
        progress=[]
        with patch.dict(sys.modules,session_geometry_reader=module):
            frame,manifests,events,errors=images.scan(
                ['P2.png','broken.png','P1.png'],core,['2026-11-02'],
                progress=lambda *v:progress.append(v))
        self.assertEqual([m['lecturer_id'] for m in manifests],['P2','P1'])
        self.assertEqual(len(errors),1)
        self.assertIn('broken.png',errors[0])
        self.assertEqual([v[0] for v in progress],[0,1,2,3])
        self.assertTrue((frame.iloc[:,2:]=='UNKNOWN').all().all())

    def test_cache_reuses_bytes_but_revalidates_dates(self):
        core=data.load_core(*fixture())
        module=types.ModuleType('session_geometry_reader')
        calls=[]
        def reader(path):
            calls.append(path)
            return dict(lecturer_id='P1',week_monday='2026-11-02'), []
        module.scan_image=reader
        progress=[]
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules,session_geometry_reader=module):
            path=Path(directory)/'P1.png'
            path.write_bytes(b'first image')
            cache=Path(directory)/'cache'
            args=([path],core,['2026-11-02'])
            images.scan(*args,cache_dir=cache,progress=lambda *v:progress.append(v))
            images.scan(*args,cache_dir=cache)
            self.assertEqual(len(calls),1)
            self.assertEqual([v[0] for v in progress],[0,1])
            _,manifests,_,errors=images.scan([path],core,['2026-11-09'],cache_dir=cache)
            self.assertTrue(errors)
            self.assertFalse(manifests)
            self.assertEqual(len(calls),1)
            path.write_bytes(b'changed image')
            images.scan(*args,cache_dir=cache)
            self.assertEqual(len(calls),2)

    def scan_event(self,morning,afternoon):
        core=data.load_core(*fixture())
        meta=dict(lecturer_id='P1',week_monday='2026-11-02')
        events=[dict(date='2026-11-02',morning_busy=morning,afternoon_busy=afternoon)]
        module=types.ModuleType('session_geometry_reader')
        module.scan_image=lambda path:(meta,events)
        with patch.dict(sys.modules,session_geometry_reader=module):
            return images.scan(['P1.png'],core,['2026-11-02'])

    def test_event_near_noon_occupies_both_sessions(self):
        frame,_,_,errors=self.scan_event('1','1')
        self.assertFalse(errors)
        self.assertEqual(frame.iloc[0,2:].tolist(),['BUSY','BUSY'])
        self.assertEqual(frame.iloc[1,2:].tolist(),['UNKNOWN','UNKNOWN'])

    def test_morning_event_only_occupies_morning(self):
        frame,_,_,errors=self.scan_event('1','0')
        self.assertFalse(errors)
        self.assertEqual(frame.iloc[0,2:].tolist(),['BUSY','UNKNOWN'])

    def test_missing_position_never_infers_free(self):
        frame,_,_,errors=self.scan_event('','')
        self.assertFalse(errors)
        self.assertTrue((frame.iloc[:,2:]=='UNKNOWN').all().all())

    def test_confirm_free_only_for_scanned_lecturer_week(self):
        core=data.load_core(*fixture())
        dates=['2026-11-02','2026-11-09']
        frame=data.empty_availability(core,dates)
        frame.at[0,'2026-11-02 Sáng']='BUSY'
        manifests=[dict(lecturer_id='P1',week_monday='2026-11-02')]
        updated,count=images.confirm_free_for_scanned_weeks(frame,manifests,dates)
        self.assertEqual(count,1)
        self.assertEqual(updated.at[0,'2026-11-02 Sáng'],'BUSY')
        self.assertEqual(updated.at[0,'2026-11-02 Chiều'],'FREE')
        self.assertEqual(updated.at[0,'2026-11-09 Sáng'],'UNKNOWN')
        self.assertEqual(updated.at[1,'2026-11-02 Chiều'],'UNKNOWN')
