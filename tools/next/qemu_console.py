"""Run a local QEMU test until the guest halts. Legacy 3.10 virt has no poweroff device."""
import os,sys,selectors,time,subprocess as sp
if sys.argv[2] not in ['qemu-system-aarch64','qemu-system-arm']:raise ValueError('expected QEMU')
timeout=int(sys.argv[1])
end=time.monotonic()+timeout
with sp.Popen(sys.argv[2:],stdout=sp.PIPE,stderr=sp.STDOUT,stdin=sp.DEVNULL) as child:
    sel=selectors.DefaultSelector();sel.register(child.stdout,selectors.EVENT_READ)
    frame=b''
    result=None
    try:
        while time.monotonic()<end:
            if not sel.select(timeout=0.4):continue
            raw=os.read(child.stdout.fileno(),65536)
            if not raw:break
            raw=raw.replace(b'\x00',b'').replace(b'\r',b'')
            sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
            frame=(frame+raw)[-8192:]
            if b'\nRESULT PASS\n' in frame:result=0
            if b'\nRESULT FAILURE\n' in frame or b'Kernel panic' in frame:result=1
            if b'System halted.' in frame and result is not None:
                print('[host] virtual CPU halted, closing local emulator',flush=True)
                child.terminate();break
        else:
            print('[host] time limit reached',flush=True)
            result=124
    finally:
        try:rc=child.wait(timeout=2)
        except sp.TimeoutExpired:
            child.kill();child.wait();rc=1
sys.exit(result if result is not None else rc or 1)

