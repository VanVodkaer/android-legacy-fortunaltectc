/* SPDX-License-Identifier: GPL-2.0-only */
/* Standalone userspace support for pure data conversion functions.
 * No hardware access. The only system calls are stdout and exit. */
typedef __SIZE_TYPE__ st;
void *memcpy(void *d, const void *s, st n)
{
	unsigned char *out=d; const unsigned char *in=s;
	for (;n;n--) *out++=*in++;
	return d;
}
void *memset(void *d, int value, st n)
{
	unsigned char *out=d;
	for (;n;n--) *out++=value;
	return d;
}
void __memzero(void *d, st n){memset(d,0,n);}
int memcmp(const void *a,const void *b,st n)
{
	const unsigned char *p=a,*q=b;
	for(;n;n--,++p,++q) if (*p!=*q) return *p-*q;
	return 0;
}
#ifdef __aarch64__
#define SYS_WRITE 64
#define SYS_EXIT 93
#define R0 "x0"
#define R1 "x1"
#define R2 "x2"
#define Rn "x8"
#else
#define SYS_WRITE 4
#define SYS_EXIT 1
#define R0 "r0"
#define R1 "r1"
#define R2 "r2"
#define Rn "r7"
#endif
static long sys(long n, long a, long b, long c)
{
	register long x asm(R0)=a;
	register long y asm(R1)=b;
	register long z asm(R2)=c;
	register long call asm(Rn)=n;
	asm volatile("svc #0" : "+r"(x) : "r"(y),"r"(z),"r"(call) : "cc","memory");
	return x;
}
extern int ctc_vectors(unsigned char *output);
static unsigned char result[1024*1024] __attribute__((aligned(16)));
void _start(void)
{
	int n=ctc_vectors(result),i=0;
	if (n<=0 || n>(int)sizeof(result)) sys(SYS_EXIT,n<0 ? -n : 1,0,0);
	while(i<n) {
		long w=sys(SYS_WRITE,1,(long)(result+i),n-i);
		if(w<=0)sys(SYS_EXIT,99,0,0);
		i+=w;
	}
	sys(SYS_EXIT,0,0,0);
	__builtin_unreachable();
}

