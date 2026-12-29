"""只在用户打开或点击时采样，不进行后台轮询。"""
from pathlib import Path
import sys,threading,queue,tkinter as tk
from tkinter import filedialog
rootdir=Path(__file__).resolve().parent
sys.path.insert(0,str(rootdir))
import status
ink='#132d33';accent='#006751';muted='#475e64';paper='#f4f6f4';bright='#c6f5dd'
def compare(a,b):
    if not a or 'uptime_s' not in a or 'uptime_s' not in b:return ''
    if b['uptime_s']<a['uptime_s']:
        return '本次内核运行时间变短，期间可能重新启动或切换了设备。'
    if a.get('boot_count') is not None and b.get('boot_count') is not None and a['boot_count']!=b['boot_count']:
        return '两次 Android 启动计数不同，建议结合开机时间一起看。'
    if a['mode']==b['mode']:
        return '与本窗口上次读数比较，运行时间没有倒退。'
    return '运行阶段有变化，请核对上面的状态。'
class Window:
    def __init__(self,root):
        self.root=root
        self.prev=None
        self.result=None
        self.busy=False
        self.q=queue.Queue()
        self.font='Microsoft YaHei UI'
        root.title('SM-G5309W · 开机与屏幕检查')
        root.configure(bg=paper)
        w=min(720,root.winfo_screenwidth()-30)
        h=min(710,root.winfo_screenheight()-86)
        root.geometry(f'{w}x{h}')
        root.minsize(min(w,612),min(h,600))
        self.wrap=w-80
        head=tk.Frame(root,bg=ink,padx=28,pady=18);head.pack(fill='x')
        def label(p,t,size=14,color=ink,bold=False,**kw):
            return tk.Label(p,text=t,font=(self.font,-size,'bold' if bold else 'normal'),bg=p['bg'],
                            fg=color,anchor='w',justify='left',bd=0,**kw)
        self.label=label
        label(head,'SM-G5309W     /     REV11     /     USB 只读检查',13,bright,True).pack(fill='x')
        self.title=label(head,'准备读取状态',25,'white',True)
        self.title.pack(fill='x',pady=(6,0))
        self.detail=label(head,'只读取一次，不会点亮屏幕或改变启动模式。',14,'#daebe6',wraplength=self.wrap)
        self.detail.pack(fill='x',pady=(9,0))
        actions=tk.Frame(root,bg=paper,padx=26,pady=14)
        actions.pack(fill='x',side='bottom')
        def button(name,color,back,cmd):
            x=tk.Button(actions,text=name,fg=color,bg=back,activebackground='#c6eadf',activeforeground=ink,
                        disabledforeground='#778989',command=cmd,font=(self.font,-14,'bold'),
                        cursor='hand2',relief='flat',bd=0,highlightthickness=1,padx=17,pady=10)
            x.pack(side='left',padx=(0,10))
            return x
        self.read=button('再检查一次','white',accent,self.start)
        self.save=button('另存读数',ink,'#dbe6e4',self.export)
        self.save.configure(state='disabled')
        self.msg=label(actions,'不保存设备编号',12,muted)
        self.msg.pack(side='right')
        notice=tk.Frame(root,bg=paper,padx=28);notice.pack(fill='x',side='bottom')
        self.previous=label(notice,'',13,accent,True,wraplength=self.wrap)
        self.previous.pack(fill='x')
        self.tip=label(notice,'这里只看采样时刻。按键汇总无法区分具体按键，也不能还原开机瞬间的按键状态。',13,muted,wraplength=self.wrap)
        self.tip.pack(fill='x',pady=(4,0))
        self.content=tk.Frame(root,bg='white',padx=18,pady=7)
        self.content.pack(padx=26,pady=14,fill='both',expand=True)
        self.content.columnconfigure(1,weight=1)
        self.lines=[]
        for i in range(9):
            self.content.rowconfigure(i,weight=1)
            a=label(self.content,'',14,muted)
            b=label(self.content,'',15,ink,True)
            a.grid(row=i,column=0,sticky='w',padx=(0,22))
            b.grid(row=i,column=1,sticky='w')
            self.lines.append((a,b))
        root.bind('<Return>',lambda event:self.start())
        root.bind('<Escape>',lambda event:root.destroy())
    def display(self,x):
        cap,msg=status.explain(x)
        self.title.configure(text=cap)
        self.detail.configure(text=msg)
        self.previous.configure(text=compare(self.prev,x))
        self.result=x
        if 'uptime_s' in x:self.prev=x
        data=status.rows(x)
        if len(data)==1:data.append(('读取结果','连接状态不足以判断手机是否重启'))
        for i,(a,b) in enumerate(self.lines):
            k,v=data[i] if i<len(data) else ('','')
            a.configure(text=k);b.configure(text=v)
        self.read.configure(state='normal',text='再检查一次')
        self.save.configure(state='normal')
        self.msg.configure(text='本次未自动保存')
        self.busy=False
    def start(self):
        if self.busy:return
        self.busy=True
        self.read.configure(state='disabled',text='读取中…')
        self.save.configure(state='disabled')
        self.msg.configure(text='读取 USB 状态')
        def work():
            try:x=status.collect()
            except Exception:x={'mode':'changed'}
            self.q.put(x)
        threading.Thread(target=work,daemon=True).start()
        self.root.after(90,self.receive)
    def receive(self):
        try:self.display(self.q.get_nowait())
        except queue.Empty:self.root.after(100,self.receive)
    def export(self):
        if not self.result or self.busy:return
        p=filedialog.asksaveasfilename(parent=self.root,title='保存本次状态，只能选择新文件',filetypes=[('状态记录','*.json')],defaultextension='.json')
        if not p:return
        try:status.save(self.result,p)
        except (OSError,ValueError):
            self.msg.configure(text='未保存，请换新文件名')
        else:self.msg.configure(text='已保存本次读数')
if __name__=='__main__':
    root=tk.Tk()
    app=Window(root)
    root.after(120,app.start)
    root.mainloop()
