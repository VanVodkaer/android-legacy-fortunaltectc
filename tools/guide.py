"""Present the on-device test evidence in a self-contained local guide."""
from pathlib import Path
from hashlib import sha256
from urllib.parse import unquote, urlsplit
from markdown_it import MarkdownIt
from lxml import html
import re
from bootimage import ROOT,OUT,require

md=MarkdownIt("commonmark",{"html":False,"linkify":False}).enable("table")
files=[("交付说明.md","请先阅读.md"),("实机报告草稿.md","实机与验证记录.md")]
for src,dst in files:
    (OUT/dst).write_bytes((ROOT/"docs"/src).read_bytes())
quick,details=[(OUT/f[1]).read_text(encoding="utf-8") for f in files]
require("检查" in quick and "1,468,006,400" in details,"incomplete notes")
screens=sorted((OUT/"实测截图").glob("*.png"))
for img,name in zip(screens,["ctc-test-aj","ctc-settings-aj","ctc-wake-aj","twrp-installed","twrp-label"],strict=True):
    require(img.read_bytes()==(ROOT/"logs"/(name+".png")).read_bytes(),"capture "+name)

def body(doc):
    tree=html.fragment_fromstring(md.render(doc),create_parent='div')
    for a in tree.xpath('.//a'):
        url=a.get("href")
        if unquote(url)=="实机与验证记录.md":a.set("href","#report")
        elif url.startswith("https://"):
            a.set("rel","noreferrer noopener")
            a.set("target","_blank")
    for node in tree.xpath(".//table"):
        if node.xpath(".//img"):
            node.set("class","photos")
            for im in node.xpath(".//img"):
                ref=html.Element("a",href=im.get("src"))
                im.getparent().replace(im,ref)
                ref.append(im)
        elif node.xpath(".//tr/th[text()='SHA-256']"):
            node.set("class","checks")
    for node in tree.xpath(".//h2"):
        key={"交付文件":"files","开始使用":"start","如果又进了恢复界面":"help","日后在同一台手机上重装":"install",
             "Android 11 实机试验":"android-test","TWRP 恢复环境":"twrp-test","分区和安装包复核":"integrity",
             "验证边界":"limits"}.get(node.text_content())
        if key:node.set("id",key)
    for node in tree.xpath('.//p'):
        if node.text_content().startswith("建议只用于"):node.set("class","caution")
    for node in tree.xpath(".//code"):
        if len(node.text_content())<19:node.set("class","inline")
    return html.tostring(tree,encoding="unicode",method="html")
