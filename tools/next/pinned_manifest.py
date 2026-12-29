"""Write the source pins for this offline AOSP/Lineage build, excluding proprietary trees on device."""
from sources import get_projects,skip,ROOT,STATE,LAB
from ctc_source import replace,save,export,saved
from xml.etree import ElementTree as ET
import json,re
proj=get_projects()
rows={}
for f in STATE.glob('*.json'):
    a=json.loads(f.read_text())
    q=dict(proj[a['path']])
    assert a['name']==q['name'],f
    if q['sha']:assert q['sha']==a['sha']
    q['sha']=a['sha']
    rows[q['path']]=q
for path,q in proj.items():
    if not skip(path) and q['name'].startswith('Gabboxl/'):
        name=q['name'].split('/')[-1]
        f=LAB/'src/github'/(name+'.json')
        sha=next(r['commit']['sha'] for r in json.loads(f.read_text()) if r['name']==q['rev'])
        assert (ROOT/path).is_dir()
        rows[path]={**q,'sha':sha}
if 'prebuilts/gradle-plugin' not in rows:
    path='prebuilts/gradle-plugin'
    assert proj[path]['sha']==json.loads((LAB/'src/metalava-closure.json').read_text())['rev']
    rows[path]=proj[path]
tree=ET.Element('manifest')
ET.SubElement(tree,'remote',name='aosp',fetch='https://android.googlesource.com/')
ET.SubElement(tree,'remote',name='github',fetch='https://github.com/')
ET.SubElement(tree,'default',remote='aosp',revision='refs/tags/android-12.1.0_r22')
for name,q in sorted(rows.items()):
    assert re.fullmatch('[0-9a-f]{40}',q['sha']),name
    r=ET.SubElement(tree,'project',path=name,name=q['name'],remote='aosp' if q['aosp'] else 'github',revision=q['sha'])
    for kind,src,dest in q['links']:ET.SubElement(r,kind,src=src,dest=dest)
ET.indent(tree,space='  ')
doc=ET.tostring(tree,encoding='unicode',xml_declaration=True)+'\n'
assert len(ET.fromstring(doc).findall('project'))==len(rows)
saved.mkdir(exist_ok=True)
(saved/'all-source-commits.xml').write_text(doc)
for r in list(tree.findall('project')):
    if 'proprietary_' in r.get('name'):tree.remove(r)
ET.indent(tree,space='  ')
pub=ET.tostring(tree,encoding='unicode',xml_declaration=True)+'\n'
assert 'proprietary_' not in pub
name='device/samsung/fortunaltectc/manifests/public-source-pins.xml'
save(name,pub)
m='vendor/lineage/config/Android.mk'
before='''$(_build-manifest_xml):
	mkdir -p $(dir $@)
	python3 .repo/repo/repo manifest -o - -r | grep -Ev "proprietary_$(MANIFEST_EXCLUDES)" > $@'''
after='''ifeq ($(TARGET_DEVICE),fortunaltectc)
# The CTC branch uses a pinned source export instead of a repo client checkout.
$(_build-manifest_xml): device/samsung/fortunaltectc/manifests/public-source-pins.xml
	mkdir -p $(dir $@)
	grep -Ev "proprietary_$(MANIFEST_EXCLUDES)" $< > $@
else
'''+before+'''
endif'''
replace(m,before,after)
export()
print('Verified manifest',len(rows),'public',len(tree.findall('project')))

