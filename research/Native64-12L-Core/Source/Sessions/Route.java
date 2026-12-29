// SPDX-License-Identifier: Apache-2.0
package org.ctclab.route;

import android.app.Instrumentation;
import android.content.Context;
import android.media.*;
import android.os.Build;
import android.util.Log;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import java.util.Locale;

/** Emulator-only. No recording, system volume changes, networking or access to media files. */
public final class Route extends Instrumentation {
    // SPDX-License-Identifier: Apache-2.0
    // Synthetic data, two app-private readers, normal Android SQLite.
    // The helper life cycle below is generated from the original and rebuilt provider.
    private static final class LineageDatabaseHelper extends android.database.sqlite.SQLiteOpenHelper {
        private final int marker;
        static int moved;
        LineageDatabaseHelper(Context c,int userId) {
            super(c,"lab-"+userId+".db",null,1);
            marker=userId+100;
        }
        public void onCreate(android.database.sqlite.SQLiteDatabase db) {
            db.execSQL("CREATE TABLE probe (id INTEGER PRIMARY KEY, result INTEGER NOT NULL)");
            db.execSQL("INSERT INTO probe VALUES (1,"+marker+")");
        }
        public void onUpgrade(android.database.sqlite.SQLiteDatabase db,int from,int to){
            throw new AssertionError("unexpected upgrade");
        }
        // Exercise only an isolated, closed, synthetic file. No system database paths.
        static void migrateDbFiles(Context context,int userId) {
            java.io.File source=context.getDatabasePath("seed-"+userId+".db");
            if (!source.exists()) return;
            java.io.File dest=context.getDatabasePath("lab-"+userId+".db");
            if (dest.exists() || !source.renameTo(dest))throw new IllegalStateException("test migration");
            moved++;
        }
    }
    private static abstract class Model {
        final android.util.SparseArray<LineageDatabaseHelper> mDbHelpers=new android.util.SparseArray<>();
        final boolean LOCAL_LOGV=false;
        final String TAG="CTC-Settings-Unit";
        final String PREF_HAS_MIGRATED_LINEAGE_SETTINGS="done";
        final android.content.SharedPreferences mSharedPrefs;
        final Context context;
        Model(Context c){
            context=c;
            mSharedPrefs=c.getSharedPreferences("unit",Context.MODE_PRIVATE);
        }
        Context getContext(){return context;}
        abstract void migrate(int id);
        abstract void establishDbTracking(int id);
        android.database.Cursor pending(int id) {
            establishDbTracking(id);
            return mDbHelpers.get(id).getReadableDatabase().query("probe",new String[]{"result"},null,null,null,null,null);
        }
        void finishTest(int id){mDbHelpers.get(id).close();}
    }
    static final class Previous extends Model {
        Previous(Context c){super(c);}
    void establishDbTracking(int userId) {
        LineageDatabaseHelper dbHelper;

        synchronized (this) {
            dbHelper = mDbHelpers.get(userId);
            if (LOCAL_LOGV) {
                Log.i(TAG, "Checking lineage settings db helper for user " + userId);
            }
            if (dbHelper == null) {
                if (LOCAL_LOGV) {
                    Log.i(TAG, "Installing new lineage settings db helper for user " + userId);
                }
                dbHelper = new LineageDatabaseHelper(getContext(), userId);
                mDbHelpers.append(userId, dbHelper);
            }
        }

        // Initialization of the db *outside* the locks.  It's possible that racing
        // threads might wind up here, the second having read the cache entries
        // written by the first, but that's benign: the SQLite helper implementation
        // manages concurrency itself, and it's important that we not run the db
        // initialization with any of our own locks held, so we're fine.
        dbHelper.getWritableDatabase();
    }
    void migrate(int userId) {
        synchronized (this) {
            if (LOCAL_LOGV) Log.d(TAG, "Lineage settings will be migrated for user id: " + userId);

            // Rename database files (if needed)
            LineageDatabaseHelper dbHelper = mDbHelpers.get(userId);
            if (dbHelper != null) {
                dbHelper.close();
                mDbHelpers.delete(userId);
            }
            LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
            if (dbHelper != null) {
                establishDbTracking(userId);
                dbHelper = null;
            }

        }
    }
    }

