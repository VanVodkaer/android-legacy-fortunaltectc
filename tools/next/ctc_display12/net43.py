# SPDX-License-Identifier: Apache-2.0
"""Create a read-only build overlay for the Rev11 3.10 IPv4 Wi-Fi route quirk."""
from pathlib import Path
import sys,hashlib
SRC='system/netd/server/RouteController.cpp'
OLD='668a04251359cf2e483359e8776e0aa816e0cc21b532322872e36a0bb08aacc4'
def require(ok,name):
    if not ok:raise ValueError(name)
def generate(top,out):
    require(top.resolve()==top and out.resolve()==out and out!=top and top not in out.parents,'build view')
    code=(top/SRC).read_bytes()
    require(hashlib.sha256(code).hexdigest()==OLD,'RouteController 19.1')
    code=code.decode('utf-8')
    begin=code.index('int modifyIpRoute(')
    end=code.index('// An iptables rule to mark incoming packets',begin)
    orig=code[begin:end]
    anchor='    int ret = sendNetlinkRequest(action, flags, iov, ARRAY_SIZE(iov), nullptr);\n'
    require(orig.count(anchor)==1 and orig.count('uint32_t ifindex;')==1,'edit site')
    retry="""    if (ctc_wifi::candidate(ret, action, route, table,
                            RouteController::ROUTE_TABLE_OFFSET_FROM_INDEX,
                            interface, ifindex, nexthop) &&
        ctc_wifi::directlyConnected(interface, ifindex, rawNexthop)) {
        route.rtm_flags |= RTNH_F_ONLINK;
        ret = sendNetlinkRequest(action, flags, iov, ARRAY_SIZE(iov), nullptr);
        if (!ret) ALOGI("Rev11 Wi-Fi: installed directly connected IPv4 gateway in interface table");
    }
"""
    fixed=orig.replace(anchor,anchor+retry).replace('uint32_t ifindex;','uint32_t ifindex = 0;')
    code=code[:begin]+fixed+code[end:]
    inc='#include "RouteController.h"'
    require(code.count(inc)==1,'include')
    code=code.replace(inc,inc+'\n#include "CtcWifiRoute.h"')
    dst=out/SRC
    dst.parent.mkdir(parents=True,exist_ok=True)
    require(dst.parent.resolve()==dst.parent,'private tree')
    with dst.open('x') as f:f.write(code)
    with dst.with_name('CtcWifiRoute.h').open('xb') as f:f.write(Path(__file__).with_name('CtcWifiRoute.h').read_bytes())
    print('netd route source',hashlib.sha256(code.encode()).hexdigest())
if __name__=='__main__':generate(*map(Path,sys.argv[1:]))
