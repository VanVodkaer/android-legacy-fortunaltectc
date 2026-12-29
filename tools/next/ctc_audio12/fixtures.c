/* Host exercise of the exact local HAL search and failure blocks.
 * The mixer and audio-route boundary is simulated. No speaker, microphone or
 * block device is opened. The Android shared library is compiled separately.
 */
#define _DEFAULT_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define HW_INFO_ARRAY_MAX_SIZE 128
typedef int snd_device_t;
#define ALOGE(...) do { if (0) fprintf(stderr, __VA_ARGS__); } while (0)
#define ALOGW(...) ALOGE(__VA_ARGS__)
#define ALOGI(...) ALOGE(__VA_ARGS__)
#define ALOGD(...) ALOGE(__VA_ARGS__)
static size_t fixture_copy(char *to,const char *from,size_t n) {
    size_t size = strlen(from);
    if (n) {
        size_t k = size < n ? size : n-1;
        memcpy(to,from,k);
        to[k]=0;
    }
    return size;
}
#define strlcpy fixture_copy
struct mixer { unsigned index; const char *name; };
static int opened,closed,attempts,polls,stop_alloc,allocated,fail_reopen;
static int available[8];
static const char *cards[8];
static unsigned long waited;
static void *mock_calloc(size_t n,size_t m) {
    if (++allocated==stop_alloc) return NULL;
    return calloc(n,m);
}
static struct mixer *mixer_open(unsigned num) {
    assert(num < 8);
    ++attempts;
    if (polls<available[num] || available[num]<0 || (fail_reopen && opened)) {
        errno=ENOENT;
        return NULL;
    }
    struct mixer *m=malloc(sizeof(*m));
    assert(m);
    m->index=num; m->name=cards[num]; ++opened;
    return m;
}
static void mixer_close(struct mixer *m) {
    assert(m && m->index<8);
    ++closed;
    free(m);
}
static const char *mixer_get_name(const struct mixer *m) { return m->name; }
static int fake_sleep(unsigned usec) { waited+=usec; ++polls; return 0; }
#define usleep fake_sleep
/* SRC:HWINFO */
/* SRC:SCAN */
#undef usleep
struct platform_data { void *hw_info; };
struct audio_device {
    pthread_mutex_t lock;
    void *platform;
    struct mixer *mixer;
    int *snd_dev_ref_cnt;
    int snd_card;
    void *audio_route;
};
static struct audio_device *adev;
static pthread_mutex_t adev_init_lock=PTHREAD_MUTEX_INITIALIZER;
static int have_route;
static void query_platform(const char *n, char *p) {assert(n); *p=0;}
#define MIXER_XML_PATH_AUXPCM "aux"
#define SND_DEVICE_MAX 32
static int audio_extn_read_xml(struct audio_device *d,int n,const char *p,const char *a) {
    (void)d; (void)n; (void)p; (void)a;
    return -ENOSYS;
}
static void *audio_route_init(int n,const char *path) {
    (void)n; (void)path;
    return have_route ? &have_route : NULL;
}
#define calloc mock_calloc
static void *platform_init(struct audio_device *adev) {
    struct platform_data *my_data=NULL;
    int snd_card_num=0;
    const char *snd_card_name;
    char mixer_xml_path[80];
    /* SRC:PLATFORM */
    return my_data;
}
static int open_audio(void **device) {
    assert(!pthread_mutex_lock(&adev_init_lock));
    adev=calloc(1,sizeof(*adev));
    if (!adev) {pthread_mutex_unlock(&adev_init_lock); return -ENOMEM;}
    /* SRC:LOCK */
    /* SRC:COUNTERS */
    /* SRC:OPEN */
    *device=adev;
    pthread_mutex_unlock(&adev_init_lock);
    return 0;
}
#undef calloc
static void stop_audio(void) {
    struct platform_data *platform=adev->platform;
    hw_info_deinit(platform->hw_info);
    free(platform);
    mixer_close(adev->mixer);
    free(adev->snd_dev_ref_cnt);
    assert(!pthread_mutex_destroy(&adev->lock));
    free(adev);
    adev=NULL;
}
static void reset(void) {
    assert(!adev);
    opened=closed=attempts=polls=allocated=fail_reopen=waited=stop_alloc=0;
    have_route=1;
    for(int i=0;i<8;i++) {available[i]=-1;cards[i]=NULL;}
}
static void check_open(int want,int passes,int expected_result) {
    void *d=NULL;
    int got=open_audio(&d);
    assert(got==expected_result);
    assert(!pthread_mutex_trylock(&adev_init_lock));
    assert(!pthread_mutex_unlock(&adev_init_lock));
    if (!got) {assert(d==adev && adev->snd_card==want); stop_audio();}
    else assert(!adev && !d);
    assert(opened==closed && polls==passes);
    assert(waited==(unsigned long)passes*500000);
}
int main(void) {
    const char *name="msm8x16-snd-card";
    reset(); cards[0]=name; available[0]=0;
    check_open(0,0,0); assert(attempts==2);
    reset(); cards[0]=name; available[0]=3;
    check_open(0,3,0);
    reset(); cards[7]=name; available[7]=10;
    check_open(7,10,0);
    reset(); cards[0]="unrecognized"; available[0]=0;
    cards[1]=name; available[1]=0;
    check_open(1,0,0);
    reset(); check_open(-1,10,-ENODEV); assert(attempts==88);
    reset(); cards[0]="unrecognized"; available[0]=0;check_open(-1,10,-ENODEV);
    reset(); cards[0]=NULL;available[0]=0;check_open(-1,10,-ENODEV);
    reset(); cards[0]="";available[0]=0;check_open(-1,10,-ENODEV);
    reset(); cards[0]=name;available[0]=0;fail_reopen=1;check_open(-1,0,-ENODEV);
    reset(); cards[0]=name;available[0]=0;have_route=0;check_open(-1,0,-ENODEV);
    reset(); cards[0]=name;available[0]=0;stop_alloc=2;check_open(-1,0,-ENOMEM);
    reset(); cards[0]=name;available[0]=0;stop_alloc=3;check_open(-1,0,-ENODEV);
    for(int i=0;i<1000;i++) {
        reset();check_open(-1,10,-ENODEV);
        reset();cards[0]=name;available[0]=0;check_open(0,0,0);
    }
    printf("PASS 12 HAL cases, 1000 missing/ready cycles, 5 s max scheduled sleep\n");
    return 0;
}
