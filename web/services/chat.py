"""Read-only conversation routing with deterministic fallback."""
from . import chat_provider
from .chat_knowledge import FAQ, normalize, topic
from .chat_diagnostics import classify, failure_answer


def status_answer(context):
    if not context.get('available', True):
        return 'Chưa đọc được đầy đủ dữ liệu đợt hiện tại. Mở lại đợt từ lịch sử hoặc kiểm tra thông báo trên trang; trợ lý chưa thể xác minh trạng thái.'
    if not context.get('has_run'):
        return 'Bạn chưa mở đợt xếp lịch. ' + FAQ['start']
    status = context.get('status')
    if status == 'draft':
        unknown = context.get('unknown')
        if unknown:
            return f'Đợt đang chuẩn bị, còn **{unknown} ô UNKNOWN trong bảng đã lưu** nên chưa thể chạy. ' + FAQ['ocr']
        if unknown is None:
            return 'Chưa xác minh được số ô UNKNOWN trong bảng đã lưu. Kiểm tra tab **Kiểm tra dữ liệu** trước khi chạy.'
        return ('Đợt chưa gửi xử lý; bảng đã lưu không còn UNKNOWN. '
                'Mở **Xếp lịch**, xác minh GVHD ngoài danh sách nếu có, chọn thời gian giải/hệ số ưu tiên, '
                'tích xác nhận đã đối soát và nhấn **Bắt đầu xếp lịch**. Trợ lý chưa xác minh các sửa đổi chưa lưu hoặc checkbox đối soát.')
    if status == 'queued':
        return 'Tác vụ đang **chờ MATLAB sẵn sàng (queued)**, chưa có kết quả được công bố. Máy chỉ giải một tác vụ MATLAB cùng lúc; chưa bảo đảm thứ tự FIFO. Xem tab **Xếp lịch**.'
    if status == 'running':
        return 'Tác vụ đang **xử lý (running)**, có thể đang khởi động MATLAB hoặc giải bài toán. Chưa có kết quả được công bố. Xem **Xếp lịch → Nhật ký xử lý** để biết bước cụ thể; có thể tải lại trang mà không hủy tác vụ.'
    if status == 'failed':
        return 'Tác vụ đã **gặp lỗi (failed)**; chưa có kết quả được công bố. ' + failure_answer(context)
    if status == 'cancelled':
        return 'Tác vụ đã **hủy (cancelled)**; không công bố kết quả của tác vụ này. Dữ liệu vẫn có trong lịch sử. Tạo đợt mới khi muốn chạy lại.'
    if status == 'succeeded':
        prefix = 'Tác vụ đã xử lý thành công (succeeded). '
        solution = context.get('solution')
        if solution == 'no_feasible_solution':
            return prefix + ('**Chưa có nghiệm nguyên khả thi để xuất** (no_feasible_solution). '
                'Trạng thái này không tự động có nghĩa đã chứng minh vô nghiệm. '
                'Xem mã kết thúc và thông báo solver tại **Kết quả → Thông báo solver và thông tin kỹ thuật** '
                'để phân biệt hết thời gian với kết luận vô nghiệm; chưa thể khẳng định nguyên nhân từ trạng thái này.')
        labels = {'optimal': 'Có nghiệm tối ưu trong dung sai solver (optimal). ',
                  'feasible_not_proven_optimal': 'Có nghiệm khả thi, chưa chứng minh tối ưu (feasible_not_proven_optimal). '}
        if solution not in labels:
            return prefix + 'Chưa xác minh được trạng thái nghiệm; mở tab **Kết quả** để kiểm tra.'
        download = ('Mở **Kết quả** để xem hội đồng/sinh viên và nhấn **Tải Excel với ngày thực tế**.'
                    if context.get('download_ready') else 'Chưa tìm thấy workbook để tải; xem thông báo ở tab **Kết quả**.')
        return prefix + labels[solution] + download
    return 'Chưa xác minh được trạng thái tác vụ. Kiểm tra tab **Xếp lịch**.'


def suggestions(context):
    if not context.get('has_run'):
        return ['Tôi cần tải file nào?', 'Nhập ngày như thế nào?', 'Excel cần các cột nào?']
    if context.get('status') == 'failed':
        return ['Lỗi này xử lý thế nào?', 'Tiếp theo cần kiểm tra gì?', 'Muốn chạy lại cần làm gì?']
    if context.get('status') != 'draft':
        return ['Tác vụ đang làm gì?', 'Vì sao chưa có lịch để tải?', 'Chi phí phương án là gì?']
    return ['Vì sao còn UNKNOWN?', 'Ma trận phản biện được tạo thế nào?', 'GVHD ngoài danh sách là gì?']


