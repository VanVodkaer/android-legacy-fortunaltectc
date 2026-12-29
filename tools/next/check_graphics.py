"""Check concrete effective policy for each build, including aliased public types."""
import subprocess as sp
def check_graphics(analyzer,policy,virtual):
    def query(domain,perm):
        p=sp.run([analyzer,policy,'neverallow','-n','neverallow %s self:process %s;'%(domain,perm)],
                 text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
        why='violated by allow %s %s:process { %s }'%(domain,domain,perm)
        if p.returncode==0 and not p.stdout.strip():return False
        if p.returncode!=0 and why in p.stdout:return True
        raise RuntimeError(('policy query',domain,perm,p.stdout[:210]))
    if not query('surfaceflinger','setsockcreate'):raise RuntimeError('positive policy control')
    result={d:query(d,'execmem') for d in ('surfaceflinger','system_server','bootanim')}
    if any(v!=virtual for v in result.values()):raise RuntimeError(('unexpected renderer policy',virtual,result))
    return result

