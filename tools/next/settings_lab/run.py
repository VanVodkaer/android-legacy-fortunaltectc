"""Cold-boot a fixed, private 12L QEMU test with the repaired provider."""
from settings_lab.package import *
from settings_lab.fix import update
from bridge_lab.start import fixed,profiles,launch,switch_apks,route_apks,appsums,session_apks
from bridge_lab.run_dev import setup
def run(mode,label,version='01'):
    session=mode=='sessions'
    check((mode in fixed or session) and re.fullmatch('[0-9]{2}',label) and re.fullmatch('[0-9]{2}',version),'workload')
    dest=r/(mode+label)
    if session:mode='alias'
    check(not dest.exists() and not dest.is_symlink(),'new run')
    folder=s/('patch'+version)
    check(read(folder/'systems.json')==fixed and shutil.disk_usage('/dev/shm').free>=2048*1024**2,'work environment')
    with tempfile.TemporaryDirectory(dir='/dev/shm') as td:
        t=Path(td)
        d=t/'abi-dual/older/trial16'
        d.mkdir(parents=True)
        f=d/'system.ext4'
        copy_base(t,stock,f,r/'disk03')
        variant,h=branches[mode]
        if variant:apply(t,f,variant,base,h)
        u=folder/(mode+'.json')
        update(t,f,h,read(u),folder/'settings.gz')
        check(sha(f)==fixed[mode],'product')
        shutil.copyfile(u,d/'trial.json')
        shutil.copyfile(stock.parent/'first.gz',d/'first.gz')
        route=mode in ('plain','alias')
        switch=mode in profiles
        if session:
            p=t/'abi-dual/merged02'
            p.mkdir()
            a=s/'test02/out/Route.apk'
            check(sha(a)==session_apks[a.name],'instrumentation')
            shutil.copyfile(a,p/a.name)
        else:setup(t,route_apks if route else switch_apks if switch else appsums,lab)
        os.environ['LAB']=str(t)
        print('Start offline',mode,label,flush=True)
        result=launch(d,r/'media03/build/out',dest,2100,multi=True,capture=True,trial=True,apps=mode=='apps',switch=switch,route=route,session=session)
        check(result==0,result)
        print('PASS',mode,label)
if __name__=='__main__':run(*sys.argv[1:])

