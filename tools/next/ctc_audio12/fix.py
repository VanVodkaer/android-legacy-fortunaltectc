"""Adjust the Rev11 test image and the local Lineage 19.1 audio HAL sources only."""
from pathlib import Path
import re, difflib
from sdk import check, sha, digest, ROOT, AP, FSTAB

PINS={
    'audio_hw.c':'84d7e0948bad244a6ea4f07066a660ccbb755f5d69aa53dacc2b561ec8b855e9',
    'audio_extn/utils.c':'8d164de4e96245f4e9ca3df0b27386f63d62d45de4f3728c34e7cc0ee39dbeb1',
    'msm8916/platform.c':'422c9b5d72bf72f33841627a80b797dda6e12ef2762f68d395257abffa1e5f46',
    'msm8916/hw_info.c':'5eba1306bdc30097eac519c8f65e821421b288af13079c133e13f0e81b536fdc'
}
KIT='86406c43fdb805ee2a8b9098b94f4882d364a8feb494352380051c6306159e38'
SYSTEM='6afb25868eafe5f9934d15008a52bbdaccc1b3895673b845268c72ad42a8e037'

def edit(src,old,new):
    check(src.count(old)==1,'unexpected source: '+old[:44])
    return src.replace(old,new)

def scan(s):
    # Preserve real hardware identification. Discard no sound card solely because
    # its node was late in the first pass. One shared wait budget, not eight.
    start=s.index('int audio_extn_utils_get_snd_card_num()')
    end=s.index('\n}',start)+2
    fn='''int audio_extn_utils_get_snd_card_num()
{
    int attempt, card;
    int last_errno = 0;
    int opened = 0;

    for (attempt = 0; attempt <= RETRY_NUMBER; ++attempt) {
        for (card = 0; card < MAX_SND_CARD; ++card) {
            struct mixer *mixer;
            errno = 0;
            mixer = mixer_open(card);
            if (!mixer) {
                if (card == 0)
                    last_errno = errno;
                continue;
            }

            /* The name belongs to the mixer. Consume it before mixer_close. */
            const char *name = mixer_get_name(mixer);
            void *info = name && *name ? hw_info_init(name) : NULL;
            opened = 1;
            if (info) {
                hw_info_deinit(info);
                mixer_close(mixer);
                ALOGI("%s: identified card %d on pass %d",
                      __func__, card, attempt + 1);
                return card;
            }
            mixer_close(mixer);
        }
        if (attempt < RETRY_NUMBER)
            usleep(RETRY_US);
    }
    ALOGE("%s: no supported card, opened=%d card0_errno=%d",
          __func__, opened, last_errno);
    return -1;
}'''
    if '#include <errno.h>' not in s:
        s=s[:start]+'#include <errno.h>\n\n'+fn+s[end:]
    else:
        s=s[:start]+fn+s[end:]
    return s

def hw(s):
    old='''    struct hardware_info *my_data = (struct hardware_info*) hw_info;

    if(!my_data)
        free(my_data);'''
    return edit(s,old,'    free(hw_info);')

def platform(s):
    begin=s.index('void *platform_init(struct audio_device *adev)')
    first=s.index('    my_data = calloc(1, sizeof(struct platform_data));',begin)
    lookup=s.index('    snd_card_num = audio_extn_utils_get_snd_card_num();',first)
    # Retain the allocation after a real mixer is available.
    s=s[:first]+s[lookup:]
    a=s.index('    snd_card_name = mixer_get_name(adev->mixer);',begin)
    b=s.index('    update_codec_type(snd_card_name);',a)
    t=edit(s[a:b],'    snd_card_name = mixer_get_name(adev->mixer);',
           '''    snd_card_name = mixer_get_name(adev->mixer);
    if (!snd_card_name || !*snd_card_name) {
        mixer_close(adev->mixer);
        adev->mixer = NULL;
        return NULL;
    }''')
    t=edit(t,'''        ALOGE("failed to allocate platform data");
        return NULL;''','''        ALOGE("failed to allocate platform data");
        mixer_close(adev->mixer);
        adev->mixer = NULL;
        return NULL;''')
    t=edit(t,'''        free(my_data);
        return NULL;''','''        free(my_data);
        mixer_close(adev->mixer);
        adev->mixer = NULL;
        return NULL;''')
    t=edit(t,'''        ALOGE("%s: Failed to init audio route controls, aborting.",
               __func__);
        free(my_data);
        mixer_close(adev->mixer);''','''        ALOGE("%s: Failed to init audio route controls, aborting.",
               __func__);
        hw_info_deinit(my_data->hw_info);
        free(my_data);
        mixer_close(adev->mixer);
        adev->mixer = NULL;''')
    return s[:a]+t+s[b:]

