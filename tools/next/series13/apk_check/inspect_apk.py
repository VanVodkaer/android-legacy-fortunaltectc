"""本机 APK 架构与最低系统版本检查。不会安装、运行或上传 APK。"""
from pathlib import Path
import sys,json,threading,queue,os,zipfile
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from reader import inspect_all,TARGETS
def text_result(r):
    def value(n):return str(n) if n is not None else '未知'
    rows=[r['package']+'   '+r['version'],'最低 API '+value(r['min_sdk'])+'   目标 API '+value(r['target_sdk'])+'   APK 数量 '+str(r['parts']),
          '原生库   '+('  /  '.join(k+' × '+str(v) for k,v in sorted(r['libraries'].items())) or '未检测到')]
    for k,x in r['targets'].items():rows.append(x['title']+'    '+x['text']+'    '+x['detail'])
    return '\n'.join(rows+['',r['recommendation'],*r['limits'],r['caveat']])
def message(ex):
    if isinstance(ex,(zipfile.BadZipFile,NotImplementedError)):return '文件格式损坏或压缩方式不支持，请核对完整安装包。'
    if isinstance(ex,(OSError,PermissionError)):return '无法打开文件。请选择本机可读的文件，并确认临时目录空间足够。'
    if isinstance(ex,ValueError):return str(ex)[:130]
    return '无法完整读取安装包，本次不做兼容判断。'
