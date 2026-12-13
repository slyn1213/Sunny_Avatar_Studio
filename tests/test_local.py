"""Run from the repository root with py -3.11 -m unittest discover -s tests."""
import json, os, tempfile, threading, unittest, urllib.request as net, urllib.error
from pathlib import Path

temp = tempfile.TemporaryDirectory()
os.environ['SAS_EXPLICIT_HOME'] = temp.name
import app
import studio


class LocalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url='http://127.0.0.1:%d/' % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        temp.cleanup()

    def request(self,route,**kw):
        return net.urlopen(net.Request(self.url+route,**kw),timeout=8)

    def test_first_visit(self):
        with self.request('api/state') as r:
            s=json.load(r)
            self.assertEqual(s['jobs'],[])
            self.assertEqual(s['people'],[])
            self.assertFalse(s['checks']['人像引擎'])
        with self.request('') as r:
            self.assertIn(b'Sunny Avatar Studio',r.read())

    def test_default_does_not_open_legacy_library(self):
        import subprocess,sys
        with tempfile.TemporaryDirectory() as root:
            legacy=Path(root)/'Sunny_Avatar_Studio'
            legacy.mkdir()
            (legacy/'settings.json').write_text('this must never be read','utf8')
            env=dict(os.environ,LOCALAPPDATA=root,SUNNY_STUDIO_HOME=str(legacy))
            env.pop('SAS_EXPLICIT_HOME',None)
            code=("import studio; assert studio.DATA==studio.PUBLIC; "
                  "assert studio.DATA.name=='Sunny_Avatar_Studio_Community'; "
                  "assert not studio.profiles() and not studio.history()")
            subprocess.run([sys.executable,'-B','-c',code],env=env,cwd=studio.ROOT,check=True)
            self.assertEqual(list(legacy.iterdir()),[legacy/'settings.json'])

    def test_range(self):
        with self.request('mark.svg',headers={'Range':'bytes=0-3'}) as r:
            self.assertEqual(r.status,206)
            self.assertEqual(r.read(),b'<svg')

    def test_deny(self):
        for route,kw,code in [
          ('api/state',{'headers':{'Origin':'https://example.org'}},403),
          ('api/train',{'data':b'fail'},403),
          ('api/voice',{'data':b'{}','headers':{'X-Studio':'local'}},400),
          ('media/host/../settings.json',{},404),
          ('media/host/poster',{},404),('media/host/reference',{},404),
          ('media/host/studio',{},404),('engine/worker.py',{},404),('settings.json',{},404)]:
            with self.assertRaises(urllib.error.HTTPError) as exc:self.request(route,**kw)
            self.assertEqual(exc.exception.code,code)
        self.assertFalse(list(studio.JOBS.iterdir()))

    def test_validation(self):
        for txt in ('   ','字'*121,42):
            with self.assertRaises(ValueError):studio.text(txt,120)
        with self.assertRaises(ValueError):studio.profile('../')
        self.assertEqual(studio.text(' 短句 ',120),'短句')

if __name__=='__main__':
    unittest.main()
