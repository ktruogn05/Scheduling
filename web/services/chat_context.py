"""Read aggregate facts only from the selected run. UUIDs are not authorization."""
from datetime import date
import math
from pathlib import Path
import re

import pandas as pd

from . import jobs
from .chat_diagnostics import read_failure, failure_answer

STATUSES = {'draft', 'queued', 'running', 'succeeded', 'failed', 'cancelled'}
SOLUTIONS = {'optimal', 'feasible_not_proven_optimal', 'no_feasible_solution'}


def build_context(run=None, error=None):
    context = {'has_run': False, 'available': True, 'status': None, 'solution': None,
               'unknown': None, 'error_topic': error}
    if run is None:
        return context
    path = Path(run).resolve()
    if not re.fullmatch('[a-f0-9]{32}', path.name) or path.parent != jobs.RUNS.resolve():
        return {**context, 'available': False}
    context['has_run'] = True
    try:
        state = jobs.state(path)
        if state.get('status') == 'failed':
            context.update(read_failure(path, state))
            context['failure_guidance'] = failure_answer(context)
        payload = jobs.read_json(path/'draft.json')
        core = payload['core']
        context.update(status=state['status'] if state['status'] in STATUSES else None,
                       lecturers=len(core['lecturers']), students=len(core['students']),
                       councils=len(core['reviewers']),
                       external_supervisors=len(core.get('external_supervisors', [])),
                       days=len(payload['dates']),
                       dates=[date.fromisoformat(d).isoformat() for d in payload['dates'][:60]])
        source = core.get('reviewer_source')
        context['reviewer_source'] = source if source in ('automatic', 'uploaded') else None
        frame = pd.read_csv(path/'availability.csv', dtype=str, keep_default_na=False)
        context['unknown'] = int((frame.iloc[:, 2:] == 'UNKNOWN').sum().sum())
        context['locked'] = context['status'] != 'draft'
        if context['status'] == 'succeeded':
            result = jobs.read_json(path/'result.json')
            context['solution'] = result.get('status') if result.get('status') in SOLUTIONS else None
            for key in ('exitflag', 'objective', 'total_elapsed_seconds'):
                value = result.get(key)
                if type(value) in (int, float) and math.isfinite(value):
                    context[key] = value
            context['download_ready'] = (context['solution'] in ('optimal', 'feasible_not_proven_optimal')
                                          and (path/'output'/'KetQua_LienKet.xlsx').is_file())
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        context['available'] = False
    return context