quick=body(quick[quick.index("## 开始使用"):])
details=body(details[details.index("## 交付状态"):])
page="""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:; base-uri 'none'; form-action 'none'">
<title>三星 SM-G5309W · Android 11 使用说明与实测</title>
<style>
:root{--ink:#162f34;--mute:#49636b;--line:#d8e5e4;--teal:#006d70;--pad:clamp(19px,4.5vw,62px)}
*{box-sizing:border-box}html{scroll-padding-top:5rem}body{margin:0;background:#edf3f2;color:var(--ink);font:16px/1.8 "Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
.page{width:min(1080px,100%);margin:0 auto;background:#fff}header{background:#0d393e;color:white;display:flex;align-items:center;justify-content:space-between;gap:26px;padding:40px var(--pad) 42px}
.brand{font-size:.85rem;letter-spacing:.11em;color:#97dfd8;font-weight:600}
h1{font-size:clamp(2rem,4.5vw,3.1rem);letter-spacing:-.04em;margin:12px 0 8px;font-weight:650;line-height:1.24}
header p{margin:12px 0 0;color:#effbfb;font-size:1.02rem;max-width:31em}header .tip{color:#b8d9d8;font-size:.9rem;line-height:1.65}
.shots{display:flex;gap:14px;align-items:center;flex-shrink:0}figure{margin:0}figure a{display:block}
figure img{width:clamp(116px,13vw,155px);height:auto;display:block;border-radius:11px;border:1px solid #789695}
figcaption{color:#cdf0ef;font-size:.8rem;text-align:center;margin-top:7px}
nav{display:flex;gap:6px 28px;flex-wrap:wrap;background:#f4faf9;position:sticky;top:0;z-index:1;border-bottom:1px solid var(--line);padding:11px var(--pad);font-size:.925rem}
nav a{text-decoration:none;font-weight:600}a{color:var(--teal);text-decoration:underline;text-underline-offset:.19em;text-decoration-thickness:1px}a:hover{text-decoration:underline;color:#004d52}a:focus-visible{outline:3px solid #dd842e}
article{padding:5px var(--pad) 36px}h2,h3{line-height:1.4;margin:31px 0 13px;font-size:1.4rem;font-weight:650}
h2{padding-top:23px;border-top:1px solid var(--line)}article>div>h2:first-child{border:0;padding-top:0}
h3{font-size:1.1rem}p{margin:12px 0}li{margin:7px 0}ol,ul{padding-left:1.45rem}
li::marker{color:var(--teal);font-weight:bold}.caution{margin-top:20px;padding:16px 20px;background:#fff7e9;border-left:4px solid #c77d2d;color:#654315}
code{font: .9em/1.65 Consolas,"Cascadia Mono",monospace;overflow-wrap:anywhere;background:#edf4f4;padding:2px 4px;border-radius:4px}
table{width:100%;border-collapse:collapse;text-align:left;margin:17px 0 21px;font-size:.93rem}
th,td{padding:11px 14px;border:1px solid var(--line);vertical-align:top}th{background:#f0f6f5;color:#254c50}
td:first-child{min-width:7.6em}table:not(.photos):not(.checks) td:first-child{width:23%}
.checks{table-layout:fixed}.checks th:first-child{width:20%}.checks th:last-child{width:40%}.checks code{background:none;padding:0}
.photos{text-align:center;table-layout:fixed}.photos img{width:100%;max-width:224px;display:block;margin:auto;box-shadow:0 0 0 1px #dce6e5}
.photos td{padding:14px}.report-title{background:#e5f3f1;padding:21px var(--pad);font-size:1.5rem;font-weight:650;color:#124e52}
footer{background:#f0f6f5;color:var(--mute);padding:20px var(--pad);font-size:.86rem}
@media(max-width:720px){header{display:block;padding-top:28px;padding-bottom:22px}.shots{margin-top:20px;gap:16px;justify-content:center}.shots img{width:min(35vw,158px)}
body{font-size:15px}nav{gap:3px 15px;position:static}th,td{padding:8px}html{scroll-padding-top:12px}.photos td{padding:4px}.photos th{padding:5px 1px;font-size:.81rem}
.checks{table-layout:auto}.checks th:last-child{width:auto}.checks td,.checks tr,.checks tbody,.checks table{display:block}.checks thead{display:none}.checks td{min-width:0;border:0;padding:5px 9px}.checks tr{margin-bottom:12px;border:1px solid var(--line)}.checks td:first-child{font-weight:600;background:#f0f6f5}}
code.inline{white-space:nowrap}
@media(max-width:540px){nav{display:grid;grid-template-columns:repeat(3,1fr);text-align:center;gap:5px 8px}.checks td:last-child::before{content:"SHA-256 ";font-weight:600;color:#416468;font-size:.84em}}
@media print{body{background:#fff;font-size:11pt}nav{display:none}header{print-color-adjust:exact}h2,h3{break-after:avoid}tr,figure,table.photos{break-inside:avoid}a{color:#133d40;text-decoration:none}}
</style>
</head>
<body>
<div class="page" id="top">
<header><div>
<div class="brand">SAMSUNG · SM-G5309W 电信版</div>
<h1>Android 11 已安装</h1>
<p>LineageOS 18.1 体验版　·　32 位 ARM<br>恢复环境已更新为简体中文 TWRP 3.7.0。</p>
<p>屏幕熄灭时，短按电源键唤醒。看到欢迎页后点「开始」，按提示完成初始设置。</p>
<p class="tip">这台手机无需再刷。安装文件仅适配 Rev11 主板与 AOI1 固件，不能用于其他型号。旧应用和设置已清理，未留原厂备份。</p>
</div>
<div class="shots">
<figure><a href="@WELCOME@"><img src="@WELCOME@" alt="LineageOS 中文欢迎页"></a><figcaption>Android 试机画面</figcaption></figure>
<figure><a href="@RECOVERY@"><img src="@RECOVERY@" alt="TWRP 中文主菜单"></a><figcaption>已安装的 TWRP</figcaption></figure>
</div></header>
<nav aria-label="页内导航"><a href="#start">开始使用</a><a href="#files">交付文件</a><a href="#help">重启与恢复</a><a href="#report">实机记录</a><a href="#integrity">分区校验</a><a href="#limits">测试范围</a></nav>
<article>@QUICK@</article>
<div class="report-title" id="report" role="heading" aria-level="2">实机与验证记录</div>
<article>@DETAILS@</article>
<footer><a href="#top">回到顶部</a>　<a href="请先阅读.md">使用说明原文</a>　<a href="实机与验证记录.md">验证记录原文</a>　<a href="SHA256SUMS.txt">文件校验值</a></footer>
</div>
</body>
</html>
"""
page=page.replace("@WELCOME@",screens[0].relative_to(OUT).as_posix()).replace("@RECOVERY@",screens[3].relative_to(OUT).as_posix())
page=page.replace("@QUICK@",quick).replace("@DETAILS@",details)
tree=html.fromstring(page)
require(not tree.xpath("//script|//iframe|//object|//embed|//form"),"active content")
ids=tree.xpath('//@id')
require(len(ids)==len(set(ids)),"non-unique IDs")
links=tree.xpath("//@href|//@src")
for target in links:
    if target.startswith('#'):
        require(target[1:] in ids,"missing anchor "+target)
    elif not target.startswith("https://"):
        path=(OUT/unquote(target)).resolve()
        require(OUT in path.parents and (path.exists() or path.name=="SHA256SUMS.txt"),"broken link "+target)
for name in ("请先阅读.html",):
    (OUT/name).write_bytes(page.encode("utf-8"))
print("Guide OK, checked",len(links),"local/remote references,",len(ids),"anchors,",len(screens),"original captures")

