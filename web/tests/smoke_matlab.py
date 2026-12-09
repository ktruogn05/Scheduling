"""Explicit integration smoke test; starts a real MATLAB job, never rewrites inputs."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import data,jobs
from test_services import fixture


def create(kind):
    dates=['2026-11-02']
    if kind=='original':
        root=Path(__file__).resolve().parents[2]
        core=data.load_core(root/'Danh sách học vị giảng viên.xlsx',root/'Ma trận phản biện hội đồng.xlsx',
                            root/'Danh sách quan hệ giảng viên sinh viên.xlsx')
        dates=[f'2026-09-{d:02d}' for d in [3,4,5,7,8,9,10,11,12]]
        frame=data.load_availability(root/'Danh sách lịch trống của giảng viên.xlsx',core,dates)
    else:
        degree,reviewer,student=fixture()
        core=data.load_core(degree,None if kind=='automatic' else reviewer,student)
        frame=data.empty_availability(core,dates)
        frame.iloc[:,2:]='FREE' if kind in ('tiny','automatic') else 'BUSY'
    run=jobs.create_run('Integration test: '+kind)
    jobs.save_json(run/'draft.json',dict(core=core,dates=dates))
    frame.to_csv(run/'availability.csv',index=False,encoding='utf-8-sig')
    config=data.prepare(run,core,dates,frame,core['external_supervisors'],60 if kind=='original' else 15,10)
    jobs.submit(run,config,dates)
    return run


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('kind',choices=['tiny','automatic','infeasible','original','all'])
    kind=parser.parse_args().kind
    for item in (['tiny','infeasible','original'] if kind=='all' else [kind]):
        print(item,create(item).name)
