"""Extract just CPU method and section offsets from our pinned GPL R9 ARM64 build.
Optional reproducibility step on Linux. Reads the project's vmlinux, never a phone or vendor firmware.
"""
import sys, json, hashlib, subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent
META=HERE.parent/'Native64-12L-Core/Kernel/board-build.json'
SYMBOLS='_text _end __bss_start __cpu_method_of_table __cpu_method_of_table_end msm_cortex_a_ops msm_cpu_init msm_cpu_prepare msm_cpu_boot msm_cpu_postboot msm_wfi_cpu_die msm_pm_collapse secondary_holding_pen scm_set_boot_addr'.split()
def main():
    src=Path.home()/'g5309w/lab/abi-dual/bridge/board02/build/out/vmlinux'
    if not src.is_file() or src.is_symlink():raise ValueError('Expected local project build')
    with src.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    if digest!=json.loads(META.read_bytes())['build']['vmlinux']:raise ValueError('wrong board')
    result={}
    for row in subprocess.check_output(['/usr/bin/nm','-n',src],text=True).splitlines():
        fields=row.split()
        if len(fields)!=3 or fields[2] not in SYMBOLS:continue
        addr,kind,key=fields
        if key in result or kind not in 'ADTdta':raise ValueError(key)
        result[key]=int(addr,16)
    if set(result)!=set(SYMBOLS):raise ValueError('missing symbols')
    report={'elf':digest,'text':hex(result['_text']),
            'offsets':{key:v-result['_text'] for key,v in result.items()}}
    print(json.dumps(report,indent=2,sort_keys=True))
if __name__=='__main__':main()
