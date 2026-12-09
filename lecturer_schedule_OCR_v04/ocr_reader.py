"""OCR gợi ý cho ảnh lịch tuần dạng cột của cổng giảng viên.
Không xác nhận lịch trống hoặc giờ giảng chỉ dựa trên OCR.
"""
import re
import unicodedata
from collections import Counter
from pathlib import Path
from datetime import datetime,timedelta
import cv2, numpy as np, pytesseract
from PIL import Image

TESSERACT_EXE = Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe')
if TESSERACT_EXE.is_file():
    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)


DATE_RE=re.compile(r'(?<!\d)(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(20\d\d)(?!\d)')
CODE_RE=re.compile(r'\bPU\s*[-:]?\s*(\d{3,6})\b',re.I)
TIME_RE=re.compile(r'(?<!\d)([01]?\d|2[0-3])\s*[:.]\s*([0-5]\d)\s*[-–—~]\s*([01]?\d|2[0-3])\s*[:.]\s*([0-5]\d)')
CODE_STRICT=re.compile(r'(?<![A-Z0-9])PU\s*[-:]?\s*(\d{4,6})(?!\d)',re.I)

def clean_text(text):
    """Chỉ chuẩn hoá để đọc dễ hơn; KHÔNG thay thế văn bản OCR gốc."""
    text=unicodedata.normalize('NFC',text)
    text=''.join(c for c in text if c.isprintable())
    text=re.sub(r'[^\w\sÀ-ỹ:.,/()\-–—]', ' ', text, flags=re.UNICODE)
    return re.sub(r'\s+',' ',text).strip()

def time_candidates(crop):
    """Thử nhiều kiểu tiền xử lý; chỉ trả về giờ hợp lệ, không tự đoán."""
    if crop.size==0:return []
    big=cv2.resize(crop,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
    gray=cv2.cvtColor(big,cv2.COLOR_BGR2GRAY)
    variants=[big,cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)]
    for typ in (cv2.THRESH_BINARY,cv2.THRESH_BINARY_INV):
        _,bw=cv2.threshold(gray,0,255,typ|cv2.THRESH_OTSU)
        variants.append(cv2.cvtColor(bw,cv2.COLOR_GRAY2BGR))
    results=[]
    for v in variants:
        for psm in (6,11,7):
            text=pytesseract.image_to_string(Image.fromarray(cv2.cvtColor(v,cv2.COLOR_BGR2RGB)),config=f'--psm {psm} -l eng -c tessedit_char_whitelist=0123456789:.-–—~ ')
            for match in TIME_RE.finditer(text):
                a,b,c,d=map(int,match.groups())
                if a*60+b<c*60+d:
                    results.append((f'{a:02d}:{b:02d}',f'{c:02d}:{d:02d}'))
    return results


def ocr(img,psm=6):
    return pytesseract.image_to_string(Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB)),config=f'--psm {psm} -l eng')

def calendar_view(img):
    """Locate the weekly date row and remove surrounding browser/dashboard UI.

    Keep already-cropped screenshots unchanged. Require at least four dates
    from one week, aligned and evenly spaced, before changing the image.
    """
    h,w=img.shape[:2]
    data=pytesseract.image_to_data(
        img[:max(1,int(h*.65))],config='--psm 11 -l eng',
        output_type=pytesseract.Output.DICT)
    groups={}
    for i,text in enumerate(data['text']):
        match=DATE_RE.fullmatch(text.strip())
        if not match:continue
        try:
            d,m,y=map(int,match.groups())
            day=datetime(y,m,d).date()
        except ValueError:continue
        monday=day-timedelta(days=day.weekday())
        center=data['left'][i]+data['width'][i]/2
        top=data['top'][i]
        groups.setdefault(monday,[]).append((day.weekday(),center,top))
    candidates=[]
    for records in groups.values():
        for anchor in records:
            row=[r for r in records if abs(r[2]-anchor[2])<=max(5,h*.008)]
            if len({r[0] for r in row})<4:continue
            days=np.array([r[0] for r in row])
            centers=np.array([r[1] for r in row])
            pitch,first=np.polyfit(days,centers,1)
            if not w*.06<pitch<w*.18:continue
            if np.max(np.abs(centers-(first+pitch*days)))>pitch*.08:continue
            candidates.append((len(row),pitch,first,float(np.median([r[2] for r in row]))))
    if not candidates:return img
    _,pitch,first,date_y=max(candidates)
    left=max(0,round(first-1.2*pitch))
    right=min(w,round(first+6.5*pitch))
    # A normal calendar-only image already has its first day near 15% width.
    if left<w*.04 and right>w*.96 and date_y<h*.30:return img
    top=max(0,round(date_y-.5*pitch))
    return img[top:,left:right].copy()

