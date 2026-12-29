"""Check global and applicable conditional kernel requirements against a real .config."""
from xml.etree import ElementTree as ET
from pathlib import Path
import sys,json,re
def check(matrix,config,version):
    lines=Path(config).read_text().splitlines()
    cfg={k:v.strip('"') for k,v in [l.split('=',1) for l in lines if l.startswith('CONFIG_') and '=' in l]}
    entries=ET.parse(matrix).findall('kernel')
    applicable=0; other=0; required=[];missing=[]
    def match(cond):
        name=cond.findtext('key');value=cond.find('value')
        if value.attrib['type'] not in ('tristate','int','string'):raise ValueError(name)
        return name,(value.text or ''),cfg.get(name,'n')
    for k in entries:
        parts=tuple(map(int,k.attrib['version'].split('.')))
        if parts[:2]!=version[:2] or version<parts:continue
        if any(v!=actual for _,v,actual in map(match,k.findall('conditions/config'))):
            other+=1;continue
        applicable+=1
        for name,want,actual in map(match,k.findall('config')):
            required.append(name)
            if want!=actual:missing.append({'name':name,'want':want,'actual':actual})
    if not applicable or not required:raise ValueError('no compatible family')
    return {'release':'.'.join(map(str,version)),'applicable':applicable,'other':other,'requirements':len(required),
            'mismatches':missing}
if __name__=='__main__':
    info=check(sys.argv[1],sys.argv[2],tuple(map(int,sys.argv[3].split('.'))))
    print(json.dumps(info,indent=2))
    if info['mismatches']:raise SystemExit(1)

