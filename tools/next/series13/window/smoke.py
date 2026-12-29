"""Offline one-shot Windows/WSL window transport test. Starts only the declared virtual guest."""
from pathlib import Path
import json,time,queue,sys,os,hashlib,threading,struct
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from bridge import Reader
def run(mode,destination,cancel=False):
    out=destination.absolute()
    if out.exists() or out!=out.resolve():raise ValueError('use a new test directory')
    out.mkdir()
    start=time.monotonic()
    vm=Reader(mode)
    ready=last=useful=frames=verified=0
    events=[]
    expected=(544,960)
    try:
        while True:
            elapsed=time.monotonic()-start
            if elapsed>1650:raise TimeoutError('boot timeout')
            if vm.p.poll() is not None:raise RuntimeError('backend exited before test ended')
            try:kind,value=vm.q.get(timeout=.15)
            except queue.Empty:kind=value=None
            if kind=='E':raise RuntimeError(value)
            if kind=='S' and value.startswith('verify-'):
                verified=int(value.split('-')[1])
                if cancel and verified>=6:break
            elif kind=='S' and value!='alive':
                print(round(elapsed,2),value,flush=True)
                events.append([round(elapsed,2),value])
                if value=='interactive':ready=elapsed;vm.send('ping')
            elif kind=='S' and value=='alive':
                events.append([round(elapsed,2),'pong'])
            item=vm.screen()
            if item:
                if item[:2]!=expected:raise ValueError('invalid display')
                data=item[2]
                frames+=1
                if ready and len(data)>96000:
                    useful+=1
                    if useful==1 or elapsed-last>22:
                        last=elapsed
                        (out/('frame-%03d.png'%frames)).write_bytes(data)
            if ready and elapsed-ready>125 and useful and any(k[1]=='pong' for k in events):break
            if ready and elapsed-ready>330:raise TimeoutError('frame test')
    finally:
        vm.close()
        vm.p.wait(timeout=45)
    if vm.p.returncode!=0:raise RuntimeError('unexpected shutdown')
    if cancel and not 6<=verified<=100:raise ValueError('did not exercise cancel')
    states=[state for _,state in events]
    if not cancel and (not ready or not useful or verified!=100 or 'volume-ok' not in states or
            states.index('volume-ok')>=states.index('interactive')):raise ValueError('incomplete desktop or storage')
    summary=dict(mode=mode,cancel=cancel,elapsed=round(time.monotonic()-start,2),events=events,frames=frames,
                 desktopFrames=useful,verify=verified,rc=vm.p.returncode)
    (out/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
    print('PASS',mode,'cancel' if cancel else 'frame transfer',frames,useful)
if __name__=='__main__':run(sys.argv[1],Path(sys.argv[2]),'--cancel' in sys.argv[3:])

