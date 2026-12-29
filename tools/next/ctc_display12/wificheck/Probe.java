// SPDX-License-Identifier: Apache-2.0
package org.ctclab.netcheck;
import android.app.Activity;
import android.app.Instrumentation;
import android.net.ConnectivityManager;
import android.content.ComponentName;
import android.content.res.Resources;
import android.content.pm.PackageManager;
import java.util.TreeSet;
import java.security.MessageDigest;
import android.net.NetworkCapabilities;
import android.net.Network;
import android.os.Bundle;
import android.os.SystemClock;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.KeyStore;
import java.util.Enumeration;

public final class Probe extends Instrumentation {
    private boolean recheck;
    public void onCreate(Bundle args) {
        super.onCreate(args);
        recheck = "yes".equals(args.getString("recheck"));
        start();
    }
    private void out(String text) {
        Bundle b = new Bundle();
        b.putString("row", text);
        sendStatus(1, b);
    }
    private int request(String tag,String url) {
        HttpURLConnection c=null;
        long start=SystemClock.elapsedRealtime();
        try {
            // Do not bind this socket to a Network. Use normal app DNS, routes and TLS.
            c=(HttpURLConnection)new URL(url).openConnection();
            c.setConnectTimeout(6500);
            c.setReadTimeout(6500);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            int code=c.getResponseCode();
            out(tag+" "+code+" "+(SystemClock.elapsedRealtime()-start)+"ms");
            return code;
        } catch (Exception e) {
            out(tag+" "+e.getClass().getSimpleName());
            return 0;
        } finally {
            if (c!=null) c.disconnect();
        }
    }
    private boolean wifi(NetworkCapabilities nc) {
        return nc!=null && nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) &&
            nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN);
    }
    private boolean valid(NetworkCapabilities nc) {
        return wifi(nc) && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }
    private static String hex(byte[] input) {
        StringBuilder b = new StringBuilder();
        for (byte a : input) b.append(Integer.toHexString((a&255)|256).substring(1));
        return b.toString();
    }
    private void checkFilter() {
        try {
            String home="com.android.launcher3";
            String ime="org.fcitx.fcitx5.android";
            ComponentName page=new ComponentName(ime,ime+".ui.main.MainActivity");
            PackageManager pm=getTargetContext().getPackageManager();
            Resources res=pm.getResourcesForApplication(home);
            String[] filter=res.getStringArray(res.getIdentifier("filtered_components","array",home));
            boolean hidden=false;
            for (String f : filter) hidden |= page.equals(ComponentName.unflattenFromString(f));
            out("trebuchet_filter "+hidden+" size "+filter.length);
            out("ime_settings_enabled "+pm.getActivityInfo(page,0).enabled);
        } catch (Exception e) { out("filter_failed "+e.getClass().getSimpleName()); }
    }
    public void onStart() {
        try {
            checkFilter();
            ConnectivityManager cm=getTargetContext().getSystemService(ConnectivityManager.class);
            Network n=cm.getActiveNetwork();
            NetworkCapabilities nc=cm.getNetworkCapabilities(n);
            if (n==null || !wifi(nc) || android.os.Process.myUid()<10000) {
                out("SKIP no default WiFi or unexpected uid");
                return;
            }
            out("ordinary_uid wifi validated_before "+valid(nc));
            KeyStore ks=KeyStore.getInstance("AndroidCAStore");
            ks.load(null,null);
            int count=0;
            Enumeration<String> names=ks.aliases();
            TreeSet<String> hashes=new TreeSet<>();
            MessageDigest sha=MessageDigest.getInstance("SHA-256");
            while(names.hasMoreElements()) {
                String name=names.nextElement();
                if (!name.startsWith("system:")) continue;
                hashes.add(hex(sha.digest(ks.getCertificate(name).getEncoded())));
                count++;
            }
            out("system_ca "+count+" unique "+hashes.size());
            out("system_ca_set "+hex(sha.digest(String.join("\n",hashes).getBytes("US-ASCII"))));
            int http=request("mi_http","http://connect.rom.miui.com/generate_204");
            if (!n.equals(cm.getActiveNetwork())) return;
            int https=request("mi_https","https://connect.rom.miui.com/generate_204");
            if (recheck && http==204 && https==204 && n.equals(cm.getActiveNetwork())
                    && !valid(cm.getNetworkCapabilities(n))) {
                cm.reportNetworkConnectivity(n,true);
                out("requested_system_recheck");
            }
            if (!n.equals(cm.getActiveNetwork())) return;
            request("hw_http","http://connectivitycheck.platform.hicloud.com/generate_204");
            request("hw_https","https://connectivitycheck.platform.hicloud.com/generate_204");
            if (!n.equals(cm.getActiveNetwork())) return;
            request("mi_site","https://www.mi.com/");
            request("baidu","https://www.baidu.com/");
            for (int k=0;k<30 && !valid(cm.getNetworkCapabilities(n));k++) SystemClock.sleep(500);
            out("same_network "+n.equals(cm.getActiveNetwork())+" validated_after "+valid(cm.getNetworkCapabilities(n)));
        } catch (Exception e) {out("failed "+e.getClass().getSimpleName());}
        finally { finish(Activity.RESULT_OK,new Bundle()); }
    }
}
