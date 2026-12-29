"""Replay AOSP 12L second-stage init in a fresh build directory. Only the trial image is time limited."""
from first import *
reference='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc'
def timed(source,seconds):
    check(seconds in (90,480,600,720),'window')
    # A self-contained experimental init. A bounded session, even when USB is gone.
    # The existing main loop always dispatches shutdown and flushes services in the normal order.
    first='''    setpriority(PRIO_PROCESS, 0, 0);
    while (true) {
        // By default, sleep until something happens.'''
    source=edit(source,first,'''    setpriority(PRIO_PROCESS, 0, 0);
    SetFatalRebootTarget(std::string("recovery"));
    const auto ctc_deadline = boot_clock::now() + std::chrono::seconds(%d);
    bool ctc_requested = false;
    LOG(INFO) << "CTC_SESSION return window %d";
    while (true) {
        if (!ctc_requested && !IsShuttingDown() && boot_clock::now() >= ctc_deadline) {
            ctc_requested = true;
            LOG(INFO) << "CTC_SESSION requesting recovery through Android shutdown";
            trigger_shutdown("reboot,recovery");
        }
        // By default, sleep until something happens.'''%(seconds,seconds))
    return edit(source,'        auto pending_functions = epoll.Wait(epoll_timeout);','''        if (!ctc_requested && !IsShuttingDown()) {
            auto remaining = std::chrono::ceil<std::chrono::milliseconds>(ctc_deadline - boot_clock::now());
            if (remaining < 0ms) remaining = 0ms;
            if (!epoll_timeout || remaining < *epoll_timeout) epoll_timeout = remaining;
        }
        auto pending_functions = epoll.Wait(epoll_timeout);''')
def dispatch(s):
    # No public powerctl command or property for this. Only PID 1's local timeout
    # can select the kernel restart reason directly on the isolated, no-misc disk.
    s=edit(s,'namespace init {','namespace init {\nvoid HandleCtcSessionTimeout();')
    return edit(s,'            HandlePowerctlMessage(*shutdown_command);','''            if (ctc_requested && *shutdown_command == "reboot,recovery") {
                HandleCtcSessionTimeout();
            } else {
                HandlePowerctlMessage(*shutdown_command);
            }''')
