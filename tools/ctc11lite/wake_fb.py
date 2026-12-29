"""Send one short KEY_POWER press in the verified, already asleep TWRP only."""
from live_fb import *
import struct
def once():
    expected(image)
    bid=bootid()
    require(bid==load('fb/test-reawake.json')['id'] and s('uname -r')=='3.10.28-g5309w-r-twrp-fb','same TWRP')
    require(s("cat /sys/class/input/event0/device/name /sys/class/input/event0/device/capabilities/key").splitlines()==['qpnp_pon','140000 0 0 0'],'input')
    require(s('cat /sys/class/sec/sec_key/sec_key_pressed /sys/class/sec/sec_powerkey/sec_powerkey_pressed').split()==['0','0'],'pressed')
    require(not (F/'power.json').exists(),'single press')
    fb_report('blank02')
    z=load('panel-blank02.json')
    require(z['panel_bl']=='0' and z['on']=='panel_power_on = 0','wait for natural sleep')
    seq=b''.join(struct.pack('<iiHHi',0,0,*e) for e in [(1,116,1),(0,0,0),(1,116,0),(0,0,0)])
    assert len(seq)==64
    f=F/'shortpress.bin'
    f.write_bytes(seq)
    temp='/tmp/ctc-once-'+sha256(seq)[:16]
    require(not p.exists(temp),'fresh RAM object')
    p.raw('push',str(f),temp,timeout=10)
    require(p.sha(temp)==sha256(seq),'verified press and release')
    cmd='busybox cat '+temp
    log('fb/power.json',dict(id=bid,utc=stamp(),command='one short press while blanked'))
    s('test "$(cat /sys/class/leds/lcd-backlight/brightness)" = 0 && test "$(cat /sys/class/graphics/fb0/show_blank_event)" = "panel_power_on = 0" && '+cmd+' > /dev/input/event0')
    time.sleep(3)
    require(bid==bootid(),'changed boot')
    fb_report('powerkey')
if __name__=='__main__':once()

