"""Deliberately small offline ext4 editor for the SM-G5309W image.

Only edits single-link regular files, never follows image symlinks on the
host, preserves mode, uid, gid and binary SELinux context, rejects other xattrs.
"""
from pathlib import Path
import os, re, subprocess, tempfile
from bootimage import require, sha256

class Ext4:
    def __init__(self,image,readonly=True):
        self.path=Path(image).resolve()
        self.ro=readonly
        self.edits=[]
        self.dirs={}
        require(self.path.is_file() and not Path(image).is_symlink(),"plain local image required")
        self.env=dict(os.environ,LC_ALL="C",E2FSPROGS_FAKE_TIME="1230768000",TZ="UTC")
    def pathcheck(self,name):
        require(re.fullmatch(r"/[a-zA-Z0-9_+.@/-]*",name) and ".." not in name,"invalid image path "+name)
    def cmd(self,line):
        out=subprocess.run(["debugfs","-R",line,self.path],capture_output=True,env=self.env,check=True)
        require(not out.stderr.splitlines()[1:],f"{line} {out.stderr[:300]!r}")
        return out.stdout
    def modify(self,lines):
        require(not self.ro,"read-only")
        out=subprocess.run(["debugfs","-w","-f","-",self.path],input=("\n".join(lines)+"\n").encode(),
                           env=self.env,capture_output=True,check=True)
        require(not out.stderr.splitlines()[1:],f"{lines} {out.stderr[:300]!r}")
        require(b"Could not" not in out.stdout and b"Error" not in out.stdout,out.stdout[-256:])
        self.dirs.clear()
    def ls(self,name):
        self.pathcheck(name)
        if name not in self.dirs:
            result={}
            for line in self.cmd("ls -p "+name).decode().splitlines():
                if not line.strip():continue
                f=line.split("/")
                if f[1]=="0" or f[5] in (".","..",""):continue
                result[f[5]]=(f[2],f[3],f[4],f[6])
            self.dirs[name]=result
        return self.dirs[name]
    def exists(self,name):
        self.pathcheck(name)
        d="/"
        for part in Path(name).parts[1:]:
            if part not in self.ls(d):return False
            d=d.rstrip("/")+"/"+part
        return True
    def read(self,name):
        self.pathcheck(name)
        return self.cmd("cat "+name)
    def meta(self,name):
        self.pathcheck(name)
        stat=self.cmd("stat "+name).decode()
        require("Type: regular" in stat and re.search(r"Links:\s+1\s",stat),"not a single-link file "+name)
        mode,uid,gid,size=self.ls(str(Path(name).parent))[Path(name).name]
        require(mode.startswith("10"),"mode "+mode)
        attrs=re.findall(r"^\s+([a-zA-Z0-9._\-]+) \(\d+\)",stat,re.M)
        require(attrs==["security.selinux"],"unsupported xattrs on "+name+" "+str(attrs))
        with tempfile.TemporaryDirectory(dir=self.path.parent) as t:
            context=Path(t)/"ctx"
            self.cmd(f"ea_get -f {context} {name} security.selinux")
            ctx=context.read_bytes()
        require(ctx.startswith(b"u:object_r:") and ctx.endswith(b":s0\0"),"context "+name)
        return mode,uid,gid,ctx
    def replace(self,name,data,template=None):
        self.pathcheck(name)
        if template:
            require(not self.exists(name),name+" already exists")
            old=None
        else:
            old=self.read(name)
            if old==data:return
        info=self.meta(template or name)
        mode,uid,gid,context=info
        with tempfile.TemporaryDirectory(dir=self.path.parent) as t:
            src=Path(t)/"src"
            ctx=Path(t)/"ctx"
            src.write_bytes(data)
            ctx.write_bytes(context)
            ops=[] if template else [f"rm {name}"]
            ops.extend([f"write {src} {name}",f"sif {name} mode 0{mode}",f"sif {name} uid {uid}",
                        f"sif {name} gid {gid}",f"ea_set -f {ctx} {name} security.selinux"])
            ops.extend(f"sif {name} {field} 0x495c0780" for field in ("atime","ctime","mtime","crtime"))
            self.modify(ops)
        require(info==self.meta(name) and data==self.read(name),"readback failed "+name)
        self.edits.append({"file":name,"old":sha256(old) if old is not None else None,
                           "new":sha256(data),"size":len(data),"mode":mode,"uid":uid,"gid":gid,
                           "context":context[:-1].decode()})
        print(("ADD " if template else "MOD ")+name+" "+str(len(data))+" "+context[:-1].decode(),flush=True)
    def remove(self,name):
        self.meta(name)
        h=sha256(self.read(name))
        self.modify([f"rm {name}"])
        require(not self.exists(name),"remove failed "+name)
        self.edits.append({"file":name,"old":h,"new":None})
        print("DEL",name)
