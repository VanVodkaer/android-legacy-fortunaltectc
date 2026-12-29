"""Produce and check a synthetic MP4 for decoder throughput and pacing measurements."""
import av,hashlib,sys,subprocess as sp
from pathlib import Path
from fractions import Fraction
def create(path):
    filters=("testsrc2=size=1280x720:rate=30:duration=8,noise=alls=9:allf=t+u:all_seed=1139,"
       "drawbox=x=598:y=318:w=84:h=84:color=blue:t=fill,"
       "drawbox=x=598:y=318:w=84:h=84:color=red:t=fill:enable='not(mod(n,2))'")
    if path.exists():raise ValueError(path)
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-f','lavfi','-i',filters,
        '-an','-pix_fmt','yuv420p','-f','rawvideo','-']
    with sp.Popen(cmd,stdout=sp.PIPE) as p,av.open(str(path),mode='w',format='mp4') as out:
        st=out.add_stream('libx264',rate=30)
        st.width=1280;st.height=720;st.pix_fmt='yuv420p';st.bit_rate=4000000
        st.options={'preset':'fast','threads':'4','profile':'high','level':'3.1','x264-params':'keyint=60:min-keyint=60:scenecut=0:bframes=3:ref=3:vbv-maxrate=5000:vbv-bufsize=6000'}
        for n in range(240):
            f=av.VideoFrame(1280,720,'yuv420p')
            for plane in f.planes:plane.update(p.stdout.read(plane.buffer_size))
            f.pts=n
            f.time_base=Fraction(1,30)
            for pkt in st.encode(f):out.mux(pkt)
        for pkt in st.encode():out.mux(pkt)
        if p.wait()!=0:raise RuntimeError('ffmpeg')
def verify(path):
    with av.open(str(path)) as inp:
        stream=inp.streams.video[0]
        a=[(f.pts*f.time_base,f.to_ndarray(format='rgb24')[360,640].tolist()) for f in inp.decode(video=0)]
        if len(a)!=240 or stream.profile!='High' or not stream.codec_context.has_b_frames:raise ValueError('video')
        for n,(t,x) in enumerate(a):
            if t!=Fraction(n,30) or not ((x[0]>185 and x[2]<75) if n%2==0 else (x[2]>185 and x[0]<75)):raise ValueError((n,t,x))
        print('PASS',len(a),stream.profile,'B-frames',stream.codec_context.has_b_frames,stream.bit_rate,path.stat().st_size,hashlib.sha256(path.read_bytes()).hexdigest())
if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)>2 and sys.argv[2]=='make':create(path)
    verify(path)
