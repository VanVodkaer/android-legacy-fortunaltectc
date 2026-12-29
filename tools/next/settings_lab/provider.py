# SPDX-License-Identifier: Apache-2.0
"""Compile the LineageOS settings provider using its existing AOSP 12L development graph, offline."""
from pathlib import Path
import os,sys,json,re,difflib,hashlib,shutil
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'legacy_lab'))
import components as c
from extract_graph import sha,check,area,tree,stock
mod='LineageSettingsProvider'
src=Path('lineage-sdk/packages')/mod
target=c.prefix/src/mod/'android_common'
java=src/'src/org/lineageos/lineagesettings/LineageSettingsProvider.java'
apk='LineageSettingsProvider.apk'
apkpath='/system/system_ext/priv-app/LineageSettingsProvider/'+apk
orig='15c1355f72a077d5660315ac8a728f3b8e2506c8c977864d3e4abb9d17d86f79'
lp='7508dbf69bbed87cf79b474898674e62e2ab05639ec73abfe43797d3a50666bd'
lh='ab95c2d4178685a7545d874eb48b01e15b549d876039cfa18a28fc203c25e7b1'
def patch(text):
    # Keep all per-table migrations and the old filesystem helper intact. A
    # reader may keep a lazy cursor after queryForUser() returns.
    pref='        mSharedPrefs = getContext().getSharedPreferences(TAG, Context.MODE_PRIVATE);\n'
    start='        establishDbTracking(UserHandle.USER_SYSTEM);\n'
    text=c.once(text,pref+'\n','')
    text=c.once(text,start,pref+start)
    old='''            // Rename database files (if needed)
            LineageDatabaseHelper dbHelper = mDbHelpers.get(userId);
            if (dbHelper != null) {
                dbHelper.close();
                mDbHelpers.delete(userId);
            }
            LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
            if (dbHelper != null) {
                establishDbTracking(userId);
                dbHelper = null;
            }'''
    new='''            // An existing helper can still have readers with unfilled cursors.
            // Its file migration was handled before publication. A user without
            // an open helper can still have a legacy DB to rename.
            if (mDbHelpers.get(userId) == null) {
                LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
            }'''
    text=c.once(text,old,new)
    key='                dbHelper = new LineageDatabaseHelper(getContext(), userId);'
    ins='''                // Move a pending legacy file before any reader can receive the
                // helper. Never close a live connection during table migration.
                if (!mSharedPrefs.getBoolean(PREF_HAS_MIGRATED_LINEAGE_SETTINGS, false)) {
                    LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
                }
'''
    text=c.once(text,key,ins+key)
    check('dbHelper.close();' not in text and text.count('migrateLineageSettingsForTable(userId,')==3,'migration')
    return text
def prepare(dest,graph,modified):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and dest.resolve().parent==area and
          re.fullmatch('obj[0-9]{2}',dest.name),'new workspace')
    check(sha(tree/java)==lp and sha((tree/java).with_name('LineageDatabaseHelper.java'))==lh,'sources')
    check(not (stock/'overlay'/java).exists() and sha(stock/target/apk)==orig,'original')
    files=['header.ninja',mod+'--android_common.ninja']
    meta=json.loads((graph/'info.json').read_bytes())
    check(meta['sha256']==c.meta and sha(graph/files[0])=='45d43d5c56f4bf39a2e5c0bdca8ffdf3b005d2113bf942aa6a6004c853cfc842'
          and sha(graph/files[1])=='8dd5cdd309e35eb0002ebef1ac74c3644804c8b71bdd264f47085c8499c50295','graph')
    code='\n'.join((graph/f).read_text() for f in files)+'\n'
    for row in re.sub(r'\$\n\s*','',code).splitlines():
        if row.startswith('build '):
            names,rule=row[6:].split(': ',1)
            for x in names.split():
                if x=='|':continue
                check(Path(x).is_relative_to(target) and '..' not in Path(x).parts and '$' not in x,x)
    dest.mkdir()
    for base in [target,Path('out/temp')]:
        (dest/base).mkdir(parents=True,exist_ok=True)
        (dest/base/'generated-outputs').touch()
    original=(tree/java).read_text()
    data=patch(original) if modified else original
    (dest/java.parent).mkdir(parents=True)
    (dest/java).write_text(data)
    (dest/'provider.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),data.splitlines(True),'a/'+str(java),'b/'+str(java))))
    (dest/'buildinfo.json').write_text(json.dumps(dict(input=lp,source=sha(dest/java),patch=sha(dest/'provider.diff'),
             db_helper=lh,baseline=orig,graph=meta['sha256'],variant='android_common'),sort_keys=True,indent=2)+'\n')
    (dest/'ctc.ninja').write_text(code)
    (dest/'targets.json').write_text(json.dumps({apk:str(target/apk)},indent=2)+'\n')
    c.layer(dest)
    check((dest/target).resolve()==dest/target and (dest/java).resolve()==dest/java and (dest/'out/temp').resolve()==dest/'out/temp','private')
    print('Prepared',dest.name,'modified',modified,flush=True)
def run(dest,modified=True,dry=False):
    if not dest.exists():prepare(dest,area/'graph04',modified)
    check((dest/java).read_text()==(patch((tree/java).read_text()) if modified else (tree/java).read_text()),'source')
    c.run(dest,n=2,dry=True)
    if dry:return
    import subprocess as sp
    java_home=dest/'prebuilts/jdk/jdk11/linux-x86'
    env=dict(HOME=str(Path.home()),PATH=str(java_home/'bin')+':'+str(dest/'prebuilts/build-tools/path/linux-x86')+':/usr/bin:/bin:/usr/sbin:/sbin:'+str(c.base/'host/bin'),
             LANG='C.UTF-8',LC_ALL='C.UTF-8',OUT_DIR='out',GOMAXPROCS='3',PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(dest/'out/temp'),
             JAVA_HOME=str(java_home))
    sp.run(['nice','-n','13','prebuilts/build-tools/linux-x86/bin/ninja','-j2','-f','ctc.ninja',str(target/apk)],env=env,cwd=dest,check=True)
    f=dest/target/apk
    check(f.resolve()==f and f.stat().st_nlink==1 and (sha(f)!=orig)==modified,'provider output')
    print('modified' if modified else 'baseline',sha(f))
    out=dest/'finished'
    out.mkdir()
    shutil.copyfile(f,out/apk)
    (out/'hashes.json').write_text(json.dumps({apk:sha(f)},indent=2)+'\n')
if __name__=='__main__':run(area/sys.argv[1],'--baseline' not in sys.argv,'--dry' in sys.argv)

