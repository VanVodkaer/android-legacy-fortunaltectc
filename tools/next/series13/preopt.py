"""Use Android 13 host ART tools to compile the signed guest apps, leaving all APKs intact."""
import os,json,sys,shutil,subprocess as sp,re,resource,hashlib
from pathlib import Path
from policy import work,get,ok,sha
from boot_slices import root,stage,read
vendor=work/'vendor16'
targ=dict(Panel=33,Probe32=32,Probe64=32,Image32=32,Image64=32,Weichi64=32,Fcitx5=36)
def run(args,env,log):
    r=sp.run(list(map(str,args)),capture_output=True,env=env,timeout=180)
    log.write_bytes(r.stdout+r.stderr)
    ok(not r.returncode,log.name)
    return r.stdout.decode(errors='replace')
def build(n,mode):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    ok(re.fullmatch('[0-9]{2}',n) and mode in ('verify','speed','speed-profile'),'version')
    dex=root/'bin/dex2oat64'
    dump=root/'bin/oatdump'
    disk=vendor/'vendor.ext4'
    ok(sha(dex)=='9653cd7a7d5b2f20aea392c2072dbead0d6c44fada386e2ad5eaa0f92697d2fa','compiler')
    ok(sha(dump)=='655809215b03f882a95f4a7cdad1cf99b6b0231c52e743d913faf59055c9e65a','oatdump')
    ok(sha(disk)=='51314419c1d335b7862f91bcb3574da7940e2e472e0c7dcea0522b2cdf83eece','baseline')
    inputs=json.loads((stage/'inputs.json').read_text())
    for k,(size,digest) in inputs.items():ok(sha(stage/k[1:])==digest,k)
    apps=json.loads((vendor/'apps.json').read_text())['apps']
    ok(set(apps)==set(targ) and len(inputs)==105,'apps and boot inputs')
    cp,_=read()
    out=root/('build'+n)
    out.mkdir()
    env=dict(PATH='/usr/bin:/bin',HOME=str(out),LANG='C.UTF-8',ANDROID_ROOT=str(stage/'system'),ANDROID_DATA=str(out),
             ANDROID_ART_ROOT=str(stage/'apex/com.android.art'),ANDROID_I18N_ROOT=str(stage/'apex/com.android.i18n'))
    report={}
    for name,target in targ.items():
        loc=f'/vendor/app/{name}/{name}.apk'
        p=stage/loc[1:]
        p.parent.mkdir(exist_ok=True,parents=True)
        if not p.exists():p.write_bytes(get(disk,loc[len('/vendor'):]))
        ok(sha(p)==apps[name]['sha256'],name)
        abi='arm' if apps[name]['abi']==32 else 'arm64'
        dest=out/name/'oat'/abi
        dest.mkdir(parents=True)
        odex=dest/(name+'.odex')
        vdex=dest/(name+'.vdex')
        clc='PCL[]{}'
        if name=='Fcitx5':
            clc='PCL[]{PCL[/system_ext/framework/androidx.window.extensions.jar]#PCL[/system_ext/framework/androidx.window.sidecar.jar]}'
        hostcl=clc.replace('/system_ext/',str(stage)+'/system_ext/')
        f=mode if name!='Fcitx5' else 'verify'
        args=[dex,'-j1','--runtime-arg','-Xms16m','--runtime-arg','-Xmx256m',
              '--runtime-arg','-Xbootclasspath:'+':'.join(str(stage)+k for k in cp),
              '--runtime-arg','-Xbootclasspath-locations:'+':'.join(cp),
              '--boot-image='+':'.join(str(stage)+'/system/framework/'+k for k in ('boot.art','boot-framework.art')),
              '--android-root='+str(stage/'system'),'--dex-file='+str(p),'--dex-location='+loc,
              '--oat-file='+str(odex),'--oat-location='+str('/vendor/app/'+str(odex.relative_to(out))),
              '--instruction-set='+abi,'--instruction-set-variant=cortex-a53','--compiler-filter='+f,'--class-loader-context='+hostcl,'--stored-class-loader-context='+clc,
              '--avoid-storing-invocation','--no-generate-debug-info','--force-determinism','--copy-dex-files=true',
              '--runtime-arg','-Xtarget-sdk-version:'+str(target),'--runtime-arg','-Xhidden-api-policy:enabled',
              '--compilation-reason=prebuilt','--compact-dex-level=none','--resolve-startup-const-strings=true','--generate-mini-debug-info']
        log=out/(name+'.compile')
        run(args,env,log)
        warnings=[r for r in log.read_text().splitlines() if re.match(r'dex2oat64 [WEF] ',r)]
        # SDK 33 denies the four API 34 BackEvent accessors referenced by AndroidX.
        # The hidden API policy is enabled. Any other diagnostic fails the build.
        blocked=[]
        if warnings:
            ok(name=='Fcitx5','unexpected diagnostic '+name)
            for row in warnings:
                m=re.fullmatch(r'dex2oat64 W .*hidden_api\.cc:[0-9]+\] Accessing hidden method Landroid/window/BackEvent;->(getTouchX\(\)F|getTouchY\(\)F|getProgress\(\)F|getSwipeEdge\(\)I) \(blocked, linking, denied\)',row)
                ok(m is not None,'unexpected '+name+' diagnostic')
                blocked.append(m[1])
            ok(len(blocked)==len(set(blocked))==4,'BackEvent count')
        header=run([dump,'--oat-file='+str(odex),'--dex-file='+str(p),'--header-only'],env,out/(name+'.header'))
        kv=dict(re.findall(r'^([a-z-]+) = (.*)$',header,re.M))
        ok(kv['compiler-filter']==f and kv['compilation-reason']=='prebuilt' and kv['bootclasspath']==':'.join(cp),'metadata '+name)
        ok(kv['bootclasspath-checksums'].startswith('i;5/') and ':i;7/' in kv['bootclasspath-checksums'],name)
        ok(kv['classpath'].startswith('PCL[]') and (name!='Fcitx5' or 'androidx.window.sidecar.jar' in kv['classpath']),name)
        info={}
        for k in (odex,vdex):
            b=k.read_bytes()
            ok(str(stage).encode() not in b and str(out).encode() not in b and len(b)>64,'host path in '+name)
            info[k.name]=[len(b),sha(k)]
        report[name]=dict(abi=abi,filter=f,target=target,apk=sha(p),files=info,loader=kv['classpath'],boot=kv['bootclasspath-checksums'],denied=sorted(blocked))
        print(name,abi,f,sum(x[0] for x in info.values()),flush=True)
    (out/'report.json').write_text(json.dumps(report,indent=1,sort_keys=True)+'\n')
if __name__=='__main__':build(sys.argv[1],sys.argv[2])
