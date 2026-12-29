"""Do not change the phone's connectivity configuration. When the saved AP is
absent, test *only* the four release URLs from Android's own curl via USB.
The relay accepts one local connection, sends no data itself and cannot be
retargeted. TLS endpoints are authenticated end-to-end by Android.
"""
from phone_lite import *
from verify_android import urls
import time,socket,threading,selectors,urllib.parse
def relay(server,host,port):
    with server:
        handset,_=server.accept()
        with handset, socket.create_connection((host,port),timeout=9) as dest:
            for x in (handset,dest):x.settimeout(7)
            with selectors.DefaultSelector() as active:
                active.register(handset,selectors.EVENT_READ,dest)
                active.register(dest,selectors.EVENT_READ,handset)
                end=time.monotonic()+15
                left=180000
                while left>0 and end>time.monotonic():
                    pairs=active.select(.4)
                    for event,_ in pairs:
                        data=event.fileobj.recv(16384)
                        if not data:return
                        left-=len(data)
                        event.data.sendall(data)
def check(url):
    t=urllib.parse.urlsplit(url)
    require(t.scheme in ('https','http') and t.hostname in ('connect.rom.miui.com','connectivitycheck.platform.hicloud.com') and
            t.path=='/generate_204' and not (t.query or t.port or t.username or t.fragment),'fixed connectivity check')
    name='ctc_check_'+secrets.token_hex(16)
    endpoint='localabstract:'+name
    with socket.socket() as server:
        server.settimeout(15)
        server.bind(('127.0.0.1',0));server.listen(1)
        errors=[]
        def serve():
            try:relay(server,t.hostname,443 if t.scheme=='https' else 80)
            except (OSError,TimeoutError) as e:errors.append(type(e).__name__)
        pid=threading.Thread(target=serve,daemon=True)
        p.raw('reverse','--no-rebind',endpoint,'tcp:'+str(server.getsockname()[1]))
        try:
            pid.start()
            return s("curl -q -sS -o /dev/null --abstract-unix-socket "+name+" --max-time 15 -w '%{http_code} %{size_download} %{ssl_verify_result}' "+url,20)
        except (RuntimeError,subprocess.TimeoutExpired):return 'unavailable'
        finally:
            p.raw('reverse','--remove',endpoint)
            pid.join(timeout=4)
            require(endpoint not in p.raw('reverse','--list'),'stale route')
def main(label):
    require(re.fullmatch('[a-z0-9-]+',label) and not (L/('relay-'+label+'.json')).exists(),'new label')
    require(s('getprop ro.ctc.revision')==rev and p.raw('get-state')=='device','known Android')
    result={'utc':stamp(),'route':'Android curl through USB to a fixed TCP destination, PC uplink','http':{}}
    for key,url in urls.items():
        require(s('settings get global '+key)==url,'selection')
        status=check(url)
        print(key,status,flush=True)
        result['http'][key]=status
    result['removed']=True
    log('relay-'+label+'.json',result)
if __name__=='__main__':main(sys.argv[1])

