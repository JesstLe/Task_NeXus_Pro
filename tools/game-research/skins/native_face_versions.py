"""Version-aware face packet decoding with fail-closed migration.

Only structural insert operations are established by the stored layouts. Other
opcodes remain unresolved instead of selecting a visually convenient result.
"""
from native_face_schema import hero_layout,migration_operations,decode_component


class UnverifiedMigration(ValueError):
    pass


def source_layout(version,hero=1000001):
    if version not in range(5):raise ValueError('unsupported face packet version')
    latest=hero_layout(hero)
    pending_additions={op['id'] for op in migration_operations(version,hero) if op['opcode']==1}
    return [ident for ident in latest if ident not in pending_additions]


def decode_source(numbers):
    if not isinstance(numbers,list) or len(numbers)<2 or any(type(n) is not int for n in numbers):
        raise ValueError('integer face packet required')
    hero,version=numbers[:2]
    ids=source_layout(version,hero)
    if len(numbers)!=2+len(ids)*2:raise ValueError('face packet length does not match its own version')
    parameters={str(ident):{str(side):decode_component(ident,numbers[2+index*2+side-1],version)
                           for side in (1,2)} for index,ident in enumerate(ids)}
    return {'hero_id':hero,'source_version':version,'ids':ids,'parameters':parameters,
            'parameter_value_scope':'source version before migration',
            'migration_operations':migration_operations(version,hero),
            'native_runtime_equivalence_verified':False}


def migrate_strict(numbers):
    source=decode_source(numbers)
    hero,version=numbers[:2]
    operations=migration_operations(version,hero)
    unsupported=[op for op in operations if op['opcode']!=1]
    if unsupported:
        raise UnverifiedMigration(f'Native migration behavior unresolved: {unsupported}')
    ids=source['ids']
    quantized={ident:list(numbers[2+i*2:4+i*2]) for i,ident in enumerate(ids)}
    latest=hero_layout(hero)
    for op in operations:
        assert latest[op['index']]==op['id'] and op['id'] not in quantized
        quantized[op['id']]=[op['hero_default']]*2
    assert sorted(quantized)==latest
    return [hero,4]+[value for ident in latest for value in quantized[ident]]
