"""Test virtual button routing, stage detection, and frame gating. Never opens a phone."""
from pathlib import Path
import sys,tempfile,os,struct,subprocess as sp
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from guest import Guest,host
from frame import visible
def reject(op):
    try:op()
    except (RuntimeError,ValueError):return True
    raise AssertionError('unexpectedly accepted')
def run():
    events=[]
    vm=object.__new__(Guest)
    vm.request=lambda name,**kwargs:events.append((name,kwargs))
    vm.last_power=-100
    vm.key('power');vm.key('power');vm.key('power')
    assert events==[('system_powerdown',{})]
    vm.last_power=-100
    vm.key('power')
    assert len(events)==2
    vm.key('a',True)
    assert events[-1][0]=='send-key' and [v['data'] for v in events[-1][1]['keys']]==['shift','a']
    assert reject(lambda:vm.key('quit'))
    assert reject(lambda:vm.key('power!'))
    with tempfile.TemporaryDirectory() as d:
        vm.trace=Path(d)/'console'
        def phase(raw):
            vm.trace.write_bytes(raw)
            return vm.phase()
        start=b'Linux version 5.15.194\n'
        z=b'Adding 393212k swap on /dev/block/zram0\n'
        boot=b'processing action (sys.boot_completed=1)\n'
        assert phase(start)=='kernel'
        assert reject(lambda:phase(start+boot))
        raw=start+z+boot
        assert phase(raw)=='interactive'
        raw+=b'PM: suspend entry (s2idle)\n'
        assert phase(raw)=='asleep'
        raw+=b'PM: suspend exit\n'
        assert phase(raw)=='interactive'
        assert phase(raw+b'PM: suspend entry (s2idle)\n')=='asleep'
        assert reject(lambda:phase(raw+b'Kernel panic'))
        assert reject(lambda:phase(raw+b"Service 'zygote' (pid 102) received signal 11"))
    h=b'P6\n544 960\n255\n'
    assert not visible(h+bytes(544*960*3))
    assert not visible(h+b'\xb1'*544*960*3)
    assert visible(h+(bytes((i*61)%251 for i in range(251))*6300)[:544*960*3])
    assert reject(lambda:visible(h+b'\0'*50))
    print('PASS power and status 17')
if __name__=='__main__':run()
