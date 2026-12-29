// SPDX-License-Identifier: GPL-2.0-only
// User-space fixture for the exact slot probe and report logic. No GPIO devices.
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#define EPROBE_DEFER 517
#define GPIOF_IN 1
#define THIS_MODULE NULL
#define BAD(x) do { if (x) {fprintf(stderr, "line %d\n",__LINE__);exit(2);} }while(0)
enum of_gpio_flags { OF_GPIO_ACTIVE_LOW=1 };
struct device_node { int base,pin,active,low,level,request_result; };
struct platform_device {struct {struct device_node *of_node;} dev; void *data;};
struct seq_file {void *private; char value[8];};
struct inode {void *data;};
struct file {struct seq_file content;};
struct file_operations { void *owner; int (*open)(struct inode *,struct file *);void *read,*llseek,*release; };
struct proc_dir_entry {struct inode ino;const struct file_operations *ops;};
#define seq_read NULL
#define seq_lseek NULL
#define single_release NULL
#define PDE_DATA(x) ((x)->data)
static struct device_node *active;
static struct proc_dir_entry disk;
static int create_count,requested,reads,freed,removed,full;
static int of_get_named_gpio_flags(struct device_node *np,const char *key,int index,enum of_gpio_flags *flags) {
    BAD(strcmp(key,"samsung,sim-slot") || index || np!=active);
    *flags=np->active;
    return np->base<0 ? np->base:np->base+np->pin;
}
static bool of_property_read_bool(struct device_node *n,const char *key) {
    BAD(strcmp(key,"low-is-dual") || n!=active);
    return n->low;
}
static int gpio_request_one(int pin,int mode,const char *name) {
    BAD(pin!=active->base+active->pin || mode!=GPIOF_IN || !name || requested++);
    return active->request_result;
}
static int gpio_get_value_cansleep(int pin){
    BAD(pin!=active->base+active->pin || requested!=1 || reads++);
    return active->level;
}
static void gpio_free(int pin){BAD(pin!=active->base+active->pin || reads!=1 || freed++);}
static int seq_printf(struct seq_file *s,const char *format,unsigned n){
    return snprintf(s->value,sizeof(s->value),format,n);
}
static int single_open(struct file *f,int (*show)(struct seq_file*,void *),void *p){
    f->content.private=p;
    return show(&f->content,NULL);
}
static struct proc_dir_entry *proc_create_data(const char *name,int mode,void *parent,
        const struct file_operations *fops,void *data){
    BAD(strcmp(name,"simslot_count") || mode!=0444 || parent || create_count++ || !data);
    if (full)return NULL;
    disk.ino.data=data;disk.ops=fops;return &disk;
}
static void platform_set_drvdata(struct platform_device *p,void *data){p->data=data;}
static void *platform_get_drvdata(struct platform_device *p){return p->data;}
static void proc_remove(void *p){BAD(p!=&disk || removed++);}
#include "slot_logic.h"
static void reset(struct device_node *node){
    active=node;
    create_count=requested=reads=freed=removed=full=0;
    disk.ops=NULL;disk.ino.data=NULL;
}
int main(int argc,char **argv){
    BAD(argc!=4);
    int base=atoi(argv[1]),pin=atoi(argv[2]),flag=atoi(argv[3]);
    int bases[]={base,0,32,256,512,640,736,800};
    int good=0,invalid=0,cached=0;
    for(unsigned i=0;i<sizeof(bases)/sizeof(bases[0]);i++){
        for(int mask=0;mask<4;mask++)for(int physical=0;physical<2;physical++){
            struct device_node n={bases[i],pin,mask&1,mask>>1,physical,0};
            struct platform_device device={{&n},NULL};
            reset(&n);
            BAD(ctc_slot_probe(&device)!=0 || device.data!=&disk);
            const unsigned dual=mask?physical==0:physical==1;
            const char *text=dual?"2\n":"1\n";
            // Re-reading proc must not re-request the pin or track card changes.
            n.level^=1;
            for(unsigned t=0;t<32;t++){
                struct file f={0};
                BAD(disk.ops->open(&disk.ino,&f)!=0 || strcmp(f.content.value,text));
                cached++;
            }
            BAD(requested!=1 || reads!=1 || freed!=1 || create_count!=1);
            BAD(ctc_slot_remove(&device) || device.data!=NULL || removed!=1);
            printf("%d %d %d %d %s",bases[i],pin,mask,physical,text);
            good++;
        }
        for(int test=0;test<6;test++){
            struct device_node n={bases[i],pin,flag,1,0,0};
            struct platform_device device={{&n},NULL};
            reset(&n);
            int result;
            switch(test){
            case 0:device.dev.of_node=NULL;result=-ENODEV;break;
            case 1:n.base=-EPROBE_DEFER;result=-EPROBE_DEFER;break;
            case 2:n.base=-ENOENT;result=-ENOENT;break;
            case 3:n.request_result=-EBUSY;result=-EBUSY;break;
            case 4:n.level=-EIO;result=-EIO;break;
            default:full=1;result=-ENOMEM;break;
            }
            BAD(ctc_slot_probe(&device)!=result || device.data || disk.ops);
            BAD(reads!=(test>=4) || freed!=reads || requested!=(test>=3));
            printf("%d failure %d %d\n",bases[i],test,result);
            invalid++;
        }
    }
    fprintf(stderr,"bits=%zu valid=%d repeated=%d unavailable=%d\n",8*sizeof(void*),good,cached,invalid);
    return 0;
}
