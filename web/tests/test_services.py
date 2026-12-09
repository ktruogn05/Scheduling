import io
from pathlib import Path
import sys
import tempfile
import unittest

import openpyxl

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import data


def excel(rows, sheet='Sheet1'):
    book=openpyxl.Workbook(); book.active.title=sheet
    for row in rows: book.active.append(row)
    stream=io.BytesIO(); book.save(stream)
    return stream.getvalue()


def fixture():
    degree=excel([['Code','Name','Degree'],['P1','Chair',1],['P2','Reviewer',0],['P3','Secretary',0]])
    reviewer=excel([['Code','Name','K1'],['P2','Reviewer',1]])
    student=excel([['No','Code','Name','Supervisor','Reviewer']]+
                  [[i,f'S{i:03}',f'Student {i}','External','Reviewer'] for i in range(1,6)],'HTTT')
    return degree,reviewer,student


class DataTests(unittest.TestCase):
    def setUp(self):
        self.inputs=fixture(); self.core=data.load_core(*self.inputs)
        self.dates=['2026-11-02']

    def test_reordered_schedule_and_string_one(self):
        schedule=excel([['Day','','2026-11-02',None],['Code','Name','AM','PM'],
                        ['P3','Secretary','0','1'],['P1','Chair','1','0'],['P2','Reviewer','x','0']],'lịch trống')
        frame=data.load_availability(schedule,self.core,self.dates)
        self.assertEqual(frame.iloc[:,2].tolist(),['FREE','FREE','BUSY'])
        self.assertEqual(frame.iloc[:,3].tolist(),['BUSY','BUSY','FREE'])

    def test_unknown_and_unconfirmed_supervisor_block_solver(self):
        frame=data.empty_availability(self.core,self.dates)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,'GVHD'):
                data.prepare(folder,self.core,self.dates,frame,[],10,10)
            with self.assertRaisesRegex(ValueError,'UNKNOWN'):
                data.prepare(folder,self.core,self.dates,frame,['External'],10,10)

    def test_schedule_ignores_auxiliary_columns_between_sessions(self):
        schedule=excel([['Tháng 11'],
                        ['STT','Họ tên','Sáng 2','Ghi chú','Mã nhân sự','Chiều 2','Tổng',''],
                        [1,'Chair',1,'note','P1',0,1,'extra'],
                        [2,'Reviewer',0,'note','P2',1,1,'extra'],
                        [3,'Secretary',1,'note','P3',1,2,'extra'],
                        [None,None,None,'footer']], 'lịch trống')
        frame=data.load_availability(schedule,self.core,self.dates)
        self.assertEqual(frame.iloc[:,2].tolist(),['FREE','BUSY','FREE'])
        self.assertEqual(frame.iloc[:,3].tolist(),['BUSY','FREE','FREE'])

    def test_extra_schedule_day_is_selected_by_header(self):
        schedule=excel([['Tháng 11'],['Mã GV','Sáng 2','Chiều 2','Sáng 3','Chiều 3'],
                        ['P1','x',None,0,0],['P2',None,'X',1,1],['P3',None,None,1,1]],'lịch trống')
        frame=data.load_availability(schedule,self.core,self.dates)
        self.assertEqual(frame.iloc[:,2:].values.tolist(),[['FREE','BUSY'],['BUSY','FREE'],['BUSY','BUSY']])
        later=data.load_availability(schedule,self.core,['2026-11-03'])
        self.assertEqual(later.iloc[:,2:].values.tolist(),[['BUSY','BUSY'],['FREE','FREE'],['FREE','FREE']])

    def test_schedule_month_must_match_selected_dates(self):
        schedule=excel([['Tháng 9'],['Mã GV','Sáng 2','Chiều 2'],['P1','x',None]],'lịch trống')
        with self.assertRaisesRegex(ValueError,'Tháng'):
            data.load_availability(schedule,self.core,self.dates)

    def test_schedule_mismatched_session_pair_is_rejected(self):
        schedule=excel([['Tháng 11'],['Mã GV','Sáng 2','Chiều 3'],['P1',1,1]],'lịch trống')
        with self.assertRaisesRegex(ValueError,'cùng ngày'):
            data.load_availability(schedule,self.core,self.dates)

    def test_bad_degree_not_silently_zero(self):
        bad=excel([['Code','Name','Degree'],['P1','Chair',None],['P2','Reviewer',0],['P3','Secretary',0]])
        with self.assertRaisesRegex(ValueError,'Học vị'):
            data.load_core(bad,*self.inputs[1:])

    def test_degree_names_export_as_numeric_flags(self):
        for title in ['TS','Tiến sĩ','PGS.TS','GS. TS','Ph.D.','TSKH']:
            with self.subTest(title=title):
                degree=excel([['Code','Name','Degree'],['P1','Chair',title],
                              ['P2','Reviewer','Thạc sĩ'],['P3','Secretary','ThS']])
                core=data.load_core(degree,None,self.inputs[2])
                self.assertEqual([x['degree'] for x in core['lecturers']],[1,0,0])
                frame=data.empty_availability(core,self.dates); frame.iloc[:,2:]='FREE'
                with tempfile.TemporaryDirectory() as folder:
                    cfg=data.prepare(folder,core,self.dates,frame,['External'],10,10)
                    self.assertEqual([row[2] for row in data.rows(cfg['degree_file'])[1:]],[1,0,0])

    def test_unsupported_degree_is_not_inferred(self):
        for title in ['',None,'NCS','Cử nhân','unknown']:
            with self.subTest(title=title), self.assertRaises(ValueError):
                data.degree_value(title,'C2')

    def test_ambiguous_names_rejected(self):
        bad=excel([['Code','Name','Degree'],['P1','Chair',1],['P2','Reviewer',0],['P3','Re viewer',0]])
        with self.assertRaisesRegex(ValueError,'trùng'):
            data.load_core(bad,*self.inputs[1:])

    def test_date_offsets_cross_month(self):
        days=['2026-10-31','2026-11-02']
        frame=data.empty_availability(self.core,days); frame.iloc[:,2:]='FREE'
        with tempfile.TemporaryDirectory() as folder:
            config=data.prepare(folder,self.core,days,frame,['External'],10,10)
            self.assertEqual(config['days_arr'],[1,3])
            normalized=data.load_availability(config['schedule_file'],self.core,days)
            self.assertTrue((normalized.iloc[:,2:]=='FREE').all().all())

    def test_reviewer_group_capacity(self):
        bad=excel([['Code','Name','K1','K2'],['P2','Reviewer',1,1]])
        with self.assertRaisesRegex(ValueError,'5–6'):
            data.load_core(self.inputs[0],bad,self.inputs[2])

    def test_duplicate_dates(self):
        with self.assertRaises(ValueError):
            data.parse_dates('2026-11-02, 2026-11-02')

    def test_workbook_without_dimension_metadata(self):
        book=openpyxl.Workbook(write_only=True)
        sheet=book.create_sheet('Giảng viên')
        for row in [['Mã GV','Họ tên','Học vị'],['P1','Chair','TS'],
                    ['P2','Reviewer','ThS'],['P3','Secretary','ThS']]:
            sheet.append(row)
        stream=io.BytesIO(); book.save(stream)
        core=data.load_core(stream.getvalue(),None,self.inputs[2])
        self.assertEqual(core['lecturers'],self.core['lecturers'])

    def test_dimensionless_workbook_still_enforces_limits(self):
        for row_count,col_count in [(1,501),(20001,1)]:
            with self.subTest(rows=row_count,columns=col_count):
                book=openpyxl.Workbook(write_only=True)
                sheet=book.create_sheet()
                for _ in range(row_count):
                    sheet.append(['value']*col_count)
                stream=io.BytesIO(); book.save(stream)
                with self.assertRaisesRegex(ValueError,'Workbook quá lớn'):
                    data.rows(stream.getvalue())

    def test_headers_reordered_with_extra_columns_and_title_rows(self):
        degree=excel([['Danh sách cán bộ'],[],['Ngày sinh','HỌ VÀ TÊN','hoc vi','Ma nhan su','STT'],
                      ['1990-01-01','Chair','TS','P1',1],['1991-01-01','Reviewer','ThS','P2',2],
                      ['1992-01-01','Secretary','ThS','P3',3]],'Giảng viên')
        students=excel([['Danh sách bảo vệ'],[],['GVPB','Lớp','Họ và tên sinh viên','MSSV','GVHD','Ngày sinh']]+
                       [['Reviewer','A',f'Student {i}',f'S{i:03}','External','2000-01-01'] for i in range(1,6)],'Sinh viên')
        core=data.load_core(degree,None,students)
        self.assertEqual(core['lecturers'],self.core['lecturers'])
        self.assertEqual(core['students'],self.core['students'])
        self.assertEqual(core['input_columns']['Sinh viên']['header_row'],3)
        self.assertEqual(core['input_columns']['Sinh viên']['sheet'],'Sinh viên')

    def test_duplicate_semantic_columns_rejected(self):
        degree=excel([['Mã nhân sự','Mã GV','Họ tên','Học vị'],['P1','P2','Chair','TS']])
        with self.assertRaisesRegex(ValueError,'nhiều cột cùng nghĩa'):
            data.load_core(degree,None,self.inputs[2])

    def test_missing_semantic_column_does_not_use_position(self):
        students=excel([['STT','Mã SV','Họ tên','GVHD','Ngày sinh']]+
                       [[i,f'S{i}',f'Student {i}','External','Reviewer'] for i in range(5)])
        with self.assertRaisesRegex(ValueError,'thiếu cột'):
            data.load_core(self.inputs[0],None,students)

    def test_multiple_student_sheets_require_selection(self):
        book=openpyxl.load_workbook(io.BytesIO(self.inputs[2]))
        book.copy_worksheet(book.active).title='Second'
        stream=io.BytesIO(); book.save(stream)
        with self.assertRaisesRegex(ValueError,'nhiều bảng'):
            data.load_core(self.inputs[0],None,stream.getvalue())
        core=data.load_core(self.inputs[0],None,stream.getvalue(),'Second')
        self.assertEqual(len(core['students']),5)

    def test_automatic_councils_and_export(self):
        for count, expected in [(5,1),(6,1),(10,2),(11,2),(12,2),(30,5)]:
            with self.subTest(count=count):
                students=excel([['No','Code','Name','Supervisor','Reviewer']]+
                               [[i,f'S{i}',f'Student {i}','External','Reviewer'] for i in range(count)],'HTTT')
                core=data.load_core(self.inputs[0],None,students)
                self.assertEqual(core['reviewers'],['P2']*expected)
                frame=data.empty_availability(core,self.dates); frame.iloc[:,2:]='FREE'
                with tempfile.TemporaryDirectory() as folder:
                    config=data.prepare(folder,core,self.dates,frame,['External'],10,10)
                    reloaded=data.load_core(self.inputs[0],config['reviewer_file'],students)
                    self.assertEqual(reloaded['reviewers'],core['reviewers'])

    def test_automatic_councils_reject_impossible_groups(self):
        for count in [1,4,7,8,9,13,14,19]:
            with self.subTest(count=count):
                students=excel([['No','Code','Name','Supervisor','Reviewer']]+
                               [[i,f'S{i}',f'Student {i}','External','Reviewer'] for i in range(count)],'HTTT')
                with self.assertRaisesRegex(ValueError,'5–6'):
                    data.load_core(self.inputs[0],None,students)


if __name__=='__main__':
    unittest.main()
