"""Generate a vendor override only for the two known virtual system images."""
from hashlib import sha256
from xml.etree import ElementTree as ET
from pathlib import Path
import sys
SOURCE='/system/apex/com.android.media.swcodec/etc/media_codecs.xml'
VENDOR='/system/vendor/etc/media_codecs_c2.xml'
TEMPLATE='/system/vendor/etc/media_codecs_google_audio.xml'
known={'0116194492216d874d4c0368dd34b36c4bd049b13439f2632a473025abca938a':30,
       'ca019853251ba380a590a9c423d6123d7811859df3672c39d6c39e85c9bee751':32}
def require(ok, msg):
    if not ok:raise ValueError(msg)
def generate(data, sdk):
    require(known.get(sha256(data).hexdigest())==sdk,'unknown codec catalog')
    doc=ET.fromstring(data)
    require(doc.tag=='MediaCodecs' and not doc.findall('.//Include'),'need standalone catalog')
    rules=ET.Element('MediaCodecs')
    names=set()
    for group,kind in [('Decoders','decoder'),('Encoders','encoder')]:
        parent=ET.SubElement(rules,group)
        for c in doc.findall(group+'/MediaCodec'):
            name=c.attrib['name']
            require(name.startswith('c2.android.') and name.endswith('.'+kind) and name not in names,name)
            names.add(name)
            opus=(name=='c2.android.opus.'+kind)
            require(opus==(c.attrib['type']=='audio/opus'),name)
            item=ET.SubElement(parent,'MediaCodec',name=name,type=c.attrib['type'],update='true',enabled='true' if opus else 'false')
            if opus:item.set('rank','0')
    require(len(names)==30 and len(rules.findall('.//MediaCodec[@enabled="true"]'))==2,'unexpected inventory')
    ET.indent(rules,'    ')
    return ET.tostring(rules,encoding='utf-8',xml_declaration=True)+b'\n'
def install(editor,sdk,dest):
    require(not editor.exists(VENDOR),'existing vendor override')
    base=editor.read(SOURCE)
    template=editor.read(TEMPLATE)
    xml=generate(base,sdk)
    editor.replace(VENDOR,xml,TEMPLATE)
    require(editor.read(VENDOR)==xml and editor.read(SOURCE)==base and editor.read(TEMPLATE)==template,'roundtrip')
    with (dest/'media_codecs_c2.xml').open('xb') as f:f.write(xml)
if __name__=='__main__':
    with Path(sys.argv[3]).open('xb') as output:
        output.write(generate(Path(sys.argv[1]).read_bytes(),int(sys.argv[2])))
