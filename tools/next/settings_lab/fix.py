"""Apply a fixed length APK update only to a fresh, private, offline image.
Every accepted parent has one unshared, contiguous extent for this file.
"""
import hashlib,os,shutil,subprocess as sp,gzip,zipfile,io
from pathlib import Path
from vendor_lab.proof import check,sha,read,dump
from bridge_lab.overlay import private
name='LineageSettingsProvider.apk'
path='/system/system_ext/priv-app/LineageSettingsProvider/'+name
old='15c1355f72a077d5660315ac8a728f3b8e2506c8c977864d3e4abb9d17d86f79'
new='9dea454533e6e9ffbe71d16f6e21ca22db09653948b90ef8a3982d24011c259f'
length=1174923
def digest(data):return hashlib.sha256(data).hexdigest()
def compare(a,b):
    check(len(a)==len(b)==length and digest(a)==old and digest(b)==new,'known APKs')
    def files(data):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            check(len(set(z.namelist()))==len(z.namelist())==36 and z.testzip() is None,'archive')
            return {n:digest(z.read(n)) for n in z.namelist()}
    p,q=files(a),files(b)
    delta=sorted(n for n in p if p[n]!=q[n])
    check(p.keys()==q.keys() and delta==['META-INF/CERT.RSA','META-INF/CERT.SF','META-INF/MANIFEST.MF','classes.dex'],'APK contents')
    return dict(entries=len(p),unchanged=len(p)-len(delta),changed=delta,manifest=p['AndroidManifest.xml'],
        original=old,modified=new,size=length)
def candidate(temp,file,data,block):
    check(private(temp,file) and block in [299746,227428] and digest(data)==new and len(data)==length,'private image')
    def query():
        return sp.run(['debugfs','-R','cat '+path,file],stdout=sp.PIPE,stderr=sp.PIPE,check=True).stdout
    props=query()
    stats=compare(props,data)
    with file.open('r+b') as disk:
        offset=block*4096
        disk.seek(offset)
        check(disk.read(length)==props,'isolated extent')
        disk.seek(offset)
        check(disk.write(data)==length,'update')
    check(query()==data,'provider readback')
    sp.run(['e2fsck','-fn',file],check=True,stdout=sp.DEVNULL,stderr=sp.PIPE)
    return stats
def update(temp,file,original,record,content):
    check(private(temp,file) and file.resolve()==file and sha(file)==original and record['base']==original,'input')
    check(content.is_file() and content.resolve()==content and record['apk']==new and
          record['offset_block']==299746 and record['bytes']==length,'settings service')
    candidate(temp,file,gzip.decompress(content.read_bytes()),record['offset_block'])
    check(sha(file)==record['system'],'image readback')

