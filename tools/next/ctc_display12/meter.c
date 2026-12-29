// SPDX-License-Identifier: Apache-2.0
// Single-purpose read-only light HAL companion for a timed diagnostic boot.
// Reports only monotonic seconds, two LED levels (-errno on error) and a count.
// No IPC, command line, device writes, files on /data, or network.
#include <android/log.h>
#include <errno.h>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>

static int value(const char *p) {
    char buf[10];
    int fd=open(p,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0) return -errno;
    ssize_t len=read(fd,buf,sizeof(buf));
    int error=errno;
    close(fd);
    if(len<0) return -error;
    if(len>0 && buf[len-1]=='\n') --len;
    if(len<1 || len>3) return -EINVAL;
    int out=0;
    for(int i=0;i<len;++i) {
        if(buf[i]<'0'||buf[i]>'9') return -EINVAL;
        out=out*10+(buf[i]-'0');
    }
    return out>255 ? -ERANGE : out;
}
int main(void) {
    int last=-1000;
    for(int i=0;i<460;i++){
        struct timespec t;
        if(clock_gettime(CLOCK_BOOTTIME,&t)!=0) return 2;
        int current=value("/sys/class/leds/lcd-backlight/brightness");
        if(!i || current!=last || !(i%4)) {
            int maximum=value("/sys/class/leds/lcd-backlight/max_brightness");
            __android_log_print(ANDROID_LOG_INFO,"CtcPanel","led %d %d %d %d",
                (int)t.tv_sec,current,maximum,i);
            last=current;
        }
        sleep(1);
    }
    return 0;
}
