"""Replay all rejection cases against a single immutable sparse VM fixture, one independent disk per run."""
from boot import *
from partition_vm import limited_copy
def batch(start):
    check(os.getuid()!=0 and 26<=start<=80 and shutil.disk_usage('/dev/shm').free>7600*1024**2,'preflight')
    with tempfile.TemporaryDirectory(prefix='ctc12-cases-',dir='/dev/shm') as scratch:
        fp=Path(scratch)/'cache05.ext4'
        size=4294967296
        with (D/'layout05/host05.ext4').open('rb') as f,fp.open('xb') as out:
            check(limited_copy(f,out,size)==H5,'input')
            out.truncate(size)
        fp.chmod(0o400)
        print('Cached',fp.stat().st_blocks*512,'available',shutil.disk_usage('/dev/shm').free,flush=True)
        results=[]
        init='17' if start>=40 else '15'
        cases=list(unsafe)
        if init=='17':
            cases=['owner','rights','used','changed']+[case for case in cases if case not in ('owner','rights','used','changed')]
        for i,case in enumerate(cases):
            n=str(start+i)
            main(n,init,case,fp)
            record=json.loads((W/('run'+n)/'result.json').read_text())
            check(record['passed'] and record['marker_intact'] and record['outside'] and record['restart_target']=='recovery'
                  and not record['boot'] and not record['consumed'] and record['kernel']==KCLEAN,case)
            results.append(dict(n=n,case=case,refusal=record['refusal'],seconds=record['seconds']))
        check(len(results)==13 and sha(fp)==H5,'grid')
        with (W/('matrix'+str(start)+'.json')).open('x') as f:json.dump(results,f,indent=2)
        print('Verified',len(results),'negative tests',flush=True)
if __name__=='__main__':batch(int(sys.argv[1]))
