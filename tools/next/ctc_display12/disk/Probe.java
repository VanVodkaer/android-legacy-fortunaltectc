// SPDX-License-Identifier: Apache-2.0
package org.ctclab.storecheck;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.Arrays;

// Use only private paths supplied by Context, never other applications or shared documents.
public final class Probe extends Instrumentation {
    private boolean write;
    public void onCreate(Bundle b) {
        super.onCreate(b);
        write = "write".equals(b.getString("mode"));
        start();
    }
    private void out(String line) {
        Bundle b = new Bundle();
        b.putString("row", line);
        sendStatus(1, b);
    }
    private void test(String label, File base) {
        String point = "base";
        if (base == null) {
            out("PATH " + label + " missing");
            return;
        }
        try {
            if (!base.isDirectory()) throw new IOException();
            File sub = new File(base, "ctc-atomic");
            File tmp = new File(sub, "new.tmp");
            File dst = new File(sub, "current.ini");
            byte[] data = new byte[4096];
            for (int n=0; n<data.length; n++) data[n]=(byte)(n*37+label.length());
            if (write) {
                point = "mkdir";
                Os.mkdir(sub.getPath(), 0700);
                point = "open";
                FileDescriptor fd = Os.open(tmp.getPath(), OsConstants.O_WRONLY |
                    OsConstants.O_CREAT | OsConstants.O_EXCL | OsConstants.O_NOFOLLOW, 0600);
                try {
                    point = "write";
                    if (Os.write(fd, data, 0, data.length) != data.length) throw new IOException();
                    point = "fsync";
                    Os.fsync(fd);
                } finally {
                    Os.close(fd);
                }
                point = "rename";
                Os.rename(tmp.getPath(), dst.getPath());
            }
            point = "read";
            byte[] actual = new byte[data.length];
            try (FileInputStream in = new FileInputStream(dst)) {
                if (in.read(actual) != actual.length || in.read() != -1 ||
                    !Arrays.equals(data, actual)) throw new IOException();
            }
            if (!write) {
                point="cleanup";
                if (!dst.delete() || !sub.delete()) throw new IOException();
            }
            out("PATH " + label + " ok");
        } catch (Throwable x) {
            int error = x instanceof ErrnoException ? ((ErrnoException)x).errno : -1;
            out("PATH " + label + " " + point + " " + x.getClass().getSimpleName() + " code=" + error);
        }
    }
    public void onStart() {
        Context c=getTargetContext();
        test("private",c.getFilesDir());
        test("external",c.getExternalFilesDir(null));
        test("cache",c.getExternalCacheDir());
        test("privatecache",c.getCacheDir());
        finish(Activity.RESULT_OK, new Bundle());
    }
}