def session_shutdown(s):
    s=edit(s,'void HandlePowerctlMessage(const std::string& command) {',
           'static void HandlePowerctlMessageImpl(const std::string& command, bool local_return) {')
    s=edit(s,'            } else if (reboot_target == "recovery") {','''            } else if (local_return && command == "reboot,recovery") {
                // Our disposable trial disk deliberately has no bootloader message partition.
                // Preserve the kernel recovery target and use Android's normal shutdown queue.
                LOG(INFO) << "CTC_SESSION isolated recovery target, no BCB";
            } else if (reboot_target == "recovery") {''')
    return edit(s,'bool IsShuttingDown() {','''void HandlePowerctlMessage(const std::string& command) {
    HandlePowerctlMessageImpl(command, false);
}

void HandleCtcSessionTimeout();
void HandleCtcSessionTimeout() {
    HandlePowerctlMessageImpl("reboot,recovery", true);
}

bool IsShuttingDown() {''')
def make(n,seconds,route='stock'):
    check(route=='stock' or (route=='isolated' and seconds>0),'return route')
    check(re.fullmatch(r'\d{2}',n) and seconds in (0,90,480,600,720),'build options')
    target=W/('second'+n)
    target.mkdir()
    recipe=W/'recipe2.txt'
    check(sha(recipe)=='43c56429108a6bb1a9209d98713a792633e06316986ff1b5c34ad3d26b0ca9be','second stage recipe')
    cc,ar,ld,strip=[shlex.split(line) for line in recipe.read_text().splitlines()]
    check(cc[0]=='PWD=/proc/self/cwd' and cc[1]==ld[0] and cc[-6:-4]==['-MD','-MF'] and
          cc[-3]=='-o' and ar[5:7]==['crsPD','-format=gnu'] and ar[-1].startswith('@') and ld[2].startswith('@')
          and ld[4]==ar[7] and ld[44]=='-o' and strip[5::2]==['-i','-o','-d'],'recipe shape')
    main=sd/cc[-1]
    obj=sd/cc[-2]
    rsp=sd/ar[-1][1:]
    linkrsp=sd/ld[2][1:]
    check(main==src/'init.cpp' and sha(main)=='23aea79a65adf1d38f1977741de5a200fafb27f1242ab38fbbd8d36439817561','main loop')
    check(sha(rsp)=='a77fd1a464a9e20db08d1fee0fabaf44fd7b9c90e2ce0b3d12ede823e68ffccc' and
          sha(linkrsp)=='397d8338b89c63629589d3d61cd53e4f17bd2c903c985b719f9adbb48762b39c','response files')
    check(sha(sd/strip[8])==reference and sha(env('P12')/'system/bin/init')==reference,'original')
    ccfile=cc[-1];include=[]
    if seconds:
        original=main.read_text()
        s=timed(original,seconds)
        if route=='isolated':s=dispatch(s)
        ccfile=target/'init.cpp'
        ccfile.write_text(s)
        (target/'trial.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),
                  'a/system/core/init/init.cpp','b/system/core/init/init.cpp')))
        include=['-iquote','system/core/init']
    out=target/'init.o'
    run(target,cc[1],*cc[2:-6],*include,'-MD','-MF',target/'init.o.d','-o',out,ccfile,more={'PWD':'/proc/self/cwd'})
    if not seconds:check(sha(obj)==sha(out),'compiler changed')
    r=target/'libinit.a.rsp'
    response=edit(rsp.read_text(),cc[-2],str(out))
    if route=='isolated':
        rf=W/'reboot-command.txt'
        check(sha(rf)=='d19831035b3fa0b2d4eb71292124269ab55a76fcdea014f09507378c66b83889','reboot recipe')
        rb=shlex.split(rf.read_text())
        rc=sd/rb[-1]
        check(rc==src/'reboot.cpp' and sha(rc)=='b9fd777bb6213a366d574b060a1d1ba70c1a2467311b3fd28eb0666b587380fa'
              and rb[:2]==cc[:2] and rb[-6:-4]==['-MD','-MF'] and rb[-3]=='-o','reboot source')
        original=rc.read_text()
        code=session_shutdown(original)
        (target/'reboot.cpp').write_text(code)
        with (target/'trial.patch').open('a') as f:
            f.writelines(difflib.unified_diff(original.splitlines(True),code.splitlines(True),
                        'a/system/core/init/reboot.cpp','b/system/core/init/reboot.cpp'))
        run(target,rb[1],*rb[2:-6],*include,'-MD','-MF',target/'reboot.o.d','-o',target/'reboot.o',
            target/'reboot.cpp',more={'PWD':'/proc/self/cwd'})
        response=edit(response,rb[-2],str(target/'reboot.o'))
    r.write_text(response)
    lib=target/'libinit.a'
    run(target,*ar[4:7],lib,'@'+str(r))
    oldld=sd/ld[45]
    ld[4]=lib
    ld[45]=target/'linked'
    run(target,*ld)
    strip[6]=ld[45]
    strip[8]=target/'init'
    strip[10]=target/'init.d'
    run(target,*strip[3:],more=dict(s.split('=',1) for s in strip[:3]))
    final=strip[8]
    data=sp.check_output(['readelf','-lW',final],text=True)
    check('/system/bin/bootstrap/linker]' in data and 'GNU_RELRO' in data and 'GNU_STACK' in data and ' RWE ' not in data,'ELF properties')
    def needed(f):return [s.split('[',1)[-1] for s in sp.check_output(['readelf','-dW',f],text=True).splitlines() if 'NEEDED' in s]
    check(needed(final)==needed(oldld),'linkage')
    rec=dict(sha256=sha(final),size=final.stat().st_size,object=sha(out),linked=sha(ld[45]),window=seconds,
             deps=len(needed(final)),baseline=reference,source=sha(main))
    if route=='isolated':rec.update(shutdown=sha(target/'reboot.o'),route=route,patch=sha(target/'trial.patch'))
    with (target/'check.json').open('x') as f:json.dump(rec,f,indent=2,sort_keys=True)
    print(n,rec['size'],rec['sha256'],rec['deps'])
    if not seconds:check(rec['sha256']==reference,'baseline mismatch')
if __name__=='__main__':make(sys.argv[1],int(sys.argv[2]),*sys.argv[3:])

