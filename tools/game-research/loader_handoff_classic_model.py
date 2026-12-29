"""Enable only the reviewed classic cursor-push effect after Phase34.

The frozen adapter already normalizes the same R10-reverse contract:
R10 encoded source, R9 saved cursor, RDI key and RSI target. The new effect
stores the old saved-cursor address, rather than loading its pointed value.
No legacy false-arm frame repair is enabled.
"""
from stack_value_model import recognize_value,fold_value
from loader_resume_classic_model import _structure_guard,_normalize_proof

RECIPE='r10_reverse_saved_cursor_push_v1'


def recognize_cursor(graph,mode):
    if mode!='r10_reverse':
        return {'supported':False,'reason':'different_handoff_cursor_layout'}
    invalid=_structure_guard(graph)
    if invalid:return invalid
    legacy=recognize_value(graph,'saved_cursor_push_v1')
    return _normalize_proof(graph,legacy) if legacy['supported'] else legacy


def cursor_dispatch(key,word,target):
    return fold_value('saved_cursor_push_v1',key,None,word,target)


def cursor_specs():
    return {RECIPE:{'operation':'cursor','operand_bytes':0,'value_bytes':8,
        'allows_literal_repair':False,'decode':cursor_dispatch}}
