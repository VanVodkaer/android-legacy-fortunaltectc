package org.ctclab.bits;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;

/** Runtime shared by the arm64 APK activity and its private offline console. */
public final class Engine {
    private static native int width();
    private static native int info(long value);
    private static native long reverse(long value);
    private static final String alphabet = "0123456789ABCDEF";
    static String hex(long value) {
        char[] out = new char[16];
        for (int n=15;n>=0;n--,value>>>=4) out[n] = alphabet.charAt(((int)value)&15);
        return new String(out);
    }
    static void start(boolean embedded) {
        if(embedded) System.load("/system/lib64/libweichi.so");
        else System.loadLibrary("weichi");
        if(width()!=64 || !"aarch64".equals(System.getProperty("os.arch")) ||
            !"Dalvik".equals(System.getProperty("java.vm.name")) ||
            info(0)!=0 || info(-1L)!=0x4040 || info(Long.MIN_VALUE)!=0x4001 ||
            reverse(1)!=Long.MIN_VALUE || reverse(0x0123456789abcdefL)!=0xf7b3d591e6a2c480L ||
            !answer("3 D 4294967296").equals("OK 3 0000000100000000 4294967296 1 33 0000000080000000") ||
            !answer("2 H FFFFFFFFFFFFFFFF").startsWith("OK 2 FFFFFFFFFFFFFFFF 18446744073709551615 64 64 ") ||
            !answer("1 D 18446744073709551616").equals("ERR 1"))
            throw new IllegalStateException("ARM64 self-test failed");
    }
    static String answer(String line) {
        if(line==null || line.length()>38)return "ERR 0";
        int a=line.indexOf(' ');
        if(a<1 || a>8 || line.length()<=a+3 || line.charAt(a+2)!=' ')return "ERR 0";
        String id=line.substring(0,a);
        for(int i=0;i<a;i++)if(line.charAt(i)<'0' || line.charAt(i)>'9')return "ERR 0";
        String bad="ERR "+id;
        int base=line.charAt(a+1)=='D'?10:(line.charAt(a+1)=='H'?16:0);
        String number=line.substring(a+3);
        if(base==0 || number.length()>(base==10?20:16))return bad;
        for(int i=0;i<number.length();i++) {
            int digit=alphabet.indexOf(number.charAt(i));
            if(digit<0 || digit>=base)return bad;
        }
        long value;
        try { value=Long.parseUnsignedLong(number,base); }
        catch(NumberFormatException e){return bad;}
        int flags=info(value);
        return "OK "+id+" "+hex(value)+" "+Long.toUnsignedString(value)+" "+(flags&255)+" "+
            (flags>>>8)+" "+hex(reverse(value));
    }
    private static void send(String line) {
        PrintStream out=System.out;
        out.println("WEICHI "+line);
        out.flush();
    }
    public static void main(String[] args) throws Exception {
        if(args.length!=0)throw new IllegalArgumentException();
        start(true);
        send("READY os="+System.getProperty("os.arch")+" vm="+System.getProperty("java.vm.name")+" jni="+width());
        BufferedReader in=new BufferedReader(new InputStreamReader(System.in,"US-ASCII"),128);
        for(int i=0;i<4096;i++){
            String line=in.readLine();
            if(line==null || line.equals("QUIT"))break;
            send(answer(line));
        }
        send("BYE");
    }
}
