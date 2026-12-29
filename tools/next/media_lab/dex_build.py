"""Build the API 30 standalone test jar with the offline desktop SDK."""
from pathlib import Path
import os,sys,subprocess as sp,hashlib,zipfile,shutil
here=Path(__file__).resolve().parent
def build(d,jdk,sdk):
    api=sdk/'platform/android.jar'; bt=sdk/'tools'
    src=here.parent/'phone_probe'
    d.mkdir();(d/'obj').mkdir()
    files=[here/'AudioStandalone.java',here/'Stereo.java']+[src/n for n in ('Frames.java','Screen.java','Film.java')]
    sp.run([jdk/'javac.exe','-encoding','UTF-8','--release','8','-classpath',api,'-d',d/'obj',*files],check=True)
    sp.run([jdk/'java.exe','-cp',bt/'lib/d8.jar','com.android.tools.r8.D8','--release','--lib',api,'--min-api','30','--output',d,*sorted((d/'obj').rglob('*.class'))],check=True)
    with zipfile.ZipFile(d/'ctc-media.jar','x') as z:
        z.writestr(zipfile.ZipInfo('classes.dex',(2026,1,1,0,0,0)),(d/'classes.dex').read_bytes())
    print(hashlib.sha256((d/'ctc-media.jar').read_bytes()).hexdigest())
if __name__=='__main__':
    build(Path(sys.argv[1]).absolute(),Path(sys.argv[2]) if len(sys.argv)>2 else Path('C:/Program Files/Zulu/zulu-21/bin'),
          Path(sys.argv[3]) if len(sys.argv)>3 else here.parents[2]/'work/sdk')
