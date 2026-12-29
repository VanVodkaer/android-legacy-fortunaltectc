// SPDX-License-Identifier: Apache-2.0
package org.ctclab.webcheck;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.os.SystemClock;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebResourceError;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.SslErrorHandler;
import android.net.http.SslError;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

// Only check the main HTTPS document, with Chromium. Do not record webpage content.
public final class Probe extends Instrumentation {
    public void onCreate(Bundle args) { super.onCreate(args); start(); }
    private void out(String text) {
        Bundle b=new Bundle();
        b.putString("row",text);
        sendStatus(1,b);
    }
    private boolean wifi() {
        ConnectivityManager m=getTargetContext().getSystemService(ConnectivityManager.class);
        NetworkCapabilities nc=m.getNetworkCapabilities(m.getActiveNetwork());
        return nc!=null && nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
            && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            && nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN);
    }
    private void request(String name, String host) throws Exception {
        if (!wifi() || android.os.Process.myUid()<10000) {out(name+" no_direct_wifi"); return;}
        CountDownLatch latch=new CountDownLatch(1);
        AtomicReference<String> result=new AtomicReference<>();
        AtomicReference<WebView> view=new AtomicReference<>();
        long start=SystemClock.elapsedRealtime();
        runOnMainSync(()->{
            try {
                WebView w=new WebView(getTargetContext());
                view.set(w);
                w.getSettings().setJavaScriptEnabled(false);
                w.getSettings().setBlockNetworkImage(true);
                w.getSettings().setAllowFileAccess(false);
                w.getSettings().setAllowContentAccess(false);
                w.getSettings().setCacheMode(android.webkit.WebSettings.LOAD_NO_CACHE);
                w.setWebViewClient(new WebViewClient(){
                    private void done(String s){ if(result.compareAndSet(null,s))latch.countDown(); }
                    public void onReceivedError(WebView w,WebResourceRequest r,WebResourceError e) {
                        if(r.isForMainFrame())done("error_"+e.getErrorCode());
                    }
                    public void onReceivedSslError(WebView w,SslErrorHandler h,SslError e) {
                        h.cancel();
                        done("tls_error");
                    }
                    public void onReceivedHttpError(WebView w,WebResourceRequest r,WebResourceResponse e) {
                        if(r.isForMainFrame())done("http_"+e.getStatusCode());
                    }
                    public void onPageFinished(WebView w,String u) {
                        android.net.Uri url=android.net.Uri.parse(u);
                        if("https".equals(url.getScheme()) && host.equals(url.getHost()) && w.getProgress()>=95)
                            done("loaded");
                    }
                });
                w.loadUrl("https://"+host+"/");
            } catch(Throwable e) {result.set(e.getClass().getSimpleName()); latch.countDown();}
        });
        latch.await(20,TimeUnit.SECONDS);
        out(name+" "+(result.get()==null?"timeout":result.get())+" "+(SystemClock.elapsedRealtime()-start)+"ms wifi_"+wifi());
        runOnMainSync(()->{if(view.get()!=null){view.get().stopLoading(); view.get().destroy();}});
    }
    public void onStart(){
        try {request("xiaomi","www.mi.com");request("baidu","www.baidu.com");}
        catch(Exception e){out("failed "+e.getClass().getSimpleName());}
        finally {finish(Activity.RESULT_OK,new Bundle());}
    }
}
