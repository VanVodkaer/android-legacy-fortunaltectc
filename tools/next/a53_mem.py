"""Keep Android 12L pressure monitors within the documented Linux 6.18 API."""
from pathlib import Path
import re
def memory_files(root):
    k='system/memory/lmkd/lmkd.cpp'
    tx=(root/k).read_text()
    # epoll_wait() takes the output array capacity. Dynamic event counts
    # must not make this zero during pidfd, socket or PSI reconfiguration.
    assert 'struct epoll_event events[MAX_EPOLL_EVENTS];' in tx
    assert tx.count('epoll_wait(epollfd, events, maxevents,')==3
    tx=tx.replace('epoll_wait(epollfd, events, maxevents,','epoll_wait(epollfd, events, MAX_EPOLL_EVENTS,')
    tx,count=re.subn(r'(?m)^ *maxevents(?:\+\+|--);\n','',tx)
    assert count==10
    tx=tx.replace('static int maxevents;','// CTC virt: pass the actual events[] capacity, independent of transient fd counts.')
    assert 'maxevents' not in tx
    # 6.18 requires unprivileged PSI windows in multiples of 2s.
    # Keep percentages and the separate polling interval unchanged.
    orig='psi_thresholds[level].threshold_ms * US_PER_MS,\n        PSI_WINDOW_SIZE_MS * US_PER_MS);'
    assert tx.count(orig)==1
    tx=tx.replace(orig,'psi_thresholds[level].threshold_ms * 2 * US_PER_MS,\n        2 * PSI_WINDOW_SIZE_MS * US_PER_MS);')
    yield Path(k),tx
    j='frameworks/base/services/core/jni/com_android_server_am_LowMemDetector.cpp'
    tx=(root/j).read_text()
    for k,v in [('LOW_STALL',15000),('MEDIUM_STALL',30000),('HIGH_STALL',50000),('WINDOW_SIZE',1000000)]:
        a=f'PSI_{k}_US = {v};'
        assert tx.count(a)==1,k
        tx=tx.replace(a,f'PSI_{k}_US = {2*v};')
    yield Path(j),tx
    j='system/core/libprocessgroup/task_profiles.cpp'
    tx=(root/j).read_text()
    old='PLOG(ERROR) << "AddTidToCgroup failed to write'
    assert tx.count(old)==1
    tx=tx.replace(old,'PLOG(ERROR) << "Controller " << controller_name << ": AddTidToCgroup failed to write')
    yield Path(j),tx

