// SPDX-License-Identifier: Apache-2.0
// Runs as unprivileged Shell. Private unnamed socket pairs only, no daemon contact.
#include <ctype.h>
#include <fcntl.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
#include <string>
#include <cutils/sockets.h>
struct LogStop { template<typename T> LogStop& operator<<(const T&){_exit(30);} };
#define PLOG(x) LogStop()
struct Descriptor {
    std::string name_;
    struct FD { int v; int get() const {return v;} } fd_;
    void Publish() const;
};
// PUBLISH_FROM_SYSTEM_CORE_INIT
static const char* cases[]={
    "thermal-send-client","thermal-recv-client","thermal-recv-passive-client",
    "thermal-send-client2","thermal-send","thermal-send-client.foo",
    "thermal-recv--client","thermaL-recv-client","thermal-recv.passive-client",
    "thermal-send-rule","unrelated-client","wifi-vendor","abc.def",
    "plain","plain_socket"
};
static int test(int index, bool child, const char* path){
    std::string key=ANDROID_SOCKET_ENV_PREFIX;
    key+=cases[index];
    std::string norm=key;
    for(auto& c:norm)if(!isalnum((unsigned char)c))c='_';
    if(child) {
        auto normal=getenv(norm.c_str());
        auto literal=getenv(key.c_str());
        bool alias=(index<3 && EXPECT_LEGACY);
        if(!normal || ((literal!=nullptr) != (norm==key || alias)))return 14;
        if(literal && strcmp(normal,literal))return 15;
        int fd=atoi(normal);
        char ch=0;
        if(fd<3 || read(fd,&ch,1)!=1 || ch!=index+1)return 16;
        if(write(fd,&ch,1)!=1)return 17;
        return 0;
    }
    unsetenv(key.c_str());unsetenv(norm.c_str());
    int pair[2];
    if(socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair))return 10;
    Descriptor{key,{pair[0]}}.Publish();
    if(fcntl(pair[0],F_GETFD)!=0 || !(fcntl(pair[1],F_GETFD)&FD_CLOEXEC))return 11;
    char ch=index+1,back=0;
    if(write(pair[1],&ch,1)!=1)return 12;
    auto pid=fork();
    if(pid==0){
        std::string id=std::to_string(index);
        execl(path,path,id.c_str(),(char*)0);
        _exit(13);
    }
    close(pair[0]);
    int status=0;
    if(pid<1 || waitpid(pid,&status,0)!=pid || !WIFEXITED(status))return 18;
    if(WEXITSTATUS(status))return WEXITSTATUS(status);
    if(read(pair[1],&back,1)!=1 || back!=ch)return 19;
    close(pair[1]);unsetenv(key.c_str());unsetenv(norm.c_str());
    return 0;
}
int main(int argc,char** argv){
    if(getuid()!=2000||getuid()!=geteuid())return 20;
    const int n=sizeof(cases)/sizeof(*cases);
    if(argc==2){int i=atoi(argv[1]);return (i>=0&&i<n)?test(i,true,argv[0]):21;}
    if(argc!=1)return 22;
    for(int i=0;i<n;++i){
        int res=test(i,false,argv[0]);
        if(res){printf("FAIL test=%d code=%d\n",i,res);return res;}
    }
    printf("PASS mode=%d cases=%d legacy=%d controls=%d\n",EXPECT_LEGACY,n,EXPECT_LEGACY*3,n-3);
    return 0;
}
