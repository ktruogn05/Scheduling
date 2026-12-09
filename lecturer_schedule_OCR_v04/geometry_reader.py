"""Geometry-first: colored blocks -> day column and time-axis interpolation.
OCR reads event time ranges for automatic session classification.
"""
import re
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
import cv2
import numpy as np
import pytesseract
from ocr_reader import find_header, event_regions, CODE_STRICT, ocr, TIME_RE, time_candidates, calendar_view

TICK_RE=re.compile(r'(?<!\d)([01]?\d|2[0-3])\s*[:.]\s*([0-5]\d)(?!\d)')
BOUNDARY=730

def session_flags(estimated_start):
    """Classify only by start; missing time conservatively occupies both."""
    value=str(estimated_start).strip()
    if not value:
        return '1','1'
    if not re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d',value):
        raise ValueError(f'Invalid estimated_start: {value!r}; expected HH:MM')
    hour,minute=map(int,value.split(':'))
    morning=hour*60+minute<BOUNDARY
    return ('1','0') if morning else ('0','1')


def axis_ticks(img):
    h,w=img.shape[:2]
    # Time axis is at left of weekly grid. OCR only digits and ':' from this strip.
    strip=img[:, :min(95,int(w*.095))]
    scale=4
    gray=cv2.cvtColor(strip,cv2.COLOR_BGR2GRAY)
    large=cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
    records=[]
    for psm in (6,11):
        data=pytesseract.image_to_data(large,config=f'--psm {psm} -l eng -c tessedit_char_whitelist=0123456789:',output_type=pytesseract.Output.DICT)
        for i,t in enumerate(data['text']):
            match=TICK_RE.search(t.strip())
            if not match:continue
            minutes=int(match[1])*60+int(match[2])
            y=(data['top'][i]+data['height'][i]/2)/scale
            if 0<=minutes<1440 and y>=h*.13:
                records.append((minutes,y))
    by_min={}
    for m,y in records:by_min.setdefault(m,[]).append(y)
    ticks=sorted((m,float(np.median(ys))) for m,ys in by_min.items())
    return ticks

def axis_fit(ticks):
    """Robust linear calibration; OCR sometimes puts a stray tick at wrong y."""
    if len(ticks)<2:return None
    times=np.array([m for m,y in ticks],float)
    ys=np.array([y for m,y in ticks],float)
    best=None
    for i in range(len(ticks)):
        for j in range(i+1,len(ticks)):
            dt=times[j]-times[i]
            if dt<60:continue
            slope=(ys[j]-ys[i])/dt
            if not .02<slope<2:continue
            intercept=ys[i]-slope*times[i]
            residual=np.abs(ys-(slope*times+intercept))
            inliers=residual<5
            count=int(inliers.sum())
            if count<max(3,int(len(ticks)*.65)):continue
            score=(count,-float(np.median(residual[inliers])))
            if best is None or score>best[0]:best=(score,inliers)
    if best is None:return None
    slope,intercept=np.polyfit(times[best[1]],ys[best[1]],1)
    return (float(slope),float(intercept)) if slope>0 else None

def detect(path):
    path=Path(path)
    img=cv2.imread(str(path))
    if img is None:raise ValueError(f'Cannot read {path}')
    img=calendar_view(img)
    h,w=img.shape[:2]
    code,dates,_=find_header(img)
    file_ids=CODE_STRICT.findall(path.stem)
    if file_ids:code='PU'+file_ids[0]
    mondays={d-timedelta(days=d.weekday()) for d in dates}
    monday=next(iter(mondays)).isoformat() if len(mondays)==1 else ''
    if not code:
        raise ValueError(f'Cannot identify lecturer: {path.name}; no PU code in filename or calendar header')
    if not monday:
        detail='no readable dates' if not dates else 'conflicting dates: '+', '.join(d.isoformat() for d in dates)
        raise ValueError(f'Cannot identify week: {path.name}; {detail}')
    ticks=axis_ticks(img)
    fit=axis_fit(ticks)
    rects=event_regions(img)
    events=[]
    for x,y,rw,rh in rects:
        # Geometry: calendar day columns start ~9% of width and cover ~90%.
        day=int(((x+rw/2)/w-.09)/(.90/7))
        if not 0<=day<=6:day=-1
        date=(datetime.fromisoformat(monday)+timedelta(days=day)).date().isoformat() if monday and day>=0 else ''
        # Read the full colored header, including its printed time range.
        crop=img[max(0,y-1):min(h,y+rh+2),max(0,x-1):min(w,x+rw+1)]
        text=ocr(cv2.resize(crop,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC),6)
        candidates=[]
        for match in TIME_RE.finditer(text):
            a,b,c,d=map(int,match.groups())
            if a*60+b<c*60+d:
                candidates.append((f'{a:02d}:{b:02d}',f'{c:02d}:{d:02d}'))
        if not candidates:
            candidates=time_candidates(crop)
        estimate=None
        if fit:
            slope,intercept=fit
            estimate=round((y-intercept)/slope)
            # Reject plausible-looking OCR times far from the card position
            # (for example 00:30 instead of 09:30).
            candidates=[pair for pair in candidates
                        if abs(int(pair[0][:2])*60+int(pair[0][3:])-estimate)<=60]
        low=Counter(candidates).most_common(1)[0][0][0] if candidates else ''
        if not low and estimate is not None and 0<=estimate<1440:
            low=f'{estimate//60:02d}:{estimate%60:02d}'
        morning,afternoon=session_flags(low)
        events.append(dict(source_image=path.name,lecturer_id=code,week_monday=monday,date=date,
                           morning_busy=morning,afternoon_busy=afternoon,estimated_start=low))
    info=dict(source_image=path.name,lecturer_id=code,week_monday=monday,
              detected_event_count=len(events))
    return info,events,ticks
