/* Android network policy integration tests. Only included in the PID 1 test
 * initramfs, with a read-only virtual system disk. Traffic never leaves lo. */
#include <grp.h>
#include <sys/time.h>
static int test_uid(unsigned uid,int useInet,int is6,int want) {
    pid_t p=fork();
    if(p<0)die("test fork");
    if(!p) {
        alarm(4);
        gid_t inet=3003;
        if(setgroups(useInet?1:0,&inet)||setgid(uid)||setuid(uid))_exit(100);
        const int af=is6 ? AF_INET6 : AF_INET;
        int s=socket(af,SOCK_DGRAM|SOCK_CLOEXEC,0);
        if(s<0)_exit(errno==EACCES || errno==EPERM ? 10 : 101);
        struct sockaddr_storage a;
        memset(&a,0,sizeof a);
        socklen_t n;
        if(is6) {
            struct sockaddr_in6 *v=(struct sockaddr_in6 *)&a;
            v->sin6_family=af;v->sin6_addr=in6addr_loopback;n=sizeof *v;
        } else {
            struct sockaddr_in *v=(struct sockaddr_in *)&a;
            v->sin_family=af;v->sin_addr.s_addr=htonl(INADDR_LOOPBACK);n=sizeof *v;
        }
        if(bind(s,(struct sockaddr *)&a,n)||getsockname(s,(struct sockaddr *)&a,&n))_exit(102);
        if(sendto(s,"ctc",3,0,(struct sockaddr *)&a,n)!=3)
            _exit(errno==EACCES||errno==EPERM||errno==ECONNREFUSED?11:103);
        struct pollfd wait={.fd=s,.events=POLLIN};
        if(poll(&wait,1,500)!=1)_exit(104);
        char message[4];
        if(recv(s,message,sizeof message,0)!=3||memcmp(message,"ctc",3))_exit(105);
        close(s);
        _exit(0);
    }
    int st;
    if(waitpid(p,&st,0)!=p)die("test wait");
    const int got=WIFEXITED(st)?WEXITSTATUS(st):255;
    printf("POLICY v%d uid=%u inet=%d expected=%d actual=%d %s\n",is6?6:4,uid,useInet,want,got,
           want==got?"PASS":"FAIL");
    return got!=want;
}
static void apply_rules(int arch,const char *name){
    char cmd[320];
    snprintf(cmd,sizeof cmd,
             "cd /data/local/tmp/ctc && /system/bin/iptables-restore -n < %s && "
             "/system/bin/ip6tables-restore -n < %s",name,name);
    char *argv[]={"/system/bin/sh","-c",cmd,NULL};
    printf("APPLY %s\n",name);
    if(run(argv,arch))die("Android iptables-restore");
}
static int test_policy(int arch) {
    directory("/g/data/local/tmp/ctc");
    const char *sets[]={"base","account","ingress","metered","saver","reset",NULL};
    for(int n=0;sets[n];n++){
        char from[96],to[146],buf[8192];
        snprintf(from,sizeof from,"/ctc/%s",sets[n]);
        snprintf(to,sizeof to,"/g/data/local/tmp/ctc/%s",sets[n]);
        int fi=open(from,O_RDONLY|O_CLOEXEC);
        int fo=open(to,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0444);
        if(fi<0||fo<0)die("policies");
        ssize_t count;
        while((count=read(fi,buf,sizeof buf))>0)if(write(fo,buf,count)!=count)die("stage policy");
        if(count<0)die("read policy");
        close(fi);close(fo);
    }
    apply_rules(arch,"base");apply_rules(arch,"account");
    aosp_legacy();
    int r=0;
    for(int i=0;i<2;i++) {
        r|=test_uid(10108,0,i,10);
        r|=test_uid(10105,1,i,0);
    }
    apply_rules(arch,"ingress");
    apply_rules(arch,"metered");apply_rules(arch,"metered");
    apply_rules(arch,"saver");
    for(int i=0;i<2;i++) {
        r|=test_uid(10105,1,i,11);
        r|=test_uid(10106,1,i,0);
        r|=test_uid(10107,1,i,11);
    }
    apply_rules(arch,"reset");
    for(int i=0;i<2;i++) {
        r|=test_uid(10105,1,i,0);
        r|=test_uid(10107,1,i,0);
    }
    FILE *stats=fopen("/proc/net/xt_qtaguid/stats","r");
    char line[768],iface[32];unsigned idx,uid,set;
    unsigned long long tag,rx,rp,tx,tp;
    int metered=0,tagged=0;
    if(!stats)die("qtaguid stats");
    while(fgets(line,sizeof line,stats)) {
        if(sscanf(line,"%u %31s %llx %u %u %llu %llu %llu %llu",
                &idx,iface,&tag,&uid,&set,&rx,&rp,&tx,&tp)!=9||strcmp(iface,"lo"))continue;
        if(uid==10106&&rp>0&&tp>0)metered++;
        if(uid==0&&tag==(1ULL<<32)&&rp>0&&tp>0)tagged++;
    }
    fclose(stats);
    printf("ACCOUNTED uid=%d tagged=%d\n",metered,tagged);
    r|=(!metered||!tagged);
    printf("ANDROID_RULES unprivileged=2 loopback=12 %s\n",r?"FAIL":"PASS");
    return r;
}

