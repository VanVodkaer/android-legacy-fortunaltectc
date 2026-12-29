/* SPDX-License-Identifier: MIT */
int main(void) {
   unsigned round=0, bad=0, pixels=0;
   const unsigned wset[]={1,2,7,16,31,32,63,64,127,128,240,319,540,544,960,1023};
   const unsigned hset[]={1,2,5,17,67,160,540,960};
   for(unsigned w=0;w<16;w++) for(unsigned h=0;h<8;h++) for(unsigned b=1;b<=4;b*=2) {
      size_t size=0;
      unsigned width=wset[w],height=hset[h], pitch=(width*b+63)&~63u;
      unsigned off=64;
      assert(ctc_layout(width,height,b,pitch,off,&size));
      assert(size==(size_t)pitch*height+off);
      int fd=memfd_create("ctc-verify",MFD_CLOEXEC|MFD_ALLOW_SEALING);
      assert(fd>=0 && !ftruncate(fd,(off_t)size));
      unsigned stride=0;
      struct sw_displaytarget *a=ctc_map_fd(fd,size,off,pitch,&stride);
      assert(a && stride==pitch);
      struct sw_displaytarget *t=ctc_map_fd(fd,size,off,pitch,&stride);
      assert(t && stride==pitch);
      assert(!ctc_map_fd(fd,size+1,off,pitch,&stride));bad++;
      close(fd);
      unsigned char *dst=ctc_access(NULL,a,PIPE_MAP_WRITE);
      const unsigned char *view=ctc_access(NULL,t,0);
      assert(dst && view && dst!=view);
      for(unsigned y=0;y<height;y++) {
         unsigned char v=(unsigned char)(y+117);
         dst[y*pitch]=v;
         dst[y*pitch+width*b-1]=v;
         assert(view[y*pitch]==v && view[y*pitch+width*b-1]==v);
         if (pitch>width*b) assert(!view[y*pitch+width*b]);
         pixels+=2;
      }
      assert(!view[-1]);
      ctc_free(NULL,a);
      assert(view[0]==117);
      ctc_free(NULL,t);
      round++;
   }
   size_t z;
#define BAD(w,h,b,s,o) do{assert(!ctc_layout(w,h,b,s,o,&z));bad++;}while(0)
   BAD(0,1,4,4,0);BAD(4,0,4,16,0);BAD(16,16,0,64,0);BAD(1,1,17,64,0);
   BAD(33,100,4,128,0);BAD(4,1,4,64,3);BAD(16385,1,1,65536,0);BAD(1,16385,1,2,0);
   BAD(16384,16384,4,65536,0);BAD(1,4096,4,0xfffffff0u,0);BAD(1,1,4,64,0xfffffff0u);
   BAD(0xffffffffu,0xffffffffu,4,0xffffffffu,0);
   unsigned s;
   assert(!ctc_map_fd(-1,1024,0,64,&s));bad++;
   int fd=memfd_create("ctc-read",MFD_CLOEXEC);
   assert(fd>=0 && !ftruncate(fd,1024));
   char buf[80];snprintf(buf,sizeof(buf),"/proc/self/fd/%d",fd);
   int rd=open(buf,O_RDONLY|O_CLOEXEC);
   assert(rd>=0);
   struct sw_displaytarget *t=ctc_map_fd(rd,1024,0,64,&s);
   assert(t && ctc_access(NULL,t,0) && !ctc_access(NULL,t,PIPE_MAP_WRITE));bad++;
   ctc_free(NULL,t);close(rd);close(fd);
   printf("PASS bits=%d roundtrips=%u boundary_bytes=%u rejected=%u\n",(int)sizeof(void*)*8,round,pixels,bad);
   return 0;
}