class Window:
    def __init__(self,main,hidden=False):
        import tkinter as tk
        from tkinter import font,filedialog
        self.tk=tk;self.dialog=filedialog;self.root=main
        self.q=queue.Queue()
        self.busy=False
        main.title('应用适配检查   ·   SM-G5309W')
        self.face=next((f for f in ('Microsoft YaHei UI','Microsoft YaHei','Noto Sans CJK SC','SimHei') if f in font.families(main)),'TkDefaultFont')
        self.ink='#18343b'; self.dim='#526b70'; self.teal='#006b60'
        self.bg='#f2f5f4'
        W=852; H=704
        if not hidden:
            main.geometry('%dx%d+%d+%d'%(W,H,max(0,(main.winfo_screenwidth()-W)//2),max(0,(main.winfo_screenheight()-H)//2-29)))
        main.minsize(796,654)
        main.configure(bg=self.bg)
        main.grid_columnconfigure(0,weight=1)
        bar=tk.Frame(main,bg='#10353b',height=94)
        bar.grid(row=0,column=0,sticky='ew')
        self.label(bar,'SM-G5309W     /     ANDROID 11',12,'#8be6d7',True).place(x=28,y=15)
        self.label(bar,'这个安装包适合手机吗？',25,'#f7ffff',True).place(x=26,y=39)
        self.button=tk.Button(bar,text='选择安装包',font=(self.face,-16,'bold'),bg='#a4f0d2',fg='#0b443e',
            activebackground='#b6fae1',activeforeground='#0b443e',command=self.choose,relief='flat',bd=0,cursor='hand2',takefocus=True)
        self.button.place(relx=1,x=-183,y=29,width=154,height=46)
        self.title=self.label(main,'选择 APK，或同时选择同一应用的主包和分包',19,self.ink,True)
        self.title.grid(row=1,column=0,padx=29,pady=(13,4),sticky='w')
        self.body=self.label(main,'支持 .apk、.apks、.xapk、.apkm。文件只在本机读取。',14,self.dim)
        self.body.grid(row=2,column=0,padx=29,sticky='w')
        self.libs=self.label(main,'读取最低系统版本和 lib 目录中的原生库，核对实际 ELF 架构。',14,self.dim)
        self.libs.grid(row=3,column=0,padx=29,pady=(3,11),sticky='w')
        self.rows={}
        for i,(key,title,api,abis) in enumerate(TARGETS):
            row=tk.Frame(main,bg='white',height=64)
            row.grid(row=4+i,column=0,sticky='ew',padx=27,pady=(0,7))
            stripe=tk.Frame(row,bg='#ccdad8')
            stripe.place(x=0,y=0,width=5,relheight=1)
            self.label(row,title,16,self.ink,True).place(x=19,y=6)
            self.label(row,'API '+str(api)+'    ·    '+('真机，32 位 ARM' if key=='phone' else '电脑实验环境'),13,self.dim).place(x=19,y=34)
            status=self.label(row,'等待读取',16,self.dim,True);status.place(x=293,y=7)
            detail=self.label(row,'支持 '+', '.join(abis),13,self.dim);detail.place(x=293,y=34)
            self.rows[key]=(row,stripe,status,detail)
        self.tip=self.label(main,'手机日常使用优先选择 armeabi-v7a 版。',17,self.teal,True)
        self.tip.configure(wraplength=725)
        self.tip.grid(row=8,column=0,padx=29,sticky='w',pady=(10,6))
        self.note=self.label(main,'电脑虚拟机上的双架构实验只作参考。手机当前运行 32 位 Android 11。',14,self.dim)
        self.note.configure(wraplength=725)
        self.note.grid(row=9,column=0,padx=29,sticky='nw',pady=(0,4))
        main.grid_rowconfigure(9,weight=1)
        rule=tk.Frame(main,bg='#d8e3e2',height=1)
        rule.grid(row=10,column=0,sticky='ew',padx=27)
        self.foot=self.label(main,'仅检查包结构、最低系统版本和原生库架构。签名、依赖和实际运行仍需验证。',13,self.dim)
        self.foot.grid(row=11,column=0,padx=29,pady=(10,17),sticky='w')
        main.bind('<Control-o>',lambda e:self.choose())
        main.bind('<Escape>',lambda e:main.destroy())
        self.job=main.after(70,self.poll)
    def label(self,where,s,px,fg,b=False):
        return self.tk.Label(where,text=s,fg=fg,bg=where.cget('bg'),font=(self.face,-px,'bold' if b else 'normal'),anchor='w',justify='left')
    def choose(self):
        if self.busy:return
        selection=self.dialog.askopenfilenames(title='选择安装包，或同一应用的多个分包',filetypes=[('Android 安装包','*.apk *.apks *.xapk *.apkm'),('所有文件','*.*')])
        if selection:self.start(selection)
    def start(self,paths):
        if self.busy:return
        self.busy=True;self.button.config(state='disabled')
        self.title.config(text='正在检查安装包…')
        self.body.config(text='只读分析，不启动手机或虚拟机。')
        self.libs.config(text='');self.note.config(text='');self.tip.config(text='')
        for row,line,title,info in self.rows.values():
            line.config(bg='#ccdad8');title.config(text='读取中',fg=self.dim);info.config(text='')
        def work():
            try:self.q.put((inspect_all(paths),None))
            except Exception as e:self.q.put((None,message(e)))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        try:self.draw(*self.q.get_nowait())
        except queue.Empty:pass
        self.job=self.root.after(100,self.poll)
    def draw(self,r,error=None):
        self.busy=False;self.button.config(state='normal',text='再选一个')
        colors={'match':self.teal,'neutral':self.teal,'unknown':'#936112','sdk':'#a7452e','abi':'#a7452e'}
        def cut(s,n):return s if len(s)<=n else s[:n-1]+'…'
        if error:
            self.title.config(text='这次没有完成检查')
            self.body.config(text=cut(error,49))
            self.tip.config(text='换一个完整的安装包再试。',fg='#936112')
            self.libs.config(text='');self.note.config(text='')
            for row,line,title,info in self.rows.values():
                line.config(bg='#ccdad8');title.config(text='未判断',fg=self.dim);info.config(text='')
            return
        package=r['package']
        self.title.config(text=cut(package,60))
        self.body.config(text='版本 '+cut(' '.join(str(r['version']).split()) or '未声明',25)+'     ·     最低 API '+str(r['min_sdk'] or '未知')+
            '     ·     目标 API '+str(r['target_sdk'] or '未知')+'     ·     '+str(r['parts'])+' 个 APK')
        libs='    '.join(k+' × '+str(v) for k,v in sorted(r['libraries'].items()))
        self.libs.config(text='原生库    '+cut(libs,83) if libs else '标准目录中未检测到原生库')
        for key,item in r['targets'].items():
            row,line,title,detail=self.rows[key];color=colors[item['status']]
            line.config(bg=color);title.config(fg=color,text=item['text']);detail.config(text=cut(item['detail'],35))
        self.tip.config(fg=colors[r['targets']['phone']['status']],text=r['recommendation'])
        self.note.config(text=cut('。'.join(r['limits']) or '目标 API 表示开发者面向的系统版本，并非安装要求。最低 API 决定版本门槛。',88))
def main(paths,hidden=False):
    import tkinter as tk
    root_window=tk.Tk()
    if hidden:root_window.withdraw()
    app=Window(root_window,hidden)
    if hidden:
        for path in paths:
            rec=inspect_all([path]);app.draw(rec)
            root_window.update_idletasks()
            for k in rec['targets']:
                if app.rows[k][2].cget('text')!=rec['targets'][k]['text']:raise ValueError('界面结果不一致')
            if len(app.rows)!=4 or app.tip.grid_info()['row']!=8:raise ValueError('检查结果覆盖')
        app.draw(None,'示例错误')
        root_window.after_cancel(app.job);root_window.destroy()
        print('界面显示验证通过',len(paths))
    else:
        if paths:app.start(paths)
        root_window.mainloop()
if __name__=='__main__':
    args=sys.argv[1:]
    try:
        if args and args[0] in ('--json','--text'):
            result=inspect_all(args[1:])
            print(json.dumps(result,ensure_ascii=False,indent=2) if args[0]=='--json' else text_result(result))
        elif args and args[0]=='--check-gui':main(args[1:],True)
        else:main(args)
    except Exception as e:sys.exit(message(e))

