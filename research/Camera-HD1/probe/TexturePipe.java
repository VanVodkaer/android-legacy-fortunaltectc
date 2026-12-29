// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.graphics.SurfaceTexture;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLExt;
import android.opengl.EGLSurface;
import android.opengl.GLES11Ext;
import android.opengl.GLES20;
import android.view.Surface;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;

import static org.ctclab.hdsurface.Metrics.require;

/** Only the worker thread owns this EGL context. No display surface or pixel readback. */
final class TexturePipe implements AutoCloseable {
    private static final int RECORDABLE_ANDROID = 0x3142;
    private static final int OES = GLES11Ext.GL_TEXTURE_EXTERNAL_OES;
    private EGLDisplay display = EGL14.EGL_NO_DISPLAY;
    private EGLContext context = EGL14.EGL_NO_CONTEXT;
    private EGLSurface window = EGL14.EGL_NO_SURFACE;
    private final float[] matrix = new float[16];
    private final FloatBuffer xy = ByteBuffer.allocateDirect(32).order(ByteOrder.nativeOrder())
        .asFloatBuffer();
    private final int[] tex = new int[1];
    private int matrixLocation, program;
    SurfaceTexture input;

    void open(Surface encoder, int w, int h) {
        display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
        int[] value = new int[2];
        require(display != EGL14.EGL_NO_DISPLAY &&
            EGL14.eglInitialize(display, value, 0, value, 1), "egl_init");
        int[] attrs = {
            EGL14.EGL_RED_SIZE,8, EGL14.EGL_GREEN_SIZE,8, EGL14.EGL_BLUE_SIZE,8,
            EGL14.EGL_RENDERABLE_TYPE,EGL14.EGL_OPENGL_ES2_BIT,
            EGL14.EGL_SURFACE_TYPE,EGL14.EGL_WINDOW_BIT,
            RECORDABLE_ANDROID,1, EGL14.EGL_NONE
        };
        EGLConfig[] cfg = new EGLConfig[1];
        require(EGL14.eglChooseConfig(display, attrs, 0, cfg, 0, 1, value, 0)
            && value[0] == 1 && cfg[0] != null, "egl_recordable_config");
        context = EGL14.eglCreateContext(display, cfg[0], EGL14.EGL_NO_CONTEXT,
            new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE}, 0);
        require(context != EGL14.EGL_NO_CONTEXT, "egl_context");
        window = EGL14.eglCreateWindowSurface(display, cfg[0], encoder,
            new int[]{EGL14.EGL_NONE}, 0);
        require(window != EGL14.EGL_NO_SURFACE &&
            EGL14.eglMakeCurrent(display, window, window, context), "egl_input_window");
        require(EGL14.eglQuerySurface(display, window, EGL14.EGL_WIDTH, value, 0) &&
            EGL14.eglQuerySurface(display, window, EGL14.EGL_HEIGHT, value, 1) &&
            value[0] == w && value[1] == h, "egl_dimension_mismatch");
        GLES20.glViewport(0, 0, w, h);
        // Both stages must agree on the precision of the linked varying.
        int[] precision = new int[1];
        GLES20.glGetShaderPrecisionFormat(GLES20.GL_FRAGMENT_SHADER, GLES20.GL_HIGH_FLOAT,
            value, 0, precision, 0);
        String uv = "varying " + (precision[0] > 0 ? "highp" : "mediump") + " vec2 uv;";
        int vs = shader(GLES20.GL_VERTEX_SHADER,
            "attribute vec2 pos; uniform mat4 matrix;" + uv +
            "void main(){gl_Position=vec4(pos,0.,1.);uv=(matrix*vec4(pos*.5+.5,0.,1.)).xy;}");
        int fs = shader(GLES20.GL_FRAGMENT_SHADER,
            "#extension GL_OES_EGL_image_external : require\n" +
            "precision mediump float;" + uv + "uniform samplerExternalOES source;" +
            "void main(){gl_FragColor=texture2D(source,uv);}");
        program = GLES20.glCreateProgram();
        GLES20.glAttachShader(program, vs);
        GLES20.glAttachShader(program, fs);
        GLES20.glLinkProgram(program);
        GLES20.glGetProgramiv(program, GLES20.GL_LINK_STATUS, value, 0);
        GLES20.glDeleteShader(vs);
        GLES20.glDeleteShader(fs);
        require(value[0] == GLES20.GL_TRUE, "gl_link");
        GLES20.glUseProgram(program);
        matrixLocation = GLES20.glGetUniformLocation(program, "matrix");
        int pos = GLES20.glGetAttribLocation(program, "pos");
        int source = GLES20.glGetUniformLocation(program, "source");
        require(matrixLocation >= 0 && pos >= 0 && source >= 0, "gl_shader_locations");
        xy.put(new float[]{-1,-1, 1,-1, -1,1, 1,1}).position(0);
        GLES20.glVertexAttribPointer(pos, 2, GLES20.GL_FLOAT, false, 0, xy);
        GLES20.glEnableVertexAttribArray(pos);
        GLES20.glUniform1i(source, 0);
        GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
        GLES20.glGenTextures(1, tex, 0);
        GLES20.glBindTexture(OES, tex[0]);
        GLES20.glTexParameteri(OES, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_NEAREST);
        GLES20.glTexParameteri(OES, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_NEAREST);
        GLES20.glTexParameteri(OES, GLES20.GL_TEXTURE_WRAP_S, GLES20.GL_CLAMP_TO_EDGE);
        GLES20.glTexParameteri(OES, GLES20.GL_TEXTURE_WRAP_T, GLES20.GL_CLAMP_TO_EDGE);
        require(tex[0] != 0 && GLES20.glGetError() == GLES20.GL_NO_ERROR, "gl_init");
        input = new SurfaceTexture(tex[0]);
        input.setDefaultBufferSize(w, h);
    }

    private static int shader(int type, String source) {
        int shader = GLES20.glCreateShader(type);
        GLES20.glShaderSource(shader, source);
        GLES20.glCompileShader(shader);
        int[] ok = new int[1];
        GLES20.glGetShaderiv(shader, GLES20.GL_COMPILE_STATUS, ok, 0);
        require(ok[0] == GLES20.GL_TRUE, "gl_compile");
        return shader;
    }

    long acquire() {
        input.updateTexImage();
        input.getTransformMatrix(matrix);
        // Only a full-frame, landscape buffer. Small HAL padding is possible.
        require(Math.abs(matrix[1]) < .001f && Math.abs(matrix[4]) < .001f &&
            axis(matrix[0], matrix[12]) && axis(matrix[5], matrix[13]), "texture_crop_or_rotation");
        return input.getTimestamp();
    }

    private static boolean axis(float scale, float offset) {
        return Math.abs(scale) >= .97f && Math.abs(scale) <= 1.001f &&
            Math.min(offset, offset + scale) >= -.001f && Math.max(offset, offset + scale) <= 1.001f;
    }

    String transform() {
        return "sx=" + matrix[0] + " sy=" + matrix[5] + " tx=" + matrix[12] + " ty=" + matrix[13];
    }

    void submit(long relativeNs) {
        GLES20.glUniformMatrix4fv(matrixLocation, 1, false, matrix, 0);
        GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
        require(GLES20.glGetError() == GLES20.GL_NO_ERROR, "gl_draw");
        require(EGLExt.eglPresentationTimeANDROID(display, window, relativeNs), "egl_pts");
        require(EGL14.eglSwapBuffers(display, window), "egl_swap");
    }

    @Override public void close() {
        if (input != null) {
            input.setOnFrameAvailableListener(null);
            input.release();
            input = null;
        }
        if (display == EGL14.EGL_NO_DISPLAY) return;
        if (context != EGL14.EGL_NO_CONTEXT && context.equals(EGL14.eglGetCurrentContext())) {
            if (program != 0) GLES20.glDeleteProgram(program);
            if (tex[0] != 0) GLES20.glDeleteTextures(1, tex, 0);
            EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE,
                    EGL14.EGL_NO_CONTEXT);
        }
        if (window != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, window);
        if (context != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, context);
        EGL14.eglReleaseThread();
        EGL14.eglTerminate(display);
        display = EGL14.EGL_NO_DISPLAY;
    }
}
