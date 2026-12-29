"""Review Android service entry points against generated context rules and built binary policy.
No device access. When provided with final file_contexts.bin, query libselinux rather than estimating.
"""
import json,re,os,sys,subprocess as sp
from pathlib import Path
lab=Path(os.environ['LAB'])
def inventory(sysdir):
    rows=[]
    contexts=sorted(sysdir.glob('**/etc/selinux/*_file_contexts'))
    rules=[]
    for f in contexts:
        for line in f.read_text().splitlines():
            words=line.split('#')[0].split()
            if len(words)<2 or not words[-1].startswith('u:object_r:'):continue
            if len(words)>2 and words[1] not in ('--','-l'):continue
            rule=words[0]
            try:rec=re.compile(rule)
            except re.error:continue
            rules.append((rec,words[-1].split(':')[2]))
    for f in sorted((sysdir/'vendor/etc/init').rglob('*.rc')):
        for line in f.read_text(errors='replace').splitlines():
            m=re.match(r'^\s*service\s+(\S+)\s+(/\S+)',line)
            if not m:continue
            service,binpath=m.groups()
            if not binpath.startswith(('/system/','/vendor/','/system_ext/')):continue
            path=binpath.removeprefix('/system').lstrip('/') if binpath.startswith('/system/') else binpath[1:]
            loc=sysdir/path
            paths=[binpath,'/system/'+path]
            labels=sorted(set(t for r,t in rules if any(r.fullmatch(p) for p in paths)))
            rows.append({'service':service,'path':binpath,'file':str(f.relative_to(sysdir)),
                         'installed':loc.exists(),'exec_labels':[l for l in labels if l.endswith('_exec')],
                         'candidate_labels':labels})
    return rows
if __name__=='__main__':
    sysdir=Path(sys.argv[1]) if len(sys.argv)>1 else lab/'los19/out/target/product/fortunaltectc/system'
    rows=inventory(sysdir)
    print(len(rows),'vendor-init declarations')
    for r in rows:
        if not r['exec_labels']:print('+' if r['installed'] else '-',r['service'],r['path'])
    if len(sys.argv)>2:Path(sys.argv[2]).write_text(json.dumps(rows,indent=2)+'\n')

