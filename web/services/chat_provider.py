"""Optional server-side OpenAI Responses adapter. No tools, retries or logging."""
import json
import os
from urllib.request import Request, urlopen

from .chat_knowledge import FAQ, SYSTEM_PROMPT

MAX_QUESTION = 2000
MAX_ANSWER = 6000
MAX_HISTORY = 20  # messages, ten exchanges
MAX_AI_HISTORY_CHARS = 8000
TIMEOUT_SECONDS = 20
MAX_OUTPUT_TOKENS = 1000
MAX_AI_CALLS = 30  # per browser session, including failed calls


def configured():
    return (os.environ.get('CHAT_AI_ENABLED', '').lower() == 'true'
            and bool(os.environ.get('OPENAI_API_KEY', '').strip())
            and bool(os.environ.get('CHAT_AI_MODEL', '').strip()))


def complete(question, context, history):
    if not configured():
        raise ValueError('AI chưa được cấu hình.')
    messages = []
    budget = MAX_AI_HISTORY_CHARS
    # Only exchanges explicitly shared by the user may leave this machine.
    for item in reversed(history[-MAX_HISTORY:]):
        if not item.get('shared') or item.get('role') not in ('user', 'assistant'):
            continue
        content = str(item['content'])[:MAX_ANSWER]
        if len(content) > budget:
            break
        messages.append({'role': item['role'], 'content': content})
        budget -= len(content)
    messages.reverse()
    # Context contains aggregates only. History never overrides this fresh snapshot.
    messages.append({'role': 'user', 'content': json.dumps(
        {'current_context': context, 'question': question[:MAX_QUESTION]}, ensure_ascii=False)})
    payload = {'model': os.environ['CHAT_AI_MODEL'].strip(), 'store': False,
               'instructions': SYSTEM_PROMPT + '\nFAQ đã kiểm chứng:\n' + json.dumps(FAQ, ensure_ascii=False),
               'input': messages, 'max_output_tokens': MAX_OUTPUT_TOKENS}
    request = Request('https://api.openai.com/v1/responses',
                      data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                      headers={'Authorization': 'Bearer '+os.environ['OPENAI_API_KEY'].strip(),
                               'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read(131073)
    if len(raw) > 131072:
        raise ValueError('Phản hồi quá dài.')
    value = json.loads(raw)
    if value.get('status') != 'completed':
        raise ValueError('Phản hồi chưa hoàn tất.')
    parts = [part['text'] for item in value.get('output', []) if item.get('type') == 'message'
             and item.get('role') == 'assistant' for part in item.get('content', [])
             if part.get('type') == 'output_text' and isinstance(part.get('text'), str)]
    answer = '\n'.join(parts).strip()
    if not answer:
        raise ValueError('Phản hồi trống.')
    return answer[:MAX_ANSWER]
