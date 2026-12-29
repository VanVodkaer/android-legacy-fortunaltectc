"""Local Windows/Linux viewer for the offline CTC virtual device."""
from pathlib import Path
import queue,sys,os,time,tkinter as tk
from tkinter import font as tkfont
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bridge import Reader
from frame import compact_frame
bg='#f1f4f3';ink='#173433';sub='#536d6d';teal='#086459';soft='#d3e7df'
dark='#0d201f';mint='#a9e3d0'
stages={
'verify':(1,'核对系统和内核文件'),'disk':(2,'创建一次性数据盘'),'start':(3,'准备虚拟硬件'),
'kernel':(4,'启动 ARM64 内核'),'gpu':(5,'连接竖屏与触控'),'art':(6,'加载系统服务'),
'system':(7,'准备 Android 运行时'),'booted':(8,'正在进入桌面'),
'volume-wait':(9,'正在挂载虚拟共享存储'),'volume-retry':(9,'首次挂载超时，等待系统重试'),
'volume-ok':(10,'虚拟共享存储已就绪'),
'drawing':(10,'等待首个可见画面'),'interactive':(11,'可以操作了'),'asleep':(11,'虚拟机已休眠')}
modes=[('normal','1.5 GiB 内存','日常体验与中文输入'),('small','1 GiB 内存','观察低内存下的应用切换'),('large','2 GiB 内存','比较较大内存下的表现')]
class App:
    def __init__(self,root,quiet=False):
        self.root=root;self.quiet=quiet;self.task=None;self.running=False;self.ready=False
        self.pressed=False;self.slide=0;self.closed=False;self.quit_after=False;self.error=False
        self.scale=1;self.w=544;self.h=960;self.choice='normal';self.buttons={};self.epoch=0
        root.title('Android 13   ·   双架构应用实验');root.configure(bg=bg)
        self.face=next((n for n in ['Microsoft YaHei UI','Microsoft YaHei','Noto Sans CJK SC'] if n in tkfont.families()),'TkDefaultFont')
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        sizes=[(1,1),(9,10),(4,5),(3,4),(2,3),(3,5),(1,2)]
        self.a,self.b=next(((a,b) for a,b in sizes if 960*a/b+138<sh and 544*a/b+415<sw),(1,2))
        self.width=(544*self.a+self.b-1)//self.b
        self.height=(960*self.a+self.b-1)//self.b
        self.rh=max(578,self.height+68)
        self.rw=374+self.width
        root.geometry('%dx%d+%d+%d'%(self.rw,self.rh,max(0,(sw-self.rw)//2),max(0,(sh-self.rh-76)//2)))
        root.resizable(False,False);root.protocol('WM_DELETE_WINDOW',self.quit)
        self.l=tk.Frame(root,bg=bg);self.l.place(x=0,y=0,width=316,height=self.rh)
        def label(x,y,string,size=14,color=ink,bold=False,width=266,height=23):
            widget=tk.Label(self.l,text=string,anchor='w',justify='left',bg=bg,fg=color,font=(self.face,-size,'bold' if bold else 'normal'),wraplength=width-2,borderwidth=0)
            widget.place(x=x,y=y,width=width,height=height);return widget
        label(24,16,'CTC    /    双架构应用实验',13,teal,True)
        label(22,46,'Android 13',32,ink,True,height=48)
        self.mem_default='Cortex-A53   ·   4 核   ·   电脑虚拟机'
        self.memory=label(24,92,self.mem_default,13,sub)
        gap=min(37,max(8,(self.rh-542)//7))
        y=121+gap
        label(24,y,'选择虚拟机内存',14,ink,True);y+=29
        self.cards=[]
        for mode,title,desc in modes:
            panel=tk.Frame(self.l,background='white',cursor='hand2',bd=0);panel.place(x=23,y=y,width=268,height=57)
            b=tk.Label(panel,text=title,anchor='w',fg=ink,bg='white',font=(self.face,-15,'bold'));b.place(x=12,y=4,width=211,height=24)
            c=tk.Label(panel,text=desc,anchor='w',fg=sub,bg='white',font=(self.face,-12));c.place(x=12,y=28,width=225,height=21)
            dot=tk.Label(panel,text='○',fg=teal,bg='white',font=(self.face,-15));dot.place(x=231,y=14,width=30,height=26)
            self.cards.append((mode,panel,b,c,dot))
            for w in [panel,b,c,dot]:w.bind('<Button-1>',lambda _,m=mode:self.select(m))
            y+=63
        y+=gap
        self.go=tk.Button(self.l,fg='white',bg=teal,activebackground='#164d48',activeforeground='white',text='启动虚拟机',cursor='hand2',bd=0,font=(self.face,-16,'bold'),command=self.toggle)
        self.go.place(x=23,y=y,width=268,height=44);y+=53
        self.meter=tk.Canvas(self.l,background='#d3deda',borderwidth=0,highlightthickness=0)
        self.meter.place(x=23,y=y,width=268,height=4);self.fill=self.meter.create_rectangle(0,0,0,4,fill=teal,width=0);y+=12
        self.detail=label(24,y,'选择虚拟机内存，点击启动',14,sub,height=46);y+=51
        self.info=label(24,y,'',13,sub,height=max(48,self.rh-y-36))
        label(24,self.rh-33,'无联网  ·  不连接真机  ·  关闭即清空',12,teal)
        self.right=tk.Frame(root,bg=dark)
        self.right.place(x=316,y=0,width=self.rw-316,height=self.rh)
        self.canvas=tk.Canvas(self.right,width=self.width,height=self.height,highlightthickness=0,bg='#132b2a',bd=0,cursor='arrow')
        self.canvas.place(x=29,y=(self.rh-self.height)//2)
        self.status=tk.Label(self.right,bg=dark,fg=mint,anchor='w',font=(self.face,-12))
        self.status.place(x=29,y=self.rh-29,width=self.width,height=22)
        self.canvas.bind('<ButtonPress-1>',lambda e:self.pointer(e,'down'))
        self.canvas.bind('<B1-Motion>',lambda e:self.pointer(e,'move'))
        self.canvas.bind('<ButtonRelease-1>',lambda e:self.pointer(e,'up'))
        self.canvas.bind('<KeyPress>',self.key)
        self.status.bind('<Button-1>',lambda e:self.power())
        root.bind('<F2>',lambda e:self.power())
        self.power_at=-100
        self.select('normal')
        self.job=root.after(70,self.poll)
    def select(self,mode):
        if self.running:return
        self.choice=mode
        for key,panel,b,c,dot in self.cards:
            color=soft if key==mode else 'white'
            for w in (panel,b,c,dot):w.configure(bg=color)
            dot.configure(text='●' if key==mode else '○')
        self.clear()
    def clear(self):
        self.sleeping=False
        self.status.configure(cursor='arrow')
        self.memory.configure(text=self.mem_default)
        self.canvas.delete('all')
        self.picture=None
        self.canvas.configure(cursor='arrow')
        cx=self.width/2;cy=self.height/2
        self.canvas.create_text(cx,cy-66,text='13',fill='#cef2e5',font=(self.face,-58,'bold'))
        self.canvas.create_line(cx-20,cy-15,cx+20,cy-15,fill='#629b8e',width=2)
        name=next(x[1] for x in modes if x[0]==self.choice)
        self.canvas.create_text(cx,cy+19,text=name,fill='white',font=(self.face,-18,'bold'))
        self.canvas.create_text(cx,cy+55,text='CTC   /   ARM64 + ARMv7',fill='#a3c4bb',font=(self.face,-14))
        self.status.configure(text='尚未启动')
        self.info.configure(text='向上拖动桌面打开应用列表。关闭窗口后，临时设置和输入会丢弃。')
    def pointer(self,e,kind):
        if not self.ready or not self.task:return
        if kind=='down':self.pressed=True;self.canvas.focus_set()
        elif not self.pressed:return
        if kind=='move' and time.monotonic()-self.slide<.045:return
        if kind=='up':self.pressed=False
        self.slide=time.monotonic()
        x=max(0,min(self.w-1,round(e.x*(self.w-1)/(self.width-1))))
        y=max(0,min(self.h-1,round(e.y*(self.h-1)/(self.height-1))))
        self.task.send(kind,x,y)
    def power(self):
        now=time.monotonic()
        if self.task and (self.sleeping or self.ready) and now-self.power_at>2.5:
            self.power_at=now
            self.task.send('key','power',False)
        return 'break'
    def key(self,e):
        if e.keysym=='F2':return self.power()
        if not self.ready or not self.task or e.state&12:return
        q={'Return':'ret','KP_Enter':'ret','space':'spc','BackSpace':'backspace','Tab':'tab','Escape':'esc',
           'Left':'left','Up':'up','Down':'down','Right':'right','Delete':'delete','period':'dot',
           'minus':'minus','comma':'comma','slash':'slash'}.get(e.keysym)
        if len(e.keysym)==1 and e.keysym.isascii() and e.keysym.isalnum():q=e.keysym.lower()
        if q:self.task.send('key',q,bool(e.state&1));return 'break'
    def drawn(self,raw):
        w,h,b=raw
        if (w,h)!=(544,960):return
        if self.a==self.b:photo=tk.PhotoImage(data=b,format='png')
        else:photo=tk.PhotoImage(data=compact_frame(b,self.a,self.b),format='ppm')
        self.w=w;self.h=h
        self.picture=photo
        if not self.canvas.find_withtag('display'):
            self.canvas.delete('all')
            self.canvas.create_image(0,0,image=photo,anchor='nw',tags=('display',))
        else:self.canvas.itemconfigure('display',image=photo)
    def toggle(self):
        if self.running:self.stop();return
        self.clear()
        self.error=False;self.epoch=time.monotonic()
        try:self.task=Reader(self.choice)
        except OSError as e:self.fail(str(e));return
        self.running=True;self.ready=False
        self.go.configure(text='关闭虚拟机',bg='#853f2d')
        self.detail.configure(text='正在启动，请稍候…',fg=sub)
        self.info.configure(text='虚拟机冷启动需要几分钟。进度按系统实际启动阶段更新，稍后会显示 Android 画面。')
    def fail(self,text):
        self.error=True
        self.detail.configure(text='启动未完成',fg='#8a3f2d')
        self.info.configure(text=text[:150])
        self.stop()
    def stop(self):
        self.ready=False;self.pressed=False
        if self.task:
            self.go.configure(text='正在退出…',state='disabled')
            self.task.close()
    def poll(self):
        if self.closed:return
        r=self.task
        if r:
            try:
                while True:
                    kind,s=r.q.get_nowait()
                    if kind=='E':self.fail(s)
                    elif kind=='S' and s.startswith('verify-') and not r.closing:
                        percent=int(s[7:])
                        self.meter.coords(self.fill,0,0,round((1+percent/100)*268/11),4)
                        self.detail.configure(text='正在核对系统文件   %d%%'%percent,fg=teal)
                    elif kind=='S' and s in stages and not r.closing:
                        idx,msg=stages[s]
                        self.meter.coords(self.fill,0,0,round(idx*268/11),4)
                        self.detail.configure(text=msg,fg=teal)
                        self.sleeping=s=='asleep'
                        if s in ('volume-wait','volume-retry'):
                            self.info.configure(text='此时可能已经能看到桌面。等到共享存储挂载成功后，再开始操作。')
                        if self.sleeping:
                            self.ready=False;self.pressed=False
                            self.canvas.configure(cursor='arrow')
                            self.info.configure(text='按 F2 或点击画面下方的电源键唤醒。画面恢复需要几秒钟。')
                        elif s=='interactive':
                            self.ready=True;self.canvas.focus_set();self.canvas.configure(cursor='hand2')
                            self.info.configure(text='从桌面向上拖动，打开「双架构测试」。Esc 返回，F2 控制虚拟电源键。')
                    elif kind=='Q' and not r.closing and not self.error:self.fail('程序意外退出。请查看说明中的运行环境要求。')
            except queue.Empty:pass
            new=r.screen()
            if new and not r.closing:
                try:self.drawn(new)
                except (tk.TclError,ValueError):self.fail('无法显示帧。请检查 Python 的 Tcl/Tk 组件。')
            elapsed=int(time.monotonic()-self.epoch)
            link=self.sleeping or self.ready
            label='⏻  唤醒  F2' if self.sleeping else ('⏻  电源  F2' if self.ready else '虚拟屏幕')
            self.status.configure(text='%s      544 × 960       %02d:%02d'%(label,elapsed//60,elapsed%60),cursor='hand2' if link else 'arrow')
            if r.p.poll() is not None:
                self.running=False;self.task=None;self.ready=False
                self.go.configure(text='启动实验',state='normal',bg=teal)
                self.meter.coords(self.fill,0,0,0,4)
                msg=self.info.cget('text')
                self.clear()
                if self.error:self.info.configure(text=msg)
                else:self.detail.configure(text='本次会话已结束')
                if self.quit_after:self.quit();return
        self.job=self.root.after(65,self.poll)
    def quit(self):
        if self.task:
            self.quit_after=True
            self.stop();return
        self.closed=True
        self.root.destroy()
def main():
    root=tk.Tk()
    if '--check' in sys.argv:root.withdraw()
    app=App(root)
    if '--check' in sys.argv:
        for mode,_,_ in modes:app.select(mode)
        app.drawn((544,960,Path(sys.argv[-1]).read_bytes()))
        root.update_idletasks()
        assert app.picture.width()==app.width and app.picture.height()==app.height
        assert app.info.winfo_y()+app.info.winfo_height()<=app.rh-29
        print('PASS window',app.rw,app.rh,app.width,app.height)
        app.quit();return
    root.mainloop()
if __name__=='__main__':main()

