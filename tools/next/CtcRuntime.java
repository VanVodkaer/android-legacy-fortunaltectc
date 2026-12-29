public final class CtcRuntime {
    public static void main(String[] args) throws Exception {
        String vm = System.getProperty("java.vm.name");
        String arch = System.getProperty("os.arch");
        String version = System.getProperty("java.vm.version");
        boolean is64 = (Boolean)Class.forName("dalvik.system.VMRuntime")
            .getMethod("is64Bit")
            .invoke(Class.forName("dalvik.system.VMRuntime").getMethod("getRuntime").invoke(null));
        int[] data = new int[2048];
        for (int i=0;i<data.length;i++) data[i]=i;
        long sum=0;
        for (int i: data) sum += i;
        if(sum!=2096128) throw new AssertionError("arithmetic");
        System.out.println("ANDROID_ART vm="+vm+" version="+version+
                " os.arch="+arch+" bits="+(is64?64:32)+" result="+sum+" PASS");
    }
}
