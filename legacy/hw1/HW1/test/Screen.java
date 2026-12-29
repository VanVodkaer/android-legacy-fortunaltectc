package org.ctclab.interfacecheck;
import android.graphics.SurfaceTexture;
import android.opengl.GLES11Ext;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Surface;
import static android.opengl.GLES20.*;
import static org.ctclab.interfacecheck.Frames.require;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

/** One synthetic YUV -> external texture -> RGB readback per video frame. */
final class Screen implements AutoCloseable {
    private final Frames.EGL e=new Frames.EGL(null);
    private final int[] texture=new int[1];
    private final int ext=GLES11Ext.GL_TEXTURE_EXTERNAL_OES;
    private final HandlerThread handler=new HandlerThread("ctc-notify");
    private final Semaphore arrival=new Semaphore(0);
    private final SurfaceTexture st;
    final Surface output;
    private final int prog;
    private final ByteBuffer pixel=ByteBuffer.allocateDirect(4);
    private final FloatBuffer rect=ByteBuffer.allocateDirect(32).order(ByteOrder.nativeOrder()).asFloatBuffer();
    int matches,distinct,timestamps,marks;
    long last=-1;
    private static int shader(int type,String text){
        int s=glCreateShader(type);glShaderSource(s,text);glCompileShader(s);
        int[] ok={0};glGetShaderiv(s,GL_COMPILE_STATUS,ok,0);require(ok[0]==GL_TRUE);
        return s;
    }
    Screen(int w,int h) {
        glGenTextures(1,texture,0);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(ext,texture[0]);
        glTexParameteri(ext,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(ext,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(ext,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(ext,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        int a=shader(GL_VERTEX_SHADER,"attribute vec2 p; void main(){gl_Position=vec4(p,0.0,1.0);}");
        int b=shader(GL_FRAGMENT_SHADER,"#extension GL_OES_EGL_image_external : require\nprecision mediump float; uniform samplerExternalOES tex; void main(){gl_FragColor=texture2D(tex,vec2(0.5,0.5));}");
        prog=glCreateProgram();glAttachShader(prog,a);glAttachShader(prog,b);glLinkProgram(prog);
        int[] ok={0};glGetProgramiv(prog,GL_LINK_STATUS,ok,0);require(ok[0]==GL_TRUE);
        glDeleteShader(a);glDeleteShader(b);glUseProgram(prog);
        glUniform1i(glGetUniformLocation(prog,"tex"),0);
        rect.put(new float[]{-1,-1,1,-1,-1,1,1,1});rect.position(0);
        int idx=glGetAttribLocation(prog,"p");require(idx>=0);
        glEnableVertexAttribArray(idx);glVertexAttribPointer(idx,2,GL_FLOAT,false,0,rect);
        glViewport(0,0,64,64);require(glGetError()==GL_NO_ERROR);
        st=new SurfaceTexture(texture[0]);st.setDefaultBufferSize(w,h);
        handler.start();
        st.setOnFrameAvailableListener(a1->arrival.release(),new Handler(handler.getLooper()));
        output=new Surface(st);
    }
    void consume(int n,long us) throws Exception{
        require(arrival.tryAcquire(1800,TimeUnit.MILLISECONDS));
        st.updateTexImage();long stamp=st.getTimestamp();
        if(stamp>last)distinct++;
        if(stamp==us*1000L)timestamps++;
        last=stamp;
        glBindTexture(ext,texture[0]);
        glDrawArrays(GL_TRIANGLE_STRIP,0,4);pixel.clear();
        glReadPixels(31,31,1,1,GL_RGBA,GL_UNSIGNED_BYTE,pixel);
        require(glGetError()==GL_NO_ERROR);
        int r=pixel.get(0)&255,g=pixel.get(1)&255,b=pixel.get(2)&255;
        if(g<65 && ((n&1)==0?r>=187&&b<65:b>=187&&r<65))marks++;
        if(Math.abs(r-((n&1)==0?255:26))<=42 && Math.abs(g-(n%4)*56)<=42 && Math.abs(b-(n%3)*76)<=42)matches++;
    }
    public void close(){
        output.release();st.setOnFrameAvailableListener(null);st.release();handler.quitSafely();
        glDeleteProgram(prog);glDeleteTextures(1,texture,0);e.close();
    }
}
