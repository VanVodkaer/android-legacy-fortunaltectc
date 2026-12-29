"""Hidden Tk render checks of the launcher's actual status and reset paths."""
from pathlib import Path
import sys,time,queue,types,json
import tkinter as tk
import tkinter.font as tf
def check(c,msg):
    if not c:raise RuntimeError(msg)
def run(d):
    sys.path.insert(0,str(d/'Window'))
    import viewer
    root=tk.Tk()
    root.withdraw()
    app=viewer.App(root)
    root.update_idletasks()
    frames=[]
    value=app.memory.cget('text')
    default=app.mem_default
    check(value==default and '384 MiB' in default,value)
    status=['ram-393212-393212-1012312','ram-393212-0-16119']
    for mode in ('typing','calculator'):
        f=d/'Evidence/Desktop'/(mode+'.json')
        if f.is_file():status.extend(s for s in json.loads(f.read_bytes())['states'] if s.startswith('ram-'))
    for s in status:
        r=types.SimpleNamespace(q=queue.Queue(),closing=False,screen=lambda:None,p=types.SimpleNamespace(poll=lambda:None))
        r.q.put(('S',s));r.q.put(('S','ready'))
        app.task=r
        app.epoch=time.monotonic()
        app.poll();root.after_cancel(app.job)
        app.task=None
        root.update_idletasks()
        v=app.memory.cget('text')
        font=tf.Font(root,font=app.memory.cget('font'))
        avail=app.memory.winfo_width()
        width=font.measure(v)
        h=app.memory.winfo_reqheight()
        check(app.ready and width<avail-1 and h<=app.memory.winfo_height() and '交换已用' in v,(v,width,avail,h))
        frames.append((v,width,h))
        app.clear()
        check(app.memory.cget('text')==default,'状态没有清空')
    app.quit()
    print('PASS hidden Tk',frames)
if __name__=='__main__':run(Path(sys.argv[1]).resolve())

