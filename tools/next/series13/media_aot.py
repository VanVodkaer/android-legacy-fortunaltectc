"""Optional targeted AOT for a single unmodified system app on a disposable QEMU data volume."""
import os,shutil,subprocess as sp,sys,resource,re,zipfile,tempfile,io,json,hashlib
from pathlib import Path
from policy import ok,get,sha
from boot_slices import root,stage,read,thirteen,C13
from preopt import run
prefix='/apex/com.android.mediaprovider'
path='/priv-app/MediaProvider@TP1A.220624.019/MediaProvider.apk'
apksha='effaa20c18785d3bb151a7864054c4cdddde3c7b45443cef98e6defca2fda570'
def compile_media(n):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    ok(re.fullmatch('[0-9]{2}',n),'version')
    dex=root/'bin/dex2oat64'
    dump=root/'bin/oatdump'
    ok(sha(dex)=='9653cd7a7d5b2f20aea392c2072dbead0d6c44fada386e2ad5eaa0f92697d2fa','compiler')
    ok(sha(dump)=='655809215b03f882a95f4a7cdad1cf99b6b0231c52e743d913faf59055c9e65a','oatdump')
    ok(sha(thirteen)==C13,'source')
    inputs=json.loads((stage/'inputs.json').read_text())
    ok(len(inputs)==105,'classpath')
    for k,(size,digest) in inputs.items():ok(sha(stage/k[1:])==digest,k)
    cp,_=read()
    out=root/('media'+n)
    out.mkdir()
    archive=get(thirteen,'/system/apex/com.android.mediaprovider.capex')
    ok(hashlib.sha256(archive).hexdigest()=='8fae144a99e5c85c87c103431cdf40ba91fb4358c1c04f015f68a512e0444964','capex')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:apex=z.read('original_apex')
    p=out/'MediaProvider.apk'
    with tempfile.TemporaryDirectory(dir=root) as t:
        f=Path(t)/'a.img'
        with zipfile.ZipFile(io.BytesIO(apex)) as z:f.write_bytes(z.read('apex_payload.img'))
        p.write_bytes(get(f,path))
    ok(sha(p)==apksha,'unaltered signed APK')
    loc=prefix+path
    stem=loc[1:].replace('/','@')+'@classes'
    target='/data/dalvik-cache/arm64/'+stem+'.dex'
    odex=out/(stem+'.dex')
    vdex=out/(stem+'.vdex')
    env=dict(PATH='/usr/bin:/bin',HOME=str(out),LANG='C.UTF-8',ANDROID_ROOT=str(stage/'system'),ANDROID_DATA=str(out),
             ANDROID_ART_ROOT=str(stage/'apex/com.android.art'),ANDROID_I18N_ROOT=str(stage/'apex/com.android.i18n'))
    args=[dex,'-j1','--runtime-arg','-Xms16m','--runtime-arg','-Xmx384m',
        '--runtime-arg','-Xbootclasspath:'+':'.join(str(stage)+k for k in cp),
        '--runtime-arg','-Xbootclasspath-locations:'+':'.join(cp),
        '--boot-image='+':'.join(str(stage)+'/system/framework/'+k for k in ('boot.art','boot-framework.art')),
        '--android-root='+str(stage/'system'),'--dex-file='+str(p),'--dex-location='+loc,
        '--oat-file='+str(odex),'--oat-location='+target,
        '--instruction-set=arm64','--instruction-set-variant=cortex-a53','--compiler-filter=speed',
        '--class-loader-context=PCL[]{}','--stored-class-loader-context=PCL[]{}','--avoid-storing-invocation',
        '--no-generate-debug-info','--force-determinism','--copy-dex-files=false',
        '--runtime-arg','-Xtarget-sdk-version:33','--runtime-arg','-Xhidden-api-policy:enabled',
        '--compilation-reason=prebuilt','--compact-dex-level=none','--resolve-startup-const-strings=true','--generate-mini-debug-info']
    run(args,env,out/'compile.log')
    ok(sha(p)==apksha and all(k.is_file() and k.stat().st_size>128 for k in (odex,vdex)),'preopt')
    h=run([dump,'--oat-file='+str(odex),'--dex-file='+str(p),'--header-only'],env,out/'header.log')
    fields=dict(re.findall(r'^([a-z-]+) = (.*)$',h,re.M))
    ok('INSTRUCTION SET:\nArm64\n' in h and 'DEX FILE COUNT:\n1\n' in h and fields['compiler-filter']=='speed'
       and fields['classpath']=='PCL[]' and fields['bootclasspath']==':'.join(cp) and fields['debuggable']=='false','header')
    ok(not re.search(r'^dex2oat64 [WEF] ',(out/'compile.log').read_text(),re.M),'compiler warnings')
    report=dict(apk=apksha,location=loc,target=target,files={k.name:[k.stat().st_size,sha(k)] for k in (odex,vdex)})
    (out/'files.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print(sha(out/'files.json'),sum(s for s,_ in report['files'].values()))
if __name__=='__main__':compile_media(sys.argv[1])
