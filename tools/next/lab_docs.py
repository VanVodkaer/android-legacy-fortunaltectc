"""Render the offline lab notes and verify a separate lab manifest on Windows."""
from pathlib import Path
import hashlib,html as safe,sys
from urllib.parse import unquote,urlsplit,quote
from lxml import html
from markdown_it import MarkdownIt
home=Path(__file__).resolve().parents[2]/'SM-G5309W-Lab'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def page(section):
    path=home/section
    assert path.resolve().parent==home.resolve() and path.is_dir()
    notes=path/'实验报告.md'
    doc=MarkdownIt('commonmark',{'html':False}).enable('table').render(notes.read_text(encoding='utf-8'))
    h=html.fragment_fromstring(doc,create_parent='div')
    title=h.findtext('h1')
    assert title
    label=safe.escape(section)
    paths=[p for p in sorted(path.iterdir()) if p.is_file() and (p.name.endswith('.tar.gz') or p.name.endswith('.tar.xz') or p.name.endswith('.zst'))]
    for n in ['Verification','Source']:
        if (path/n).is_dir():paths.append(path/n)
    links=''.join('<a href="'+quote(p.name)+('' if p.is_file() else '/')+'">'+safe.escape(p.name)+'</a>' for p in paths)
    style="""*{box-sizing:border-box}body{margin:0;color:#182b36;background:#f0f3f4;font:16px/1.83 "Microsoft YaHei",sans-serif}
main{max-width:970px;background:white;margin:2.5rem auto;padding:clamp(20px,5vw,68px);border-top:5px solid #176557}
header{color:#125a53;font-weight:bold;font-size:.88rem;letter-spacing:.08em}h1,h2{line-height:1.4;letter-spacing:-.015em}h1{font-size:clamp(26px,4.8vw,40px);margin:.5em 0}
h2{margin:1.7em 0 .65em;border-top:1px solid #dce5e5;padding-top:1.3em;font-size:1.43rem}
strong{color:#853008}p,li,td{overflow-wrap:anywhere}li{margin:0 0 .85em}ul,ol{padding-left:1.4em}
a{color:#005f7a;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:.55em;margin:1em 0 2em}
nav a{display:block;font-size:.86rem;background:#e8f2ef;overflow-wrap:anywhere;padding:.45em .8em;border-radius:4px;color:#10564d}
table{width:100%;border-collapse:collapse;font-size:.93em}td,th{border-bottom:1px solid #d7e2e3;padding:.8em;text-align:left;vertical-align:top}
th{background:#114d4b;color:white}td:first-child{width:22%;font-weight:600}tr:nth-child(even) td{background:#f5f8f8}
code{font:0.92em/1.6 Consolas,monospace;background:#ecf3f5;padding:.1em .25em}
pre{overflow:auto;padding:1em;background:#172c32;color:#eef6f2}pre code{background:none;padding:0}
@media(max-width:700px){body{font-size:15px}main{margin:0}td,th{padding:.5em .35em}table{font-size:.87em}}
@media print{body,main{background:#fff;margin:0;padding:0}body{font-size:10pt}nav{display:none}h2,h1{break-after:avoid}tr{break-inside:avoid}pre{white-space:pre-wrap;word-break:break-all}}"""
    prefix=f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{safe.escape(title)}</title><style>{style}</style></head><body><main><header>SAMSUNG　/　SM-G5309W　/　{label}　/　仅限离线研究</header>'
    full=prefix+doc.replace('</h1>',f'</h1><nav>{links}</nav>',1)+'</main></body></html>'
    (path/'实验报告.html').write_text(full,encoding='utf-8',newline='\n')
    parsed=html.fromstring(full)
    assert len(parsed.xpath('//h1'))==1 and len(parsed.xpath('//table'))>=1
    for link in parsed.xpath('//a/@href'):
        u=urlsplit(link)
        if u.scheme:assert u.scheme=='https'
        elif u.path:assert (path/unquote(u.path)).exists(),link
    files=sorted(p for p in path.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt')
    checksum=path/'SHA256SUMS.txt'
    checksum.write_text(''.join(sha(p)+'  '+p.relative_to(path).as_posix()+'\n' for p in files),encoding='utf-8',newline='\n')
    for row in checksum.read_text(encoding='utf-8').splitlines():
        expected,name=row.split('  ',1)
        assert sha(path/name)==expected
    print(section,len(files),sum(p.stat().st_size for p in files),sha(checksum))
if __name__=='__main__':
    for folder in sys.argv[1:]:page(folder)

