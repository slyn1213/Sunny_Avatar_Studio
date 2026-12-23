"""Loopback web application. Media is streamed only from this user's collection."""
import argparse, hashlib, json, mimetypes, os, re, sys, time, webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--port',type=int,default=8765)
    cli.add_argument('--no-open',action='store_true')
    cli.add_argument('--data-dir',type=Path)
    args=cli.parse_args()
    os.environ.pop('SAS_EXPLICIT_HOME',None)
    if args.data_dir:
        os.environ['SAS_EXPLICIT_HOME']=str(args.data_dir.resolve())
import studio as db
import setup_handoff


@lru_cache(maxsize=4096)
def film_digest(path,stamp):
    return db.digest(path)


def state_with_films():
    state=db.state()
    for job in state['jobs']:
        for film in job.get('films',{}).values():
            try:
                path=db.folder(db.JOBS,film['id'])/'preview.mp4'
                film['ready']=film_digest(path,db.file_stamp(path))==film.get('hash')
            except (OSError,KeyError,TypeError,ValueError):
                film['ready']=False
    return state


def registered_film_hash(film_id):
    for path in sorted(db.JOBS.glob('*/job.json'),reverse=True):
        try:job=db.read(path)
        except (OSError,ValueError):continue
        for film in job.get('films',{}).values():
            if film.get('id')==film_id:
                return film.get('hash')
    return None


def stream_stamp(fp):
    stat=os.fstat(fp.fileno())
    return stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns


class Handler(BaseHTTPRequestHandler):
    def reply(self,code,body):
        blob=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(blob)));self.end_headers();self.wfile.write(blob)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Cache-Control','no-store')
        super().end_headers()
    def same(self):
        host=f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host')==host and self.headers.get('Origin','http://'+host)=='http://'+host and self.headers.get('Sec-Fetch-Site','none') in ('same-origin','none')
    def do_POST(self):
        if not self.same() or self.headers.get('X-Studio')!='local':return self.reply(403,{})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if self.path=='/api/setup/open':
                if not 0<size<=100 or self.headers.get('Content-Type','').split(';')[0]!='application/json':
                    raise ValueError('启动请求无效。')
                req=json.loads(self.rfile.read(size))
                if not isinstance(req,dict) or set(req)!={'target'}:
                    raise ValueError('只接受应用编号。')
                return self.reply(200,setup_handoff.launch(req['target']))
            if self.path=='/api/train':
                if not 0<size<=2*1024**3:raise ValueError('视频大小需在 2 GB 以内')
                name=db.text(unquote(self.headers.get('X-Name','')),24)
                offset=float(self.headers.get('X-Start','0'))
                if not 0<=offset<=82:raise ValueError('请核对取音起点。')
                tmp=db.DATA/(db.key()+'.part')
                try:
                    with open(tmp,'xb')as f:
                        while size:
                            b=self.rfile.read(min(size,2**20))
                            if not b:raise ValueError('视频读取中断')
                            f.write(b);size-=len(b)
                    ret=db.start('train',dict(name=name,start=offset),tmp)
                finally:tmp.unlink(missing_ok=True)
            elif self.path in ('/api/voice','/api/render') and 0<size<10000:
                req=json.loads(self.rfile.read(size))
                if not isinstance(req,dict):raise ValueError('请求格式错误')
                ret=db.start(self.path[5:],req)
            else:return self.reply(404,{})
            self.reply(202,ret)
        except Exception as e:self.reply(400,dict(message=str(e)))
    def media(self,path):
        if path in ['/','/studio.css','/studio.js','/mark.svg']:
            return db.ROOT/'web'/('index.html' if path=='/' else path[1:])
        m=re.fullmatch(r'/media/(host|\d{14}-[a-f0-9]{8})/(poster|reference|studio|voice|video)',path)
        if not m:raise ValueError()
        k,what=m.groups()
        if k=='host' and not db.cfg.get('existing'):raise ValueError()
        if what=='studio' and k=='host':return db.DATA/'studio.jpg'
        if what=='poster':return db.DATA/'host.jpg' if k=='host' else db.profile(k)/'poster.jpg'
        if what=='reference':return db.profile(k)/'out/ref.wav'
        return db.folder(db.JOBS,k)/{'voice':'voice.wav','video':'preview.mp4'}[what]
    def do_GET(self):
        if not self.same():return self.reply(403,{})
        path=urlsplit(self.path).path
        if path=='/api/state':return self.reply(200,state_with_films())
        if path=='/api/setup/prompt':return self.reply(200,dict(prompt=setup_handoff.PROMPT))
        try:
            f=self.media(path);fp=f.open('rb')
        except (ValueError,OSError,KeyError):return self.reply(404,{})
        with fp:
            try:
                stamp=stream_stamp(fp)
                verified=None
                if f.name in ('preview.mp4','voice.wav'):
                    expected=(db.read(f.with_name('job.json')).get('hash') if f.name=='voice.wav'
                              else registered_film_hash(f.parent.name))
                    if not expected or hashlib.file_digest(fp,'sha256').hexdigest()!=expected:
                        return self.reply(404,{})
                    if stream_stamp(fp)!=stamp:
                        return self.reply(404,{})
                    verified=stamp
            except (ValueError,OSError,KeyError):return self.reply(404,{})
            self.stream(f,fp,stamp[0],verified)
    def stream(self,f,fp,size,verified):
        r=self.headers.get('Range','');start,end=0,size-1
        if r:
            m=re.fullmatch('bytes=([0-9]{1,14})-([0-9]{0,14})',r)
            if not m:return self.reply(416,{})
            start=int(m[1]);end=min(end,int(m[2]or end))
            if start>end:return self.reply(416,{})
        self.send_response(206 if r else 200)
        if r:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Content-Type',mimetypes.guess_type(str(f))[0]or'application/octet-stream')
        self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1))
        self.end_headers()
        try:
            fp.seek(start)
            while start<=end:
                block=fp.read(min(256*1024,end-start+1))
                if not block or (verified is not None and stream_stamp(fp)!=verified):
                    self.close_connection=True
                    break
                self.wfile.write(block);start+=len(block)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
if __name__=='__main__':
    url=f'http://127.0.0.1:{args.port}/'
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError:
        import urllib.request
        if not args.no_open:
            try:
                with urllib.request.urlopen(url+'api/state',timeout=2) as f:
                    ok=json.load(f).get('workspace')==db.WORKSPACE
                if ok:webbrowser.open(url);sys.exit()
            except Exception:pass
        raise
    print(url,flush=True)
    if not args.no_open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
