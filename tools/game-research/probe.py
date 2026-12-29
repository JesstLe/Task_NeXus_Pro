"""只读离线核验游戏配置相关文件；不加载或执行游戏 DLL，不访问网络。
第三方依赖仅从本目录 python/ 导入。输出仅写项目 artifacts/game-research。
"""
from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import math
import collections
import struct
import sys

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent / 'python'))
import capstone
import pefile

FILES = [
    'version.txt', 'NarakaBladepoint_Data/QualitySettingsData.txt',
    'NarakaBladepoint_Data/boot.config', 'NarakaBladepoint_Data/StreamingAssets/IntelCPU.cfg',
    'GameAssembly.dll', 'GameAssembly_Super.dll', 'GameAssembly_Super_IBT.dll',
    'UnityPlayer.dll', 'UnityPlayer_LVB.dll', 'UnityPlayer_LVB_IBT.dll',
    'NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat',
    'NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat',
    'NarakaBladepoint_Data/Plugins/x86_64/GfxReflexPluginWrapper.dll',
    'NarakaBladepoint_Data/Plugins/x86_64/GfxPluginNVIDIAReflex.dll', 'sl.reflex.dll',
]
TERMS = ['reflexMode', 'enableDlssG', 'enbaleFSR3FrameInterpolation',
         'enableFSR3FrameInterpolation', 'customized-thread-max', 'input-worker-thread']


def probe(root: Path):
    result = {'tools': {'python': sys.version.split()[0],
              'capstone_distribution': importlib.metadata.version('capstone'),
              'capstone_binding': capstone.__version__, 'capstone_core': capstone.cs_version(),
              'pefile': pefile.__version__}, 'files': []}
    for relative in FILES:
        path = root / relative
        if not path.is_file():
            result['files'].append({'file': relative, 'missing': True})
            continue
        data = path.read_bytes()
        record = {'file': relative, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'term_offsets': {}}
        for term in TERMS:
            for encoding in ['ascii', 'utf-16-le']:
                offset = data.find(term.encode(encoding))
                if offset >= 0:
                    record['term_offsets'][term + ':' + encoding] = hex(offset)
        if relative.endswith('global-metadata.dat'):
            sample = data[:1048576]
            counts = collections.Counter(sample)
            record.update(header_32=data[:32].hex(), words=struct.unpack('<8I', data[:32]),
                          standard_magic_offset=data.find(bytes.fromhex('af1bb1fa')),
                          entropy_first_mb=-sum(n/len(sample)*math.log2(n/len(sample)) for n in counts.values()))
            record['known_string_offsets'] = {s: data.find(s.encode()) for s in ['Assembly-CSharp', 'mscorlib', 'UnityEngine', 'System.String']}
        if data[:2] == b'MZ':
            pe = pefile.PE(data=data, fast_load=True)
            record['sections'] = [{'name': s.Name.rstrip(b'\0').decode('ascii', 'replace'),
                 'rva': hex(s.VirtualAddress), 'raw_offset': hex(s.PointerToRawData),
                 'raw_size': s.SizeOfRawData} for s in pe.sections]
            record['entry_rva'] = hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if 'Reflex' in relative or relative == 'sl.reflex.dll':
                pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT']])
                record['exports'] = []
                for export in getattr(pe, 'DIRECTORY_ENTRY_EXPORT').symbols:
                    name = (export.name or b'').decode('ascii', 'replace')
                    if 'Reflex' in name or name == 'slGetPluginFunction':
                        record['exports'].append({'name': name, 'rva': hex(export.address), 'offset': hex(pe.get_offset_from_rva(export.address))})
                    if name == 'NvReflex_Plugin_SetSleepMode':
                        # 只解析目标函数附近少量字节，完整代码不复制到仓库。
                        disassembler = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
                        instructions = disassembler.disasm(pe.get_data(export.address, 160), pe.OPTIONAL_HEADER.ImageBase + export.address)
                        record['set_sleep_mode_excerpt'] = [f'{i.address:x}: {i.mnemonic} {i.op_str}' for i in instructions]
        if relative.endswith('QualitySettingsData.txt'):
            parsed = json.loads(data.decode('utf-8-sig'))
            record['selected_fields'] = {k: v for k, v in parsed['l22SystemQualitySetting'].items() if k in TERMS or k in ['frameRateLimit', 'vSyncCount', 'lxFsr3Mode', 'frameBoostDlssG', 'frameTargetDlssG']}
        result['files'].append(record)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_root', type=Path)
    args = parser.parse_args()
    report = probe(args.game_root.resolve(strict=True))
    destination = BASE / 'artifacts/game-research/probe.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(destination), 'files': len(report['files']), 'tools': report['tools']}, ensure_ascii=False))
