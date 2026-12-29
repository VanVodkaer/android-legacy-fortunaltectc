"""Summarize the filtered boot smoke-test log. No device operations."""
import collections,re,sys
from check_phone import ROOT

def report(run):
    assert re.fullmatch('[a-z]{1,5}',run)
    def lines(tag,ext):
        f=ROOT/"logs"/("ctc-"+tag+"-"+run+"."+ext)
        return f.read_text(errors="replace").splitlines() if f.exists() else []
    early=lines("early","log")
    prior=lines("prior","log")
    stage=lines("stage","txt")
    print(run,len(early),"early",len(prior),"prior",len(stage),"probe stage")
    print("\n".join(x[:162] for x in early if re.search(r"^PROBE (timerfd|anon_name|cap_ambient)|CTC camera.*(succeed|fail)|Received sys.powerctl|CTC-DIAG (completed|trial deadline|check finished|second entry)",x))[-1080:])
    print("\n".join([x[:230] for x in early if "CTC-DIAG processes" in x][-3:]))
    bad=collections.Counter()
    for x in early:
        m=re.search(r"Service '([^']+)' .*?(?:received signal (\d+)|exited with status ([1-9]\d*))",x)
        if m:bad[(m[1],"sig"+m[2] if m[2] else "exit"+m[3])]+=1
    print("services",bad.most_common(11))
    fault=collections.Counter()
    warn=collections.Counter()
    for x in stage:
        x=re.sub(r"\(\s*\d+\)",r"()",x)
        x=re.sub(r"\b\d{3,6}\b",r"N",x)
        if re.search("grep:",x) or re.search(r'Fatal signal .*? in tid',x):continue
        if re.search(r"Abort message|[Cc]aused by|FATAL EXCEPTION|RuntimeException|OutOfMemory|ERROR IN SYSTEM|JNI DETECTED|failed to boot",x,re.I):
            fault[x[:174]]+=1
        elif re.search(r"minijail|seccomp|getmultiline|failed to start|CANNOT LINK|E/SurfaceFlinger|E/Zygote|ANR in|watchdog|TimeoutException",x,re.I) and " pc " not in x:
            warn[x[:155]]+=1
    print("grep EINVAL",sum("grep:" in x for x in stage))
    for c in (fault,warn):
        for x,n in c.most_common(8): print(n,x)
    if prior: print("prior:",prior[0][:95])
    info=lines("probe","txt")
    if info:print("\n".join(x[:140] for x in info if re.search("boot_completed|bootanim|cam|mCurrentFocus|screencap|Physical|zygote|ro.build.version.sdk",x))[:650])

if __name__=="__main__":report(sys.argv[1])
