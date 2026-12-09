from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import jobs


class JobTests(unittest.TestCase):
    def test_dead_controller_before_first_state_update_is_reported(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(jobs,'RUNS',Path(folder)):
            run=jobs.create_run('startup failure')
            original=jobs.read_json(run/'state.json')
            original['status']='queued'
            jobs.save_json(run/'state.json',original)
            jobs.save_json(run/'process.json',dict(pid=1073741824,process_created=0))
            self.assertEqual(jobs.state(run)['status'],'failed')
            # A read must not overwrite a concurrent worker's durable state.
            self.assertEqual(jobs.read_json(run/'state.json')['status'],'queued')