    static final class Revised extends Model {
        Revised(Context c){super(c);}
    void establishDbTracking(int userId) {
        LineageDatabaseHelper dbHelper;

        synchronized (this) {
            dbHelper = mDbHelpers.get(userId);
            if (LOCAL_LOGV) {
                Log.i(TAG, "Checking lineage settings db helper for user " + userId);
            }
            if (dbHelper == null) {
                if (LOCAL_LOGV) {
                    Log.i(TAG, "Installing new lineage settings db helper for user " + userId);
                }
                // Move a pending legacy file before any reader can receive the
                // helper. Never close a live connection during table migration.
                if (!mSharedPrefs.getBoolean(PREF_HAS_MIGRATED_LINEAGE_SETTINGS, false)) {
                    LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
                }
                dbHelper = new LineageDatabaseHelper(getContext(), userId);
                mDbHelpers.append(userId, dbHelper);
            }
        }

        // Initialization of the db *outside* the locks.  It's possible that racing
        // threads might wind up here, the second having read the cache entries
        // written by the first, but that's benign: the SQLite helper implementation
        // manages concurrency itself, and it's important that we not run the db
        // initialization with any of our own locks held, so we're fine.
        dbHelper.getWritableDatabase();
    }
    void migrate(int userId) {
        synchronized (this) {
            if (LOCAL_LOGV) Log.d(TAG, "Lineage settings will be migrated for user id: " + userId);

            // An existing helper can still have readers with unfilled cursors.
            // Its file migration was handled before publication. A user without
            // an open helper can still have a legacy DB to rename.
            if (mDbHelpers.get(userId) == null) {
                LineageDatabaseHelper.migrateDbFiles(getContext(), userId);
            }

        }
    }
    }

    private static String sessions(Context context,int bits) throws Exception {
        java.util.concurrent.ExecutorService worker=java.util.concurrent.Executors.newSingleThreadExecutor();
        int errors=0,ok=0,oldReads=0,unexpected=0;
        int rounds=32;
        int base=bits*100;
        try {
            for(int trial=0;trial<2;trial++){
                final Model model=trial==0?new Previous(context):new Revised(context);
                final int user=base+trial;
                for(int i=0;i<rounds;i++){
                    try(android.database.Cursor cur=model.pending(user)){
                        // Pause at the lazy read boundary, let migration finish on a
                        // second thread, then fill the cursor. No wall-clock assumptions.
                        worker.submit(new Runnable(){
                            @Override public void run(){model.migrate(user);}
                        }).get(15,java.util.concurrent.TimeUnit.SECONDS);
                        try {
                            if(cur.getCount()!=1 || !cur.moveToFirst() || cur.getInt(0)!=100+user)
                                throw new IllegalStateException("unexpected data");
                            if(trial==0)oldReads++;else ok++;
                        } catch(IllegalStateException e) {
                            if(trial!=0 || e.getMessage()==null ||
                               !e.getMessage().contains("connection pool has been closed"))throw e;
                            errors++;
                        }
                    }
                }
                model.finishTest(user);
            }
            int before=LineageDatabaseHelper.moved;
            Model fixed=new Revised(context);
            for(int id=base+2;id<base+4;id++){
                // User A has a pending legacy file. User B has no previous file.
                if(id==base+2) {
                    try(android.database.sqlite.SQLiteDatabase db=context.openOrCreateDatabase("seed-"+id+".db",0,null)){
                        db.execSQL("CREATE TABLE probe (id INTEGER PRIMARY KEY, result INTEGER NOT NULL)");
                        db.execSQL("INSERT INTO probe VALUES (1,81)");
                        db.setVersion(1);
                    }
                }
                android.database.Cursor c=fixed.pending(id);
                fixed.migrate(id);
                fixed.migrate(id);
                try {
                    if(!c.moveToFirst() || c.getInt(0)!=(id==base+2?81:id+100))unexpected++;
                } finally {c.close();fixed.finishTest(id);}
            }
            int count=LineageDatabaseHelper.moved-before;
            return "bits="+bits+" rounds="+rounds+" old_closed="+errors+" old_read="+oldReads+
                " fixed_read="+ok+" old_files_moved="+count+" wrong_values="+unexpected;
        } finally {worker.shutdownNow();}
    }