def local_answer(question, context, history=()):
    q = normalize(question)
    # These are text replies only; no scheduler mutation/tool capability exists.
    if any(x in q for x in ('hay huy', 'huy giup', 'chay matlab', 'thuc thi', 'xoa file', 'bo qua quy tac', 'ignore previous', 'bo qua unknown')):
        return 'Trợ lý chỉ hướng dẫn bằng văn bản, không thực hiện thao tác thay đổi dữ liệu hoặc chạy/hủy tác vụ. Không bỏ qua đối soát UNKNOWN. ' + status_answer(context)
    key = topic(question)
    reported_error = classify(question)
    if reported_error:
        return failure_answer({'failure_code': reported_error, 'failure_source': 'nội dung bạn cung cấp'})
    if key == 'next':
        if context.get('status') == 'failed':
            return failure_answer(context)
        if context.get('error_topic') in FAQ:
            return 'Trước tiên xử lý lỗi của lần thao tác gần nhất: ' + FAQ[context['error_topic']]
        return 'Bước tiếp theo dựa trên dữ liệu đã lưu: ' + status_answer(context)
    if key == 'error' and context.get('status') == 'failed':
        return failure_answer(context)
    if key == 'objective' and context.get('available') and 'objective' in context:
        return f"Chi phí phương án hiện tại là **{context['objective']}**. " + FAQ['objective']
    if context.get('available') and context.get('has_run') and any(x in q for x in ('bao nhieu', 'so luong')) and key != 'objective':
        return (f"Đợt đang xem có **{context['lecturers']} giảng viên**, **{context['students']} sinh viên**, "
                f"**{context['councils']} hội đồng** và **{context['days']} ngày tổ chức**. "
                'Đây là số liệu đầu vào đã lưu, chưa khẳng định đã có lịch kết quả.')
    if key in ('error', None) and any(x in q for x in ('loi', 'thong bao')) and context.get('error_topic') in FAQ:
        return 'Lần thao tác gần nhất báo lỗi thuộc nhóm sau; hãy đối chiếu thông báo gốc trên giao diện. ' + FAQ[context['error_topic']]
    if key is None and q.strip(' ?. !') in ('noi ro', 'noi ro hon', 'giai thich them', 'vi sao', 'the nao'):
        for item in reversed(history):
            if item.get('role') == 'user':
                key = topic(item['content'])
                break
    if key == 'error':
        return failure_answer(context)
    if key == 'feasibility':
        return FAQ['feasibility']
    if key == 'status':
        return status_answer(context)
    if key in FAQ:
        prefix = ''
        if key == 'ocr' and context.get('unknown') is not None:
            prefix = f"Bảng đã lưu hiện có **{context['unknown']} ô UNKNOWN**. "
        if key == 'reviewers':
            prefix = {'automatic': 'Đợt này dùng ma trận phản biện **tự tạo**. ',
                      'uploaded': 'Đợt này dùng ma trận phản biện **đã tải lên**. '}.get(context.get('reviewer_source'), '')
        if context.get('locked') and key in ('ocr', 'calendar', 'reviewers', 'columns'):
            prefix += 'Dữ liệu đợt đã khóa; muốn thay đổi cần tạo đợt mới. '
        return prefix + FAQ[key]
    return ('Chế độ FAQ chưa hiểu đủ câu hỏi này. Bạn có thể hỏi về file đầu vào, UNKNOWN, GVHD, '
            'trạng thái tác vụ hoặc cách tải kết quả. Trợ lý chưa đọc chi tiết từng sinh viên/hội đồng; '
            'hãy xem bảng ở tab **Kết quả** nếu cần tra cứu cụ thể.')


def answer(question, context, history=(), use_ai=False):
    question = question.strip()
    if not question or len(question) > chat_provider.MAX_QUESTION:
        return {'content': 'Vui lòng nhập câu hỏi từ 1 đến 2.000 ký tự.', 'mode': 'FAQ', 'shared': False}
    fallback = local_answer(question, context, history)
    if use_ai and chat_provider.configured():
        try:
            content = chat_provider.complete(question, context, history)
            return {'content': content, 'mode': 'AI', 'shared': True}
        except Exception:
            # Never expose HTTP bodies, secrets, prompts or personal data in errors/logs.
            return {'content': 'AI hiện không phản hồi hoặc chưa trả lời đầy đủ; dùng hướng dẫn tại máy:\n\n'+fallback,
                    'mode': 'FAQ dự phòng', 'shared': True}
    return {'content': fallback, 'mode': 'FAQ', 'shared': False}
