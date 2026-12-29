// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.graphics.SurfaceTexture;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES11Ext;
import android.opengl.GLES20;
import static org.ctclab.hdsurface.Metrics.require;

/** Drain only the independent HAL preview queue. No draw calls or encoder Surface. */
final class Drain implements AutoCloseable {
    private EGLDisplay display = EGL14.EGL_NO_DISPLAY;
    private EGLContext context = EGL14.EGL_NO_CONTEXT;
    private EGLSurface surface = EGL14.EGL_NO_SURFACE;
    private final int[] tex = new int[1];
    SurfaceTexture input;

    void open(int w, int h) {
        int[] count = new int[2];
        display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
        require(display != EGL14.EGL_NO_DISPLAY && EGL14.eglInitialize(display, count, 0, count, 1),
            "egl_init");
        EGLConfig[] cfg = new EGLConfig[1];
        int[] attrs = {EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8,
            EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
            EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT, EGL14.EGL_NONE};
        require(EGL14.eglChooseConfig(display, attrs, 0, cfg, 0, 1, count, 0)
            && count[0] == 1 && cfg[0] != null, "egl_config");
        context = EGL14.eglCreateContext(display, cfg[0], EGL14.EGL_NO_CONTEXT,
            new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE}, 0);
        require(context != EGL14.EGL_NO_CONTEXT, "egl_context");
        surface = EGL14.eglCreatePbufferSurface(display, cfg[0], new int[]{
            EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE}, 0);
        require(surface != EGL14.EGL_NO_SURFACE &&
            EGL14.eglMakeCurrent(display, surface, surface, context), "egl_preview");
        int target = GLES11Ext.GL_TEXTURE_EXTERNAL_OES;
        GLES20.glGenTextures(1, tex, 0);
        GLES20.glBindTexture(target, tex[0]);
        GLES20.glTexParameteri(target, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_NEAREST);
        GLES20.glTexParameteri(target, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_NEAREST);
        require(tex[0] != 0 && GLES20.glGetError() == GLES20.GL_NO_ERROR, "gl_init");
        input = new SurfaceTexture(tex[0]);
        input.setDefaultBufferSize(w, h);
    }

    @Override public void close() {
        if (input != null) {
            input.setOnFrameAvailableListener(null);
            input.release();
        }
        if (tex[0] != 0) GLES20.glDeleteTextures(1, tex, 0);
        if (display != EGL14.EGL_NO_DISPLAY) {
            EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE,
                EGL14.EGL_NO_CONTEXT);
            if (surface != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, surface);
            if (context != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, context);
            EGL14.eglReleaseThread();
            EGL14.eglTerminate(display);
        }
    }
}
