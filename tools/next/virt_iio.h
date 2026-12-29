/* SPDX-License-Identifier: GPL-2.0-only */
/* Only used in the standalone QEMU build with a private, in-memory I2C bus. */
static void iio_read_value(const char *name, char result[192])
{
    FILE *f=fopen(name,"r");
    if(!f)die(name);
    if(!fgets(result,192,f))die("IIO read");
    fclose(f);
    result[strcspn(result,"\n")]=0;
}
static void iio_write_value(const char *name, const char *v)
{
    int fd=open(name,O_WRONLY|O_CLOEXEC);
    if(fd<0)die(name);
    if(write(fd,v,strlen(v))!=(ssize_t)strlen(v))die("IIO write to memory adapter");
    close(fd);
}
static void iio_test(void)
{
    const char *bus="/sys/bus/iio/devices";
    char base[260],parent[192],s[192],path[90];
    int present=0;
    for(int i=0;i<8;i++) {
        snprintf(base,sizeof base,"%s/iio:device%d",bus,i);
        if(chdir(base))continue;
        if(access("../../name",R_OK)||access("name",R_OK))continue;
        iio_read_value("../../name",parent);
        iio_read_value("name",s);
        if(!strcmp(parent,"CTC-memory-only-IIO-test")&&!strcmp(s,"k2hh")){
            present=1;break;
        }
    }
    if(!present){errno=ENODEV;die("No K2HH on memory-only test adapter");}
    const int sample[]={16384,-8192,4096};
    for(int i=0;i<3;i++){
        snprintf(path,sizeof path,"in_accel_%c_raw",'x'+i);
        iio_read_value(path,s);
        if(atoi(s)!=sample[i]){printf("unexpected IIO value %s %s\n",path,s);die("IIO raw");}
    }
    char scales[192],values[3][24];
    iio_read_value("in_accel_scale_available",scales);
    printf("IIO_K2HH samples=16384,-8192,4096 scales=%s\n",scales);
    if(sscanf(scales,"%23s %23s %23s",values[0],values[1],values[2])!=3)die("IIO scales");
    const int micro[]={598,1196,2392};
    for(int i=0;i<3;i++){
        if(abs((int)(atof(values[i])*1000000.0+0.5)-micro[i])>1)die("IIO sensitivity");
        iio_write_value("in_accel_x_scale",values[i]);
        iio_read_value("in_accel_x_scale",s);
        if(strcmp(s,values[i]))die("IIO scale readback");
    }
    iio_write_value("in_accel_x_scale",values[0]);
    iio_write_value("sampling_frequency","100");
    iio_read_value("sampling_frequency",s);
    if(atoi(s)!=100)die("IIO sampling rate");
    puts("IIO_K2HH raw=3 scale=3 rate=100 PASS");
    if(chdir("/"))die("restore guest root");
}

