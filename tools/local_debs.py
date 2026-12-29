"""Unpack authenticated Ubuntu packages locally, without altering the system installation."""
import sys, subprocess, hashlib, concurrent.futures, pathlib

def fetch(pkg):
    index = subprocess.run(["apt-cache", "show", pkg], text=True,stdout=subprocess.PIPE).stdout
    infos = [dict(l.split(": ",1) for l in x.splitlines() if ": " in l and not l.startswith(" "))
             for x in index.split("\n\n") if "Filename: " in x]
    for meta in infos:
        f = pathlib.Path("debs", pathlib.Path(meta["Filename"]).name)
        for host in ["archive.ubuntu.com", "mirrors.tuna.tsinghua.edu.cn", "mirrors.ustc.edu.cn"]:
            if not f.is_file() or f.stat().st_size!=int(meta["Size"]) or hashlib.sha256(f.read_bytes()).hexdigest()!=meta["SHA256"]:
                status=subprocess.run(["curl", "-fSsL","--connect-timeout","12","--max-time","300","--speed-limit","1024","--speed-time","25","-o", str(f),
                                       "https://"+host+"/ubuntu/"+meta["Filename"]])
                if status.returncode or hashlib.sha256(f.read_bytes()).hexdigest()!=meta["SHA256"]:
                    continue
            print(f,"OK",flush=True)
            return f
    print(pkg,"not downloaded",flush=True)
    return None

if __name__=="__main__":
    pathlib.Path("debs").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for f in pool.map(fetch,sys.argv[1:]):
            if f: subprocess.run(["dpkg-deb","-x",str(f),"sysroot"],check=True)
