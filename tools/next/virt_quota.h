/* SPDX-License-Identifier: GPL-2.0-only */
/* Android quota2 ABI check in the ARM64 no-network guest. Use loopback only. */
static int guest_quota_rule(int arch, int v6, int add)
{
    char line[260];
    snprintf(line,sizeof line,"/system/bin/%s -w 2 -t filter -%c OUTPUT -o lo -p udp -m quota2 --name ctc_test_%d --quota 8192 -j RETURN",
             v6?"ip6tables":"iptables",add?'A':'D',v6?6:4);
    char *args[]={"/system/bin/sh","-c",line,NULL};
    return run(args,arch);
}
static int guest_quota_value(int v6)
{
    char path[100];
    snprintf(path,sizeof path,"/proc/net/xt_quota/ctc_test_%d",v6?6:4);
    FILE *f=fopen(path,"r");
    if(!f)return -1;
    int value=0,r=fscanf(f,"%d",&value);
    fclose(f);return r==1?value:-1;
}
static int guest_quota_test(int arch)
{
    struct ifreq ifr={.ifr_name="lo"};
    int fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
    if(fd<0||ioctl(fd,SIOCGIFFLAGS,&ifr)<0)die("lo flags");
    ifr.ifr_flags|=IFF_UP;
    if(ioctl(fd,SIOCSIFFLAGS,&ifr)<0)die("lo up");
    close(fd);
    for(int v6=0;v6<=1;v6++) {
        if(guest_quota_rule(arch,v6,1))return 1;
        int before=guest_quota_value(v6);
        int af=v6?AF_INET6:AF_INET;
        int s=socket(af,SOCK_DGRAM|SOCK_CLOEXEC,0);
        if(s<0)die("quota socket");
        struct sockaddr_storage a;
        memset(&a,0,sizeof a);
        socklen_t n;
        if(v6){
            struct sockaddr_in6 *b=(void*)&a;
            b->sin6_family=af;b->sin6_addr=in6addr_loopback;n=sizeof(*b);
        } else {
            struct sockaddr_in *b=(void*)&a;
            b->sin_family=af;b->sin_addr.s_addr=htonl(INADDR_LOOPBACK);n=sizeof(*b);
        }
        if(bind(s,(struct sockaddr*)&a,n)||getsockname(s,(struct sockaddr*)&a,&n))die("quota local bind");
        if(sendto(s,"CTC",3,0,(struct sockaddr*)&a,n)!=3)die("quota local send");
        struct pollfd pf={.fd=s,.events=POLLIN};
        if(poll(&pf,1,1000)!=1)die("quota local poll");
        char data[4];
        if(recv(s,data,sizeof data,0)!=3||memcmp(data,"CTC",3))die("quota local recv");
        close(s);
        int after=guest_quota_value(v6);
        if(guest_quota_rule(arch,v6,0))return 1;
        int removed=guest_quota_value(v6)==-1;
        printf("QUOTA2 arch=%d ipv%d before=%d after=%d diff=%d removed=%d\n",arch,v6?6:4,before,after,before-after,removed);
        if(before!=8192||before-after!=(v6?51:31)||!removed)return 1;
    }
    return 0;
}

