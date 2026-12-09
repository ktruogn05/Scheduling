from pathlib import Path
import sys
import unittest
import tempfile
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import jobs
from services import data
from test_services import fixture


class AppTests(unittest.TestCase):
    def test_calendar_selects_disjoint_dates_across_months(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(jobs,'RUNS',Path(folder)):
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=20)
            app.selectbox(key='schedule_calendar_year').set_value(2026).run()
            app.selectbox(key='schedule_calendar_month').set_value(9).run()
            app.button(key='schedule_calendar_day_2026-09-28').click().run()
            app.button(key='schedule_calendar_day_2026-09-30').click().run()
            app.button(key='schedule_calendar_next').click().run()
            app.button(key='schedule_calendar_day_2026-10-02').click().run()
            self.assertEqual(app.session_state['schedule_calendar_selected'],['2026-09-28','2026-09-30','2026-10-02'])
            app.button(key='schedule_calendar_previous').click().run()
            app.button(key='schedule_calendar_day_2026-09-30').click().run()
            self.assertEqual(app.session_state['schedule_calendar_selected'],['2026-09-28','2026-10-02'])
            app.button(key='schedule_calendar_clear').click().run()
            self.assertEqual(app.session_state['schedule_calendar_selected'],[])
            next(b for b in app.button if b.label=='Tạo đợt và kiểm tra dữ liệu').click().run()
            self.assertTrue(any('Chọn ít nhất một ngày' in e.value for e in app.error))
            self.assertFalse(app.exception)

    def test_initial_page(self):
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=20)
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.title[0].value,'Lập lịch hội đồng')
        self.assertTrue(any('Tạo đợt' in b.label for b in app.button))

    def test_original_workbooks_can_reach_solver_form(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(jobs,'RUNS',Path(folder)):
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=20)
            next(b for b in app.button if b.label=='Nạp bộ dữ liệu thử').click().run(timeout=20)
            self.assertEqual(len(app.exception),0)
            self.assertEqual(len(app.error),0)
            self.assertEqual([m.value for m in app.metric],['54','171','29','9'])
            # Start from the persisted URL to also exercise reload/resume.
            run=jobs.list_runs()[0][0]
            self.assertEqual(jobs.read_json(run/'draft.json')['core']['reviewer_source'],'automatic')
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'))
            app.query_params['run']=run.name
            app.run(timeout=20)
            app.multiselect[0].set_value(app.multiselect[0].options)
            next(c for c in app.checkbox if 'đối soát' in c.label).check()
            with patch.object(jobs,'submit') as submit:
                next(b for b in app.button if b.label=='Bắt đầu xếp lịch').click().run(timeout=20)
                self.assertEqual(len(app.exception),0)
                self.assertEqual(len(app.error),0)
                submit.assert_called_once()
                config=submit.call_args.args[1]
                self.assertEqual(config['n_days'],9)
                self.assertEqual(config['max_time'],3600)
                self.assertEqual(config['day_penalty'],10.0)
                self.assertEqual(config['days_arr'],[1,2,3,5,6,7,8,9,10])

    def test_no_solution_result_renders_empty_objective(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(jobs,'RUNS',Path(folder)):
            run=jobs.create_run('No solution')
            core=data.load_core(*fixture()); dates=['2026-11-02']
            jobs.save_json(run/'draft.json',dict(core=core,dates=dates))
            data.empty_availability(core,dates).to_csv(run/'availability.csv',index=False)
            state=jobs.read_json(run/'state.json'); state['status']='succeeded'
            jobs.save_json(run/'state.json',state)
            jobs.save_json(run/'result.json',dict(status='no_feasible_solution',objective=[],exitflag=-2))
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'))
            app.query_params['run']=run.name
            app.run(timeout=20)
            self.assertEqual(len(app.exception),0)
            self.assertTrue(any('Chưa có nghiệm' in x.value for x in app.warning))


if __name__=='__main__':
    unittest.main()