def find_header(img):
    """Đọc mã cán bộ và ngày tháng; tách hàng ngày để OCR không bị nhiễu bởi thanh công cụ."""
    h,w=img.shape[:2]
    top=img[:max(65,int(h*.17))]
    big=cv2.resize(top,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
    text=ocr(big,11)
    ids=CODE_RE.findall(text)
    # Hàng ngày của giao diện nằm ngay dưới toolbar, xấp xỉ 14%-29% chiều cao.
    # OCR nhiều chế độ và toàn bộ 30% đầu ảnh để tránh mất ngày đầu tuần.
    regions=[img[:max(90,int(h*.30))],
             img[int(h*.13):max(int(h*.29),int(h*.13)+25)]]
    date_texts=[text]
    for region in regions:
        enlarged=cv2.resize(region,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC)
        for psm in (6,11):
            date_texts.append(ocr(enlarged,psm))
    dates=[]
    for raw in date_texts:
        for d,m,y in DATE_RE.findall(raw):
            try: dates.append(datetime(int(y),int(m),int(d)).date())
            except ValueError: pass
    return ('PU'+ids[0] if ids else ''), sorted(set(dates)),text

def event_regions(img):
    """Tìm các dải tiêu đề sự kiện có nền màu, không giả định màu nào là 'rảnh'."""
    h,w=img.shape[:2]
    hsv=cv2.cvtColor(img,cv2.COLOR_BGR2HSV)
    # Tiêu đề màu đậm, hoặc màu vàng/cam có độ bão hòa rõ.
    mask=cv2.inRange(hsv,np.array([0,58,70]),np.array([179,255,255]))
    mask[:int(h*.14),:]=0
    # loại những vệt nhỏ, giữ vùng ngang >= 25px.
    # Preserve the 1-2px gaps between adjacent days. Horizontal closing
    # joins their headers and can make an entire row fail the width filter.
    kernel=cv2.getStructuringElement(cv2.MORPH_RECT,(1,3))
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,kernel)
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask)
    rects=[]
    for x,y,ww,hh,area in stats[1:]:
        if ww>=min(65,w*.055) and hh>=7 and y>=h*.14 and area>=180:
            rects.append((int(x),int(y),int(ww),int(hh)))
    # Some headers touch even before morphology. Estimate one day-header
    # width from isolated blocks, then split joined runs before filtering.
    # This follows the seven-column layout also used by both scan callers.
    day_width=w*.90/7
    single_widths=[rw for _,_,rw,_ in rects if .7*day_width<=rw<=1.2*day_width]
    header_width=float(np.median(single_widths)) if single_widths else day_width
    separated=[]
    for x,y,rw,rh in rects:
        count=max(1,round(rw/header_width))
        if count>7 or not .7*header_width<=rw/count<=1.2*header_width:
            continue
        for i in range(count):
            left=x+round(i*rw/count)
            right=x+round((i+1)*rw/count)
            separated.append((left,y,right-left,rh))
    return sorted(separated,key=lambda r:(r[1],r[0]))

def scan_image(path):
    # imread on Windows can fail on the Vietnamese workspace/upload path.
    img=cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None: raise ValueError(f'Không đọc được ảnh {path}')
    img=calendar_view(img)
    h,w=img.shape[:2]
    code,dates,header=find_header(img)
    filename_codes=CODE_STRICT.findall(path.stem)
    header_codes=CODE_STRICT.findall(header)
    # Tên ảnh được người dùng đặt có thể là nguồn tham chiếu nhưng cần xác nhận.
    if filename_codes and (not code or ('PU'+filename_codes[0])!=code):
        code='PU'+filename_codes[0]
    elif header_codes:
        common=Counter(header_codes).most_common(1)[0][0]
        code='PU'+common
    # Xác định tuần từ ngày thứ Hai; OCR có thể bỏ sót các ngày, cần kiểm duyệt.
    # Bất kỳ ngày hợp lệ trong cùng tuần đều xác định được thứ Hai.
    # Nếu OCR đưa ra các tuần mâu thuẫn, không tự quyết định: để trống để kiểm duyệt.
    monday_candidates={d-timedelta(days=d.weekday()) for d in dates}
    monday=next(iter(monday_candidates)).isoformat() if len(monday_candidates)==1 else '' 
    rects=event_regions(img)
    rows=[]
    for idx,(x,y,rw,rh) in enumerate(rects):
        # Trong ảnh mẫu: vùng lịch nằm từ x~9% tới 99%, 7 cột.
        # Có thể thay đổi khi kích thước/zoom khác => chỉ là gợi ý.
        col=int(((x+rw/2)/w-.09)/(.90/7))
        weekday=col if 0<=col<=6 else -1
        # OCR trong tiêu đề sự kiện và vùng thân, vì một số ảnh chữ nhỏ.
        crop=img[max(0,y-2):min(h,y+max(55,rh+12)),max(0,x-2):min(w,x+rw+3)]
        crop=cv2.resize(crop,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC)
        # Chỉ OCR chữ số giờ. Không đọc tên học phần / phòng / lớp.
        txt=pytesseract.image_to_string(Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),
            config='--psm 6 -l eng -c tessedit_char_whitelist=0123456789:.-–—~ ')
        found=TIME_RE.search(txt)
        st=et=''
        if found:
            st=f'{int(found[1]):02d}:{int(found[2]):02d}'
            et=f'{int(found[3]):02d}:{int(found[4]):02d}'
        # Dùng crop rộng hơn và nhiều cách xử lý để tìm giờ khi OCR gốc thất bại.
        candidates=time_candidates(crop)
        if candidates:
            best,count=Counter(candidates).most_common(1)[0]
            if count>=2 or not (st and et):
                st,et=best
        date=(datetime.fromisoformat(monday)+timedelta(days=weekday)).date().isoformat() if monday and weekday>=0 else ''
        rows.append({'source_image':str(path.name),'lecturer_id':code,'week_monday':monday,
                     'date':date,'start_time':st,'end_time':et,'morning_busy':('1' if st and et and int(st[:2])*60+int(st[3:])<730 else ('0' if st and et else '')),
                     'afternoon_busy':('1' if st and et and int(et[:2])*60+int(et[3:])>730 else ('0' if st and et else '')), 
                     'x':x,'y':y,'width':rw,'height':rh,'confirmed':'0'})
    return {'source_image':path.name,'lecturer_id':code,'week_monday':monday,
            'detected_event_count':len(rows),
            'reviewed':'0','full_day_coverage':'0'},rows