def primary(s):
    s=edit(s,'''    pthread_mutex_init(&adev->lock, (const pthread_mutexattr_t *) NULL);''',
           '''    int init_result = pthread_mutex_init(&adev->lock, NULL);
    if (init_result != 0) {
        free(adev);
        adev = NULL;
        *device = NULL;
        pthread_mutex_unlock(&adev_init_lock);
        return -init_result;
    }''')
    s=edit(s,'''    adev->snd_dev_ref_cnt = calloc(SND_DEVICE_MAX, sizeof(int));
    voice_init(adev);''','''    adev->snd_dev_ref_cnt = calloc(SND_DEVICE_MAX, sizeof(int));
    if (!adev->snd_dev_ref_cnt) {
        pthread_mutex_destroy(&adev->lock);
        free(adev);
        adev = NULL;
        *device = NULL;
        pthread_mutex_unlock(&adev_init_lock);
        return -ENOMEM;
    }
    voice_init(adev);''')
    s=edit(s,'''        free(adev->snd_dev_ref_cnt);
        free(adev);
        ALOGE("%s: Failed to init platform data, aborting.", __func__);
        *device = NULL;
        pthread_mutex_unlock(&adev_init_lock);
        pthread_mutex_destroy(&adev->lock);
        return -EINVAL;''','''        ALOGE("%s: audio platform not available", __func__);
        free(adev->snd_dev_ref_cnt);
        pthread_mutex_destroy(&adev->lock);
        free(adev);
        adev = NULL;
        *device = NULL;
        pthread_mutex_unlock(&adev_init_lock);
        return -ENODEV;''')
    return s

def adjust(tree):
    parts=[]
    for (name,pin),transform in zip(PINS.items(),[primary,scan,platform,hw],strict=True):
        p=tree/ROOT/name
        check(p.resolve()==p and sha(p)==pin,name)
        old=p.read_text()
        new=transform(old)
        parts.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                                           'a/'+ROOT+'/'+name,'b/'+ROOT+'/'+name))
        p.write_text(new)
    return ''.join(parts)

def validate_mounts(fstab):
    rows=[s.split() for s in fstab.decode('ascii').splitlines() if s.strip()]
    check(len(rows)==5 and all(len(r)==5 for r in rows),'exact mount set')
    check(rows[:3]==[
        ['/dev/block/loop5','/system','ext4','ro,barrier=1,noload','wait,first_stage_mount'],
        ['/dev/block/loop6','/data','ext4','noatime,nosuid,nodev,barrier=1','wait,first_stage_mount'],
        ['/dev/block/loop7','/cache','ext4','noatime,nosuid,nodev,barrier=1','wait,first_stage_mount']],
        'loop isolation')
    for row,name,mount,mask in zip(rows[3:],['modem','apnhlos'],['/firmware-modem','/firmware'],['337','3370'],strict=True):
        check(row==['/dev/block/bootdevice/by-name/'+name, mount, 'vfat',
                    'ro,shortname=lower,uid=1000,gid=1026,dmask=227,fmask='+mask,'wait'],
              'only the two original read-only firmware paths')
    return True

def firmware(trial,base):
    check(digest(base)==FSTAB,'original board fstab')
    lines=trial.splitlines(keepends=True)
    fixed=[v for v in base.splitlines(keepends=True) if v.startswith(b'/dev/block/bootdevice/by-name/') and
           v.split()[1] in (b'/firmware-modem',b'/firmware')]
    check(len(lines)==4 and len(fixed)==2 and lines[-1]==fixed[1],'AP mount')
    out=b''.join(lines[:3]+fixed)
    validate_mounts(out)
    return out
