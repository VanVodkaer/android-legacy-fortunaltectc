"""Bound an offline QEMU boot and stop once a terminal state is observed."""
import os,sys,time,selectors,subprocess as sp,re
args=sys.argv[2:]
if not args or args[0] not in ('qemu-system-arm','qemu-system-aarch64') or not ('-no-reboot' in args and args.count('-nic')==1 and args[args.index('-nic')+1]=='none'):raise SystemExit(2)
if any(x in args for x in ['-net','-netdev','-usb','-usbdevice','-incoming']):raise SystemExit(2)
end=time.monotonic()+int(sys.argv[1])
result=124
capture=os.getenv('CTC_CAPTURE')=='1'
boot_seen=False
with sp.Popen(args,stdout=sp.PIPE,stderr=sp.STDOUT,stdin=sp.DEVNULL) as p:
    stream=selectors.DefaultSelector();stream.register(p.stdout,selectors.EVENT_READ)
    buf=b''
    try:
        while time.monotonic()<end:
            if not stream.select(timeout=.25):continue
            data=os.read(p.stdout.fileno(),65536)
            if not data:break
            data=data.replace(b'\r',b'').replace(b'\0',b'')
            buf=buf[-8192:]+data
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            if (b'System halted' in buf or b'Kernel panic - not syncing' in buf or
                b'Restarting system with command' in buf or b'Power down' in buf):
                result=1;break
            # Some init versions pass the two printable characters \ and n to
            # /dev/kmsg. Require the marker at kernel line start in either case.
            if re.search(rb'(?m)^(?:<\d+>)?(?:\[\s*\d+\.\d+\]\s*)?CTC_BOOTCOMPLETE=1[ \t]*(?:\n|\\n)',buf):
                if not boot_seen: end=min(end,time.monotonic()+(1200 if os.getenv('CTC_APP_PROBE')=='1' else 600))
                boot_seen=True
                result=3 if capture else 0
                if not capture:break
            if capture and boot_seen and b'CTC_LAB_PROBE_FINISHED' in buf:
                result=0;break
    finally:
        if p.poll() is None:p.terminate()
        try:p.wait(timeout=3)
        except sp.TimeoutExpired:p.kill();p.wait()
    print('[host] end local boot, probe result',result)
sys.exit(result)