    private void row(String value) {
        Bundle status=new Bundle();
        status.putString("route",value);
        sendStatus(1,status);
    }
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }
    private boolean curve(AudioManager m,int stream,String label) {
        int lo=m.getStreamMinVolume(stream),hi=m.getStreamMaxVolume(stream);
        float prior=Float.NEGATIVE_INFINITY;
        boolean ordered=true;
        int steps=0;
        StringBuilder samples=new StringBuilder();
        for(int index=lo;index<=hi;++index){
            float v=m.getStreamVolumeDb(stream,index,AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
            if(Float.isNaN(v) || v < prior || !Float.isFinite(v) && index!=lo)ordered=false;
            if(index>lo && v>prior)steps++;
            if(index>lo)samples.append(',');
            samples.append(Float.isFinite(v)?String.format(Locale.US,"%.2f",v):String.valueOf(v));
            prior=v;
        }
        row("CURVE name="+label+" min="+lo+" max="+hi+" up="+steps+" monotonic="+ordered+" db="+samples);
        return ordered && steps>=2 && hi>lo && Float.isFinite(prior);
    }
    private boolean output(int hz,int channels) {
        int layout=channels==1?AudioFormat.CHANNEL_OUT_MONO:AudioFormat.CHANNEL_OUT_STEREO;
        int min=AudioTrack.getMinBufferSize(hz,layout,AudioFormat.ENCODING_PCM_16BIT);
        if(min<=0)throw new IllegalStateException("minimum buffer "+min);
        int frames=hz*3;
        AudioFormat format=new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(layout).setSampleRate(hz).build();
        AudioTrack player=new AudioTrack.Builder().setAudioFormat(format)
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setBufferSizeInBytes(frames*channels*2).setTransferMode(AudioTrack.MODE_STATIC).build();
        try {
            // Only zero-valued PCM. The guest has neither a host audio device nor a microphone.
            short[] silence=new short[frames*channels];
            int accepted=player.write(silence,0,silence.length,AudioTrack.WRITE_BLOCKING);
            if(accepted!=silence.length || player.getState()!=AudioTrack.STATE_INITIALIZED)
                throw new IllegalStateException("static buffer "+accepted);
            player.play();
            int route=0,before=0,pos=0,steps=0;
            long end=SystemClock.elapsedRealtime()+8000;
            boolean monotonic=true;
            while(SystemClock.elapsedRealtime()<end) {
                SystemClock.sleep(40);
                pos=player.getPlaybackHeadPosition();
                if(pos<before || pos>frames)monotonic=false;
                if(pos>before)steps++;
                before=pos;
                if(route==0){
                    AudioDeviceInfo device=player.getRoutedDevice();
                    if(device!=null)route=device.getType();
                }
                if(pos>=hz/2 && route!=0)break;
            }
            row("TRACK rate="+hz+" channels="+channels+" written="+(accepted/channels)+
                " head="+pos+" device="+route+" up="+steps+" monotonic="+monotonic+" minbuf="+min);
            return monotonic && pos>=hz/2 && steps>0 && route==AudioDeviceInfo.TYPE_BUILTIN_SPEAKER;
        } finally {
            if(player.getPlayState()==AudioTrack.PLAYSTATE_PLAYING)player.stop();
            player.release();
        }
    }
    @Override public void onStart() {
        Bundle result=new Bundle();
        if(!"ctcvirt".equals(Build.HARDWARE) || Build.VERSION.SDK_INT!=32 || !"ctcvirt64".equals(Build.DEVICE)){
            result.putString("summary","wrong platform");finish(0,result);return;
        }
        int bits=Process.is64Bit()?64:32;
        row("BEGIN bits="+bits+" sdk=32");
        try {
            Bundle status=new Bundle();
            status.putString("sessions",sessions(getTargetContext(),bits));
            sendStatus(1,status);
            AudioManager m=getTargetContext().getSystemService(AudioManager.class);
            boolean speaker=false;
            for(AudioDeviceInfo dev:m.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                if(dev.getType()==AudioDeviceInfo.TYPE_BUILTIN_SPEAKER)speaker=true;
            }
            row("OUTPUT built_in="+speaker);
            int curves=0,tracks=0;
            if(curve(m,AudioManager.STREAM_MUSIC,"media"))curves++;
            if(curve(m,AudioManager.STREAM_RING,"ring"))curves++;
            if(curve(m,AudioManager.STREAM_ALARM,"alarm"))curves++;
            if(curve(m,AudioManager.STREAM_NOTIFICATION,"notification"))curves++;
            if(output(48000,2))tracks++;
            if(output(44100,1))tracks++;
            row("END bits="+bits+" curves="+curves+" tracks="+tracks);
            result.putString("summary",curves==4 && tracks==2 && speaker?"success":"incomplete");
        } catch(Exception e) {
            row("ERROR class="+e.getClass().getSimpleName());
            result.putString("summary","error");
        }
        finish(-1,result);
    }
}
