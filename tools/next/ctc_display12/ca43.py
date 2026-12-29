# SPDX-License-Identifier: Apache-2.0
"""Audit and import only the unmodified TLS root files of one published AOSP snapshot."""
from pathlib import Path
import sys,base64,datetime as dt,subprocess as sp,hashlib,json,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fetch_ca43 import AOSP,CERT,CONSCRYPT,TREE,git_id,need
DAY='2026-12-28'
WHERE='/system/etc/security/cacerts'
NOTICE='/system/etc/security/ctc-root-changes.json'
def sha(data):return hashlib.sha256(data).hexdigest()
def der(data):
    pem=re.findall(rb'-----BEGIN CERTIFICATE-----\s*([a-zA-Z0-9/+=\s]+)-----END CERTIFICATE-----',data)
    need(len(pem)==data.count(b'BEGIN CERTIFICATE')==1,'one PEM root')
    return base64.b64decode(b''.join(pem[0].split()),validate=True)
def describe(name,raw,current):
    need(re.fullmatch('[0-9a-f]{8}[.]0',name),'CA filename')
    stamp=int(dt.datetime.fromisoformat(DAY+'T00:00:00+00:00').timestamp())
    def openssl(*args):return sp.check_output(['openssl',*args],input=raw).decode('utf8').strip()
    subject,serial,start,stop,oldhash=openssl('x509','-noout','-subject','-serial','-dates','-subject_hash_old','-nameopt','RFC2253').splitlines()
    need(oldhash+'.0'==name,'legacy Subject index')
    date=lambda x:dt.datetime.strptime(x.split('=',1)[1],'%b %d %H:%M:%S %Y GMT').isoformat()+'Z'
    if current:
        text=openssl('x509','-noout','-text')
        need('CA:TRUE' in text and ('X509v3 Key Usage:' not in text or 'Certificate Sign' in text),'CA authority')
        # No external or user CA store. Verify the root signature, validity and issuer.
        cmd=['openssl','verify','-attime',str(stamp),'-check_ss_sig','-no-CApath','-no-CAstore',
             '-trusted']
        # One regular file is needed for OpenSSL to reopen the same trust anchor.
        import tempfile
        with tempfile.NamedTemporaryFile() as f:
            f.write(raw);f.flush()
            need(sp.check_output(cmd+[f.name,f.name]).strip().endswith(b': OK'),'root signature')
    return dict(filename=name,subject=subject.split('=',1)[1],serial=serial.split('=',1)[1],
                not_before=date(start),not_after=date(stop),sha256_der=sha(der(raw)),sha256_file=sha(raw))
def audit(old,new):
    need((len(old),len(new))==(121,120),'source counts')
    raw=b''.join(b'100644 '+name.encode()+b'\0'+bytes.fromhex(git_id('blob',new[name])) for name in sorted(new))
    need(git_id('tree',raw)==TREE,'AOSP source ID')
    previous={sha(der(v)):k for k,v in old.items()}
    current={sha(der(v)):k for k,v in new.items()}
    need(len(previous)==len(old) and len(current)==len(new),'unique CA identities')
    rows=[]
    for key in sorted(previous.keys() | current.keys()):
        active=key in current
        table,name=(new,current[key]) if active else (old,previous[key])
        item=describe(name,table[name],active)
        need(item['sha256_der']==key,'DER')
        action=('kept' if key in previous else 'added') if active else 'removed'
        rows.append(dict(action=action,file_from='AOSP' if active else '12L-C4.2',**item))
    counts={x:sum(e['action']==x for e in rows) for x in ('kept','added','removed')}
    counts['expired_in_previous']=sum(e['action']=='removed' and e['not_after']<DAY for e in rows)
    need(counts==dict(kept=66,added=54,removed=55,expired_in_previous=11),'release delta')
    report=dict(date=DAY,release='SM-G5309W 12L-C4.3',previous='12L-C4.2',
                scope='System TLS trust anchors. Removed entries are historical metadata only. User-installed CAs are not listed.',
                system=AOSP+CERT,conscrypt=AOSP+CONSCRYPT,tree=TREE,summary=counts,roots=rows)
    return (json.dumps(report,sort_keys=True,indent=2)+'\n').encode()
def load_dir(path):
    need(path.is_dir() and not path.is_symlink(),'CA directory')
    need(all(s.is_file() and not s.is_symlink() for s in path.iterdir()),'root files')
    return {f.name:f.read_bytes() for f in sorted(path.iterdir())}
if __name__=='__main__':
    data=audit(*[load_dir(Path(p)) for p in sys.argv[1:]])
    print('audit',len(data),sha(data),json.loads(data)['summary'])
