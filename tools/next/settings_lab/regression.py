"""Build a permission-free SQLite life-cycle check from two exact provider revisions.
Only the database lifecycle sections are included. No real settings or system migration calls.
"""
from provider import *
import subprocess as sp
dest=Path(sys.argv[1]).absolute()
shared=here.parent/'bridge_lab/audio'
work=area.parent/'settings'
check(dest.resolve()==dest and dest.parent==work and re.fullmatch('test[0-9]{2}',dest.name) and not dest.exists(),'output')
check(sha(shared/'build.py')=='95dc3ba390f2efb2a1795c957e1857cab5e490966cd53e45f73a639540728aee','instrument build')
before=(tree/java).read_text()
after=patch(before)
check(sha(tree/java)==lp and (area/'obj09'/java).read_text()==(area/'obj11'/java).read_text()==after,'versions')
dest.mkdir()
test=(here/'Session.java.in').read_text()
for label,ver,code in [('ORIGINAL','Previous',before),('PATCHED','Revised',after)]:
    tracking=code[code.index('    private void establishDbTracking(int userId) {'):]
    tracking=tracking.split('\n    }',1)[0]+'\n    }\n'
    tracking=c.once(tracking,'private void establishDbTracking','void establishDbTracking')
    branch=code[code.index('    private void migrateLineageSettingsForUser(int userId) {'):]
    branch=branch[:branch.index('            // Migrate system settings')]
    branch=c.once(branch,'private void migrateLineageSettingsForUser','void migrate')
    branch+='        }\n    }\n'
    check('migrateDbFiles(' in branch and 'dbHelper.getWritableDatabase();' in tracking and
          ('dbHelper.close()' in branch)==(ver=='Previous'),'test sections')
    snippet=('    static final class '+ver+' extends Model {\n        '+ver+'(Context c){super(c);}\n'+tracking+branch+'    }\n')
    test=c.once(test,'@'+label+'@',snippet)
base=(shared/'Route.java').read_text()
base=c.once(base,'import android.os.Build;','import android.os.Build;\nimport android.util.Log;')
base=c.once(base,'public final class Route extends Instrumentation {',
    'public final class Route extends Instrumentation {\n'+test)
token='            AudioManager m=getTargetContext().getSystemService(AudioManager.class);'
base=c.once(base,token,'''            Bundle status=new Bundle();
            status.putString("sessions",sessions(getTargetContext(),bits));
            sendStatus(1,status);
'''+token)
(dest/'Route.java').write_text(base)
for n in ('AndroidManifest.xml','build.py'):shutil.copyfile(shared/n,dest/n)
sp.run([sys.executable,'-IB',dest/'build.py',dest/'out'],check=True)
print((dest/'out/route.json').read_text())

