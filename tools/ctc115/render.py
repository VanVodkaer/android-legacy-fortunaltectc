from pathlib import Path
from markdown_it import MarkdownIt
from lxml import html as h
from urllib.parse import urlsplit,unquote
import hashlib,sys,re,html,shutil,subprocess as sp,json
def check(v,n):
    if not v:raise ValueError(n)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def manifest(folder):
    files=sorted(p for p in folder.rglob('*') if p.is_file() and p!=folder/'SHA256SUMS.txt')
    check(not any(p.is_symlink() or p.suffix in ('.p12','.keystore','.pyc','.key','.pem') for p in files),'private/unexpected file')
    (folder/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.relative_to(folder).as_posix()+'\n' for p in files),encoding='utf8')
css="""*{box-sizing:border-box}body{background:#f0f3f4;margin:0;color:#1b323b;font:16px/1.78 "Microsoft YaHei UI","PingFang SC",system-ui,sans-serif}main{max-width:1030px;padding:24px;margin:auto}header,article{border-radius:18px;padding:clamp(20px,4vw,46px)}header{background:#102d36;color:#fbfdfd}small{font:600 13px/1.4 Consolas,monospace;letter-spacing:.1em;color:#96dbc8}h1{font-size:clamp(24px,4vw,38px);line-height:1.35;margin:14px 0}header p{color:#d1e7e7;max-width:760px;margin:12px 0}aside{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:14px;margin-top:26px}aside div{border-top:1px solid #4c656c;padding-top:9px}aside span{display:block;color:#c1d5dc;font-size:13px}aside b{font-size:23px;color:#8ce1bf}nav{display:flex;flex-wrap:wrap;gap:12px 22px;font-size:14px;padding:20px 6px}article{background:white;border:1px solid #e1e9ea}article>:first-child{margin-top:0}a{color:#036b64;text-decoration-thickness:1px;text-underline-offset:4px;overflow-wrap:anywhere}a:hover{color:#03453f}p{margin:10px 0 18px}strong{font-weight:700;color:#133f46}h2{margin:34px 0 16px;padding-top:10px;font-size:22px;border-top:1px solid #dce6e9}blockquote{padding:14px 18px;background:#fff7e8;border-left:4px solid #be7b1b;border-radius:4px;margin:20px 0}blockquote p{margin:0}table{border-collapse:collapse;width:100%;font-size:15px;line-height:1.65;margin-bottom:20px}th,td{padding:11px 14px;text-align:left;vertical-align:top;border-bottom:1px solid #dbe6e6}td:first-child{min-width:112px;font-weight:600}th{background:#e7f4f1;color:#1c554f}tr:nth-child(even){background:#f8fafa}code{font:14px/1.5 Consolas,monospace;color:#244054;background:#eff2f6;overflow-wrap:anywhere;padding:2px 5px;border-radius:4px}pre{padding:12px;white-space:pre-wrap;background:#eff2f6}li{padding:4px 0}ul{padding-left:1.4em}img{max-width:min(100%,360px);border-radius:12px}footer{padding:20px;color:#607980;font-size:13px;text-align:center}@media(max-width:640px){main{padding:9px}header,article{padding:15px}th,td{padding:7px;font-size:14px}td:first-child{min-width:82px}nav{gap:6px 13px}aside{grid-template-columns:1fr 1fr}}@media print{body{background:white}nav{display:none}header{background:#fff}header,header *,aside b,aside span{color:#111}h2,th{break-after:avoid}tr{break-inside:avoid}}"""
def render(md,path,note,metrics,mark):
    first,*body=md.splitlines()
    title=html.escape(first.lstrip('# '))
    text=MarkdownIt('commonmark',{'html':False}).enable('table').render('\n'.join(body))
    doc=h.fragment_fromstring(text,create_parent='article')
    nav=''
    for j,x in enumerate(doc.xpath('.//h2')):
        x.attrib['id']='s'+str(j)
        nav+='<a href="#s'+str(j)+'">'+html.escape(x.text_content())+'</a>'
    for x in doc.xpath('.//a|.//img'):
        attr='src' if x.tag=='img' else 'href'
        a=urlsplit(x.attrib[attr])
        if a.scheme:
            check(a.scheme=='https','scheme')
        elif a.path:check((path.parent/unquote(a.path)).exists(),a.path)
    m=''.join('<div><span>'+html.escape(k)+'</span><b>'+html.escape(t)+'</b></div>' for k,t in metrics)
    result='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+css+'</style><body><main><header><small>'+html.escape(mark)+'</small><h1>'+title+'</h1><p>'+html.escape(note)+'</p><aside>'+m+'</aside></header><nav>'+nav+'</nav>'+h.tostring(doc,encoding='unicode',method='html')+'<footer>SM-G5309W　·　CTC Rev11　·　2026.12</footer></main></body></html>'
    path.write_text(result,encoding='utf8')
def hw1():
    here=Path(__file__).resolve().parent;root=here.parents[1];out=root/'work/r115/publish'
    ref=root/'SM-G5309W-R11.4-Lite'
    shutil.copytree(ref/'PC',out/'PC',dirs_exist_ok=True)
    shutil.copyfile(here/'source.md',out/'Source/HW1说明.md')
    md=(here/'guide.md').read_text(encoding='utf8')
    (out/'请先阅读.md').write_text(md,encoding='utf8')
    (out/'SHA256SUMS.txt').touch(exist_ok=True)
    render(md,out/'请先阅读.html','已在本机通过启动分区回读和视频测试。保留小企鹅、Magisk 和国内联网设置。',[('系统','Android 11'),('桌面应用架构','ARM32'),('H.264 解码','高通硬件'),('启动补丁','6.74 MiB')],'CTC  /  REV 11     ·     HW1')
    manifest(out)
    sp.run([sys.executable,'-IB','verify.py'],cwd=out,check=True)
if __name__=='__main__':hw1()
