"""Run from the repository root with py -3.11 -m unittest discover -s tests."""
import hashlib, json, os, shutil, subprocess, tempfile, threading, unittest, urllib.request as net, urllib.error, wave
from pathlib import Path
from unittest.mock import patch

temp = tempfile.TemporaryDirectory()
os.environ['SAS_EXPLICIT_HOME'] = temp.name
import app
import studio


class LocalTest(unittest.TestCase):
    @staticmethod
    def tensor(path):
        head=json.dumps({'x':{'dtype':'F32','shape':[1],'data_offsets':[0,4]}}).encode()
        head+=b' '*(-len(head)%8)
        path.write_bytes(len(head).to_bytes(8,'little')+head+bytes(4))

    def test_incomplete_voice_files_block_jobs_and_refresh_after_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            model=Path(tmp)
            studio.write(model/'config.json',{'tts_model_type':'base'})
            for name in ('preprocessor_config.json','generation_config.json','tokenizer.json'):
                studio.write(model/name,{'key':'value'})
            self.tensor(model/'model.safetensors')
            tokenizer=model/'speech_tokenizer'
            with patch.dict(studio.cfg,qwen=tmp,encoder=str(model/'bad.safetensors')), \
                    patch.object(studio,'runtime_checks',return_value={'声音引擎':True}):
                self.assertFalse(studio.diagnostics()['Qwen3-TTS'])
                before=list(studio.JOBS.iterdir())
                with self.assertRaisesRegex(ValueError,'speech_tokenizer'):
                    studio.start('voice',{})
                self.assertEqual(before,list(studio.JOBS.iterdir()))
                tokenizer.mkdir()
                for name in ('config.json','preprocessor_config.json'):
                    studio.write(tokenizer/name,{'key':'value'})
                target=tokenizer/'model.safetensors'
                self.tensor(target)
                self.assertTrue(studio.diagnostics()['Qwen3-TTS'])
                target.write_bytes(target.read_bytes()[:-1])
                self.assertFalse(studio.diagnostics()['Qwen3-TTS'])
                self.tensor(target)
                studio.write(model/'config.json',{'tts_model_type':'custom_voice'})
                self.assertIn('Base',studio.voice_issue(model))

    def test_incomplete_encoder_and_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            a,b=folder/'a.safetensors',folder/'b.safetensors'
            for data in (b'',b'version https://git-lfs.github.com/spec/v1',bytes(64)):
                a.write_bytes(data)
                self.assertFalse(studio.tensor_present(a))
            self.tensor(a)
            studio.write(folder/'model.safetensors.index.json',{'weight_map':{'a':a.name,'b':b.name}})
            self.assertFalse(studio.weights_present(folder))
            self.tensor(b)
            self.assertTrue(studio.weights_present(folder))

    def test_timing_reports_the_model_and_tracks_the_dictionary(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            py=root/'python.exe'
            py.write_bytes(b'runtime')
            with patch.dict(studio.cfg,{'alignment':None}):
                self.assertEqual(studio.timing_mode(),'audio')
            with patch.dict(studio.cfg,{'alignment':{}}):
                self.assertEqual(studio.timing_mode(),'missing')
            with patch.dict(studio.cfg,{'alignment':{'python':str(py),'model':td}}):
                for name in studio.ALIGNMENT_FILES:
                    (root/name).write_bytes(b'fixture')
                self.assertEqual(studio.timing_mode(),'fa-zh')
                text,files=studio.alignment_inputs('拍，门。旁')
                self.assertEqual(text,'拍门旁')
                self.assertIn(root/'seg_dict',files)
                self.assertEqual(studio.alignment_inputs('拍2杯'),('',[]))
                (root/'seg_dict').write_bytes(b'')
                self.assertEqual(studio.timing_mode(),'missing')
                with self.assertRaises(ValueError):
                    studio.alignment_inputs(text)

    def test_same_shot_for_portrait(self):
        take = dict(plate_start=318, plate_end=418, output='current')
        self.assertEqual(studio.portrait_interval(take, 100, 'current'), (318,418))
        for change in ({'plate_start':249}, {'plate_end':619}, {'plate_start':318.0},
                       {'plate_end':417}, {'output':'stale'}, {'plate_start':None}):
            with self.assertRaises(ValueError):
                studio.portrait_interval({**take, **change}, 100, 'current')

    def test_portrait_requires_a_nonempty_mask_bound_to_the_take(self):
        with tempfile.TemporaryDirectory() as tmp:
            mask=Path(tmp)/'portrait-mask.pgm'
            header=b'P5\n720 694\n255\n'
            pixels=bytes(720*694-1)+b'\xff'
            take=header+pixels
            expected=hashlib.sha256(take).hexdigest()
            with self.assertRaisesRegex(ValueError,'遮罩'):
                studio.portrait_mask(mask,expected)
            mask.write_bytes(take)
            self.assertEqual(studio.portrait_mask(mask,expected),pixels)
            for invalid in (take[:-1],take+b'\x00',take.replace(b'P5',b'P2'),
                            header+bytes(len(pixels)),header+b'\xff'*len(pixels)):
                mask.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError,'校验失败'):
                    studio.portrait_mask(mask,studio.digest(mask))
            mask.write_bytes(take)
            for stale_signature in (None,'another take'):
                with self.assertRaisesRegex(ValueError,'校验失败'):
                    studio.portrait_mask(mask,stale_signature)

    def test_portrait_color_match_uses_only_known_sdr_tags(self):
        self.assertEqual(studio.portrait_color_filter({}),'')
        self.assertEqual(studio.portrait_color_filter(dict(color_space='bt709',color_range='tv')),
                         ',setparams=colorspace=bt709:range=tv')
        for transfer in ('smpte2084','arib-std-b67','bt709,untrusted_filter'):
            self.assertEqual(studio.portrait_color_filter(dict(color_space='bt709',color_transfer=transfer)),'')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
    def test_portrait_composes_local_edit_and_keeps_the_complete_audio_and_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            camera,raw,film=(root/name for name in ('camera.mp4','raw.mp4','merged.mp4'))
            mask=root/'portrait-mask.pgm'

            def ffmpeg(*args):
                return subprocess.check_output(['ffmpeg','-v','error','-nostdin',*map(str,args)],timeout=30)

            def clip(path,height,duration,color,*color_tags):
                ffmpeg('-f','lavfi','-i',f'color=c={color}:s=720x{height}:r=25:d={duration}',
                       '-f','lavfi','-i',f'sine=f=440:r=24000:d={duration}',
                       '-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p',
                       *color_tags,'-c:a','aac',path)

            clip(camera,1280,11,'0x4080a0','-colorspace','bt709','-color_primaries','bt709',
                 '-color_trc','bt709','-color_range','tv')
            clip(raw,694,1,'0xe02070')
            pixels=bytearray(720*694)
            for y in range(300,380):
                pixels[y*720+300:y*720+420]=b'\xff'*120
            mask.write_bytes(b'P5\n720 694\n255\n'+pixels)
            meta=dict(plate_start=250,plate_end=275,output=studio.digest(raw),
                      portrait_mask_sha256=studio.digest(mask))
            with self.assertRaisesRegex(ValueError,'校验失败'):
                studio.compose_portrait(camera,raw,film,{**meta,'portrait_mask_sha256':'stale'},mask)
            self.assertFalse(film.exists())
            v=studio.compose_portrait(camera,raw,film,meta,mask)
            self.assertEqual((v['width'],v['height'],v['nb_frames'],v['avg_frame_rate']),(720,1280,'25','25/1'))
            self.assertEqual((v['color_space'],v['color_range']),('bt709','tv'))
            self.assertAlmostEqual(float(v['duration']),1.)

            def audio(path):
                return ffmpeg('-i',path,'-map','0:a','-c:a','copy','-f','adts','-')

            self.assertEqual(audio(film),audio(raw))

            def yuv(path,frame):
                return ffmpeg('-i',path,'-vf',f'trim=start_frame={frame}','-frames:v','1',
                              '-pix_fmt','yuv420p','-f','rawvideo','-')

            def at(data,height,x,y):
                luma=y*720+x
                chroma=y//2*360+x//2+720*height
                return data[luma],data[chroma],data[chroma+720*height//4]

            for index in (0,24):
                source=yuv(camera,250+index)
                edit=yuv(raw,index)
                output=yuv(film,index)
                for row in (219,220,500,913,914):
                    for channel,target in zip(at(output,1280,40,row),at(source,1280,40,row)):
                        self.assertLessEqual(abs(channel-target),1)
                for channel,target in zip(at(output,1280,360,560),at(edit,694,360,340)):
                    self.assertLessEqual(abs(channel-target),1)

    def test_alignment_never_skips_numbers(self):
        from unittest.mock import patch
        self.assertEqual(studio.alignment_inputs('拍一杯。'),('',[]))
        with patch.dict(studio.cfg,{'alignment':{'model':'missing'}}):
            for script in ('拍2杯','A杯','，。','20%'):
                self.assertEqual(studio.alignment_inputs(script),('',[]))
            with self.assertRaises(ValueError):
                studio.alignment_inputs('拍一杯。')

    def test_verify_profile_before_reusing_video(self):
        with tempfile.TemporaryDirectory() as td:
            person=Path(td)
            lib=person/'model/atlas'
            base=lib/'provider/source.mp4'
            feature=person/'model/feature/camera.npy'
            for file in (base,feature,person/'camera.mp4',lib/'atlas.npz',lib/'patches.npy',lib/'camera.npz'):
                file.parent.mkdir(parents=True,exist_ok=True)
                file.write_bytes(b'fixture')
            sig=studio.digest(base)
            studio.write(lib/'atlas.json',dict(base=str(base),base_sha=sig,sha=sig,map_sha=sig,atlas_sha=sig))
            studio.write(lib/'camera.json',dict(sha=sig,audio_encoder_features=sig))
            self.assertIn(base,studio.verified_assets(person))
            for file in (base,feature,person/'camera.mp4',lib/'atlas.npz',lib/'patches.npy',lib/'camera.npz'):
                file.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    studio.verified_assets(person)
                file.write_bytes(b'fixture')
            from unittest.mock import patch
            legacy=dict(base=str(base),sha=sig,map_sha=sig,atlas_sha=sig)
            studio.write(lib/'atlas.json',legacy)
            with patch.object(studio,'legacy_plate_hash',return_value=sig):
                self.assertIn(base,studio.verified_assets(person))
                base.write_bytes(b'altered')
                with self.assertRaises(ValueError):
                    studio.verified_assets(person)
            self.assertEqual(studio.read(lib/'atlas.json'),legacy)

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

    def test_saved_film_status_and_download_check_each_scene(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio,'JOBS',Path(tmp)):
            job,near,wide=(Path(tmp)/f'20261222000000-{i:08x}' for i in range(3))
            for folder in (job,near,wide):folder.mkdir()
            near_video,wide_video=(folder/'preview.mp4' for folder in (near,wide))
            near_bytes,wide_bytes=b'original film',b'portrait film'
            near_video.write_bytes(near_bytes)
            wide_video.write_bytes(wide_bytes)
            films={scene:dict(id=path.parent.name,hash=studio.digest(path))
                   for scene,path in (('original',near_video),('portrait',wide_video))}
            record=dict(person='host',script='短句。',seconds=1,films=films)
            studio.write(job/'job.json',record)
            route='media/'+near.name+'/video'

            def readiness():
                with self.request('api/state') as response:
                    return {scene:film['ready'] for scene,film in json.load(response)['jobs'][0]['films'].items()}

            with patch.object(studio,'digest',wraps=studio.digest) as hashed:
                self.assertEqual(readiness(),dict(original=True,portrait=True))
                self.assertEqual(readiness(),dict(original=True,portrait=True))
                checked=[call.args[0] for call in hashed.call_args_list if call.args[0].name=='preview.mp4']
                self.assertCountEqual(checked,[near_video,wide_video])
            with self.request(route,headers={'Range':'bytes=2-5'}) as response:
                self.assertEqual(response.status,206)
                self.assertEqual(response.headers['Content-Range'],f'bytes 2-5/{len(near_bytes)}')
                self.assertEqual(response.read(),near_bytes[2:6])
            for damage in (None,b'\x00\x00',wide_bytes):
                with self.subTest(damage=damage):
                    if damage is None:near_video.unlink()
                    else:near_video.write_bytes(damage)
                    # Request immediately, while the browser could still hold the last good state.
                    for headers in ({},{'Range':'bytes=0-1'}):
                        with self.assertRaises(urllib.error.HTTPError) as exc:
                            self.request(route,headers=headers)
                        self.assertEqual(exc.exception.code,404)
                    self.assertEqual(readiness(),dict(original=False,portrait=True))
                    with self.request('media/'+wide.name+'/video') as response:
                        self.assertEqual(response.read(),wide_bytes)
                    near_video.write_bytes(near_bytes)
                    self.assertEqual(readiness(),dict(original=True,portrait=True))
            self.assertEqual(studio.read(job/'job.json'),record)

    def test_saved_voice_download_uses_the_hash_registered_for_that_job(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio,'JOBS',Path(tmp)):
            first,second,unregistered=(Path(tmp)/f'20261222000000-{i:08x}' for i in range(3))
            for folder in (first,second,unregistered):folder.mkdir()
            first_wav,second_wav=(folder/'voice.wav' for folder in (first,second))
            for path,sample in ((first_wav,b'\x00\x01'),(second_wav,b'\x00\x02')):
                with wave.open(str(path),'wb') as wav:
                    wav.setparams((1,2,24000,24000,'NONE',''))
                    wav.writeframes(sample*24000)
            first_bytes,second_bytes=first_wav.read_bytes(),second_wav.read_bytes()
            (unregistered/'voice.wav').write_bytes(first_bytes)
            for folder,path in ((first,first_wav),(second,second_wav)):
                studio.write(folder/'job.json',dict(person='host',script='旧配音。',seconds=1,
                                                   hash=studio.digest(path),films={}))
            first_record=(first/'job.json').read_bytes()

            def route(folder):
                return 'media/'+folder.name+'/voice'

            def readiness():
                with self.request('api/state') as response:
                    return {job['id']:(job['voiceReady'],job['voiceCurrent'])
                            for job in json.load(response)['jobs']}

            self.assertEqual(readiness()[first.name],(True,False))
            with self.request(route(first)) as response:
                self.assertEqual(response.status,200)
                self.assertEqual(response.read(),first_bytes)
            with self.request(route(first),headers={'Range':'bytes=44-127'}) as response:
                self.assertEqual(response.status,206)
                self.assertEqual(response.headers['Content-Range'],f'bytes 44-127/{len(first_bytes)}')
                self.assertEqual(response.read(),first_bytes[44:128])

            first_wav.write_bytes(second_bytes)
            for folder in (first,unregistered):
                for headers in ({},{'Range':'bytes=0-127'}):
                    with self.subTest(job=folder.name,headers=headers):
                        with self.assertRaises(urllib.error.HTTPError) as exc:
                            self.request(route(folder),headers=headers)
                        self.assertEqual(exc.exception.code,404)
            self.assertEqual(readiness()[first.name],(False,False))
            with self.request(route(second)) as response:
                self.assertEqual(response.read(),second_bytes)

            first_wav.write_bytes(first_bytes)
            self.assertEqual(readiness()[first.name],(True,False))
            with self.request(route(first),headers={'Range':'bytes=44-'}) as response:
                self.assertEqual(response.status,206)
                self.assertEqual(response.read(),first_bytes[44:])
            self.assertEqual((first/'job.json').read_bytes(),first_record)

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

    def test_assistant(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs,urlsplit
        import setup_handoff as h
        with self.request('api/setup/prompt') as response:
            prompt=json.load(response)['prompt']
        self.assertEqual(prompt,h.PROMPT)
        self.assertNotIn(str(studio.DATA),prompt)
        self.assertNotIn(str(studio.ROOT),prompt)
        def handoff(payload):
            with self.request('api/setup/open',data=json.dumps(payload).encode(),
                             headers={'X-Studio':'local','Content-Type':'application/json'}) as r:
                return json.load(r)['result']
        with patch.object(h,'registered',return_value=True),patch.object(os,'startfile',create=True) as shell:
            schemes={'codex':'codex','antigravity':'antigravity','dsh':'dsh','wb':'workbuddy','claude':'claude'}
            for target,scheme in schemes.items():
                shell.reset_mock()
                draft=target not in {'dsh','wb'}
                self.assertEqual(handoff({'target':target}),'draft_requested' if draft else 'open_requested')
                shell.assert_called_once()
                url=shell.call_args.args[0]
                self.assertLess(len(url),2048)
                parsed=urlsplit(url)
                self.assertEqual(parsed.scheme,scheme)
                self.assertEqual(parse_qs(parsed.query),{('q' if target=='claude' else 'prompt'):[prompt]} if draft else {})
            shell.reset_mock()
            for bad in ({'target':'https://example.org'}, {'target':'codex','prompt':'unexpected'}, {'target':['wb']},{}):
                with self.assertRaises(urllib.error.HTTPError) as exc: handoff(bad)
                self.assertEqual(exc.exception.code,400)
            shell.assert_not_called()
            shell.side_effect=OSError()
            self.assertEqual(handoff({'target':'wb'}),'failed')
        with patch.object(h,'registered',return_value=False):
            self.assertEqual(handoff({'target':'dsh'}),'unavailable')

    def test_validation(self):
        for txt in ('   ','字'*121,42):
            with self.assertRaises(ValueError):studio.text(txt,120)
        with self.assertRaises(ValueError):studio.profile('../')
        self.assertEqual(studio.text(' 短句 ',120),'短句')

class VoiceRecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.jobs=self.root/'jobs'
        self.jobs.mkdir()
        self.person=self.root/'person'
        for name in (*studio.VISUAL_FILES,'out/ref.wav','text/ref.txt'):
            path=self.person/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'fixture')
        self.model=self.root/'qwen'
        self.model.mkdir()
        self.model_config=self.model/'config.json'
        self.model_config.write_text('{}','utf8')
        self.weights=self.model/'model.safetensors'
        self.weights.write_bytes(b'weights')
        self.runtime=self.root/'python.exe'
        self.runtime.write_bytes(b'runtime')
        self.encoder=self.root/'encoder'
        self.encoder.write_bytes(b'encoder')
        self.settings_path=self.root/'settings.json'
        self.settings=dict(existing=str(self.person),qwen=str(self.model),scene=str(self.root/'scene.py'),
                           tts_python=str(self.runtime),encoder=str(self.encoder))
        studio.write(self.settings_path,self.settings)
        for change in (patch.multiple(studio,JOBS=self.jobs,CFG=self.settings_path),patch.dict(studio.cfg,self.settings,clear=True)):
            change.start()
            self.addCleanup(change.stop)
        self.req=dict(person='host',script='拍门。')

    def directory(self,index):
        path=self.jobs/f'20261124000000-{index:08x}'
        path.mkdir()
        return path

    def synth(self,action,path,person):
        self.assertEqual(action,'synth')
        with wave.open(str(path/'voice.wav'),'wb') as wav:
            wav.setparams((1,2,24000,24000,'NONE',''))
            wav.writeframes(b'\0\1'*24000)

    def status(self,path):
        row=studio.summary(path)
        studio.voice_status([row],{'host'})
        return row['voiceReady'],row['voiceCurrent']

    def test_same_script_recovers_from_a_changed_or_missing_wave(self):
        first=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth) as synth:
            self.assertEqual(studio.create_voice(first,self.req),first.name)
            original=(first/'job.json').read_bytes()
            self.assertEqual(self.status(first),(True,True))
            self.assertEqual(studio.create_voice(self.directory(2),self.req),first.name)
            self.assertEqual(synth.call_count,1)
            (first/'voice.wav').write_bytes(b'corrupt')
            self.assertEqual(self.status(first),(False,False))
            second=self.directory(3)
            self.assertEqual(studio.create_voice(second,self.req),second.name)
            self.assertEqual(synth.call_count,2)
            (second/'voice.wav').unlink()
            self.assertEqual(self.status(second),(False,False))
            third=self.directory(4)
            self.assertEqual(studio.create_voice(third,self.req),third.name)
            self.assertEqual(self.status(third),(True,True))
            newest=self.directory(5)
            studio.write(newest/'job.json',studio.read(third/'job.json'))
            self.assertEqual(self.status(newest),(False,False))
            self.assertEqual(studio.create_voice(self.directory(6),self.req),third.name)
            self.assertEqual(synth.call_count,3)
        self.assertEqual((first/'job.json').read_bytes(),original)

    def test_only_voice_inputs_invalidate_the_cache(self):
        first=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth):
            studio.create_voice(first,self.req)
        (self.person/studio.VISUAL_FILES[0]).write_bytes(b'new visual weights')
        self.assertEqual(self.status(first),(True,True))
        for path,change in ((self.person/'text/ref.txt',b'new transcript'),
                            (self.person/'out/ref.wav',b'new reference'),
                            (self.model_config,b'{"sample_rate":24000}')):
            with self.subTest(path=path):
                original=path.read_bytes()
                path.write_bytes(change)
                self.assertEqual(self.status(first),(True,False))
                path.write_bytes(original)
                self.assertEqual(self.status(first),(True,True))
        self.weights.write_bytes(b'new weights')
        self.assertEqual(self.status(first),(True,False))

    def test_runtime_and_qwen_library_are_part_of_the_signature(self):
        first=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth):
            studio.create_voice(first,self.req)
        for setting,path in (('tts_python',self.root/'other.exe'),('qwen_lib',self.root/'library')):
            with self.subTest(setting=setting):
                if setting=='tts_python':
                    path.write_bytes(b'other')
                else:
                    path.mkdir()
                settings={**self.settings,setting:str(path)}
                studio.write(self.settings_path,settings)
                try:
                    with self.assertRaisesRegex(ValueError,'重启'):
                        studio.create_voice(self.directory(2 if setting=='tts_python' else 3),self.req)
                    with patch.dict(studio.cfg,settings,clear=True):
                        self.assertEqual(self.status(first),(True,False))
                finally:
                    studio.write(self.settings_path,self.settings)
                self.assertEqual(self.status(first),(True,True))

    def test_standard_qwen_installation_detects_an_in_place_upgrade(self):
        site=self.root/'Lib/site-packages'
        metadata=site/'qwen_tts-0.1.dist-info/METADATA'
        module=site/'qwen_tts/__init__.py'
        for path,content in ((metadata,'Version: 0.1'),(module,'VERSION = 1')):
            path.parent.mkdir(parents=True)
            path.write_text(content,'utf8')
        first=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth):
            studio.create_voice(first,self.req)
        for path,change in ((metadata,'Version: 0.2'),(module,'VERSION = 2')):
            with self.subTest(path=path):
                original=path.read_text('utf8')
                path.write_text(change,'utf8')
                self.assertEqual(self.status(first),(True,False))
                path.write_text(original,'utf8')
                self.assertEqual(self.status(first),(True,True))

    def test_only_explicit_updates_can_use_frozen_legacy_audio(self):
        first=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth):
            studio.create_voice(first,self.req)
        job=studio.read(first/'job.json')
        old_film=self.directory(2)
        (old_film/'preview.mp4').write_bytes(b'old film')
        intact=self.directory(5)
        (intact/'preview.mp4').write_bytes(b'intact studio film')
        studio_film=dict(id=intact.name,signature='studio',hash=studio.digest(intact/'preview.mp4'))
        job.update(signature='old-format',films={'original':dict(id=old_film.name,signature='old',hash='old')})
        studio.write(first/'job.json',job)
        self.assertEqual(self.status(first),(True,False))
        req=dict(voice=first.name,scene='original')
        output=self.directory(3)
        with patch.object(studio,'cmd') as cmd:
            with self.assertRaisesRegex(ValueError,'重新配音'):
                studio.render(output,req)
            with self.assertRaisesRegex(ValueError,'重新配音'):
                studio.render(output,{**req,'scene':'studio','frozen':True})
            cmd.assert_not_called()
        job['films']['studio']=studio_film
        studio.write(first/'job.json',job)
        (self.person/'text/ref.txt').unlink()
        self.render_in_mode(output,{**req,'frozen':True},'insufficient')
        rendered=studio.read(first/'job.json')
        self.assertEqual(rendered['films']['original']['alignment'],'insufficient')
        self.assertEqual(rendered['signature'],'old-format')
        self.assertEqual(rendered['films']['studio'],studio_film)
        self.assertEqual((intact/'preview.mp4').read_bytes(),b'intact studio film')
        self.assertEqual((old_film/'preview.mp4').read_bytes(),b'old film')
        (first/'voice.wav').unlink()
        with self.assertRaisesRegex(ValueError,'重新配音'):
            studio.render(self.directory(4),{**req,'frozen':True})

    def render_in_mode(self,output,req,mode):
        def render(action,path,person):
            self.assertEqual(action,'render')
            (path/'preview.mp4').write_bytes(b'new film')
            if mode is not None:
                manifest=path/'take/dryvoice/render.json'
                manifest.parent.mkdir(parents=True)
                studio.write(manifest,{'timing_mode':mode})
        with (patch.object(studio,'cmd',side_effect=render),
              patch.object(studio,'video_info',return_value={'duration':1,'width':720,'height':694})):
            self.assertEqual(studio.render(output,req),req['voice'])

    def test_alignment_reports_renderer_output_and_supports_old_hosts(self):
        for index,mode in enumerate(('fa-zh','audio',None),1):
            with self.subTest(mode=mode),patch.object(studio,'history',return_value=[]):
                source=self.directory(index)
                with patch.object(studio,'cmd',side_effect=self.synth):
                    studio.create_voice(source,self.req)
                req=dict(voice=source.name,scene='original')
                self.render_in_mode(self.directory(index+10),req,mode)
                self.assertEqual(studio.read(source/'job.json')['films']['original']['alignment'],mode or 'audio')

    def test_film_cache_is_bound_to_its_transcript_and_wave(self):
        source=self.directory(1)
        with patch.object(studio,'cmd',side_effect=self.synth):
            studio.create_voice(source,self.req)
        req=dict(voice=source.name,scene='original')
        first=self.directory(2)
        self.render_in_mode(first,req,'audio')
        req['frozen']=True
        with patch.object(studio,'cmd') as cmd:
            self.assertEqual(studio.render(self.directory(3),req),source.name)
            cmd.assert_not_called()
        (first/'preview.mp4').write_bytes(b'bad film')
        repair=self.directory(6)
        self.render_in_mode(repair,req,'audio')
        self.assertEqual(studio.read(source/'job.json')['films']['original']['id'],repair.name)
        job=studio.read(source/'job.json')
        job['script']='喝水。'
        studio.write(source/'job.json',job)
        self.render_in_mode(self.directory(4),req,'audio')
        job=studio.read(source/'job.json')
        with wave.open(str(source/'voice.wav'),'wb') as wav:
            wav.setparams((1,2,24000,24000,'NONE',''))
            wav.writeframes(b'\0\2'*24000)
        job['hash']=studio.digest(source/'voice.wav')
        studio.write(source/'job.json',job)
        self.render_in_mode(self.directory(5),req,'audio')


class AlignmentInstallTest(unittest.TestCase):
    def setUp(self):
        import install
        from unittest.mock import patch
        self.installer=install
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)
        self.dest=self.root/'runtime'
        self.python=self.dest/'face/Scripts/python.exe'
        self.python.parent.mkdir(parents=True)
        self.python.write_bytes(b'fixture')
        self.settings=dict(python=str(self.python),tts_python=str(self.dest/'voice/Scripts/python.exe'),
                           qwen=str(self.root/'models/tts/Qwen3-TTS'),custom={'keep':'原设置'})
        self.config=self.root/'settings.json'
        self.save()
        self.model=self.root/'models/alignment/fa-zh'
        self.model.mkdir(parents=True)
        for name in studio.ALIGNMENT_FILES:
            (self.model/name).write_bytes(b'local model fixture')
        self.invoke=self.enterContext(patch.object(install,'invoke'))
        self.real_verify=install.verify_alignment
        self.verify=self.enterContext(patch.object(install,'verify_alignment'))

    def save(self):
        self.config.write_text(json.dumps(self.settings,ensure_ascii=False,indent=4),'utf-8-sig')
        self.original=self.config.read_bytes()

    def run_install(self):
        return self.installer.install_alignment(self.settings,self.config,self.dest)

    def test_standard_local_alignment_installed_after_verification(self):
        def verify(python,model):
            self.assertEqual(self.config.read_bytes(),self.original)
            self.assertEqual((python,model),(self.python,self.model))
        self.verify.side_effect=verify
        self.assertTrue(self.run_install())
        updated=json.loads(self.config.read_text('utf8'))
        self.assertEqual(updated.pop('alignment'),dict(python=str(self.python),model=str(self.model)))
        self.assertEqual(updated,self.settings)
        calls=[list(map(str,call.args)) for call in self.invoke.call_args_list]
        self.assertEqual(len(calls),3)
        self.assertIn('torchaudio==2.7.1',calls[0])
        self.assertIn('https://download.pytorch.org/whl/cpu',calls[0])
        self.assertIn('funasr==1.4.16',calls[1])
        self.assertIn('pypinyin==0.54.0',calls[1])
        for call in calls[:2]:
            self.assertEqual(call[-2:],['-c',str(studio.ROOT/'requirements/face.txt')])
        self.assertEqual(calls[-1],[str(self.python),'-m','pip','check'])

    def test_missing_and_empty_local_weights_never_install(self):
        for name in studio.ALIGNMENT_FILES:
            file=self.model/name
            for empty in (False,True):
                file.unlink()
                if empty:file.touch()
                self.assertFalse(self.run_install())
                self.assertEqual(self.config.read_bytes(),self.original)
                self.invoke.assert_not_called()
                self.verify.assert_not_called()
                file.write_bytes(b'fixture')

    def test_explicit_null_and_custom_alignment_preserved(self):
        for alignment in (None,{},dict(python='custom',model='elsewhere')):
            self.settings['alignment']=alignment
            self.save()
            self.assertFalse(self.run_install())
            self.assertEqual(self.config.read_bytes(),self.original)
            self.invoke.assert_not_called()
            self.verify.assert_not_called()

    def test_custom_runtime_and_library_never_changed(self):
        original=dict(self.settings)
        for key,value in (('python','custom.exe'),('tts_python','custom.exe'),('qwen_lib','custom-lib')):
            self.settings={**original,key:value}
            self.save()
            with self.assertRaises(SystemExit):self.run_install()
            self.assertEqual(self.config.read_bytes(),self.original)
        self.invoke.assert_not_called()
        self.verify.assert_not_called()

    def test_missing_standard_python_does_not_create_environment(self):
        self.python.unlink()
        with self.assertRaises(SystemExit):self.run_install()
        self.invoke.assert_not_called()
        self.verify.assert_not_called()
        self.assertEqual(self.config.read_bytes(),self.original)

    def test_pip_and_model_failures_leave_configuration_unchanged(self):
        import subprocess
        self.invoke.side_effect=subprocess.CalledProcessError(1,['pip'])
        with self.assertRaises(subprocess.CalledProcessError):self.run_install()
        self.verify.assert_not_called()
        self.assertEqual(self.config.read_bytes(),self.original)
        self.invoke.side_effect=None
        for error in (subprocess.CalledProcessError(1,['verify']),OSError('broken python'),
                      subprocess.TimeoutExpired(['verify'],180)):
            self.verify.side_effect=error
            with self.assertRaises(type(error)):self.run_install()
            self.assertEqual(self.config.read_bytes(),self.original)

    def test_changes_during_installation_are_preserved(self):
        changed={**self.settings,'alignment':None,'manual':'用户修改'}
        def edit(*args):self.config.write_text(json.dumps(changed),'utf8')
        self.verify.side_effect=edit
        with self.assertRaises(SystemExit):self.run_install()
        self.assertEqual(json.loads(self.config.read_text('utf8')),changed)

    def test_stale_settings_not_used(self):
        self.config.write_text(json.dumps({**self.settings,'alignment':None}),'utf8')
        with self.assertRaises(SystemExit):self.run_install()
        self.invoke.assert_not_called()

    def test_alignment_flag_skips_base_installation(self):
        from unittest.mock import patch
        with patch.object(studio,'DATA',self.root),patch.object(studio,'CFG',self.config), \
             patch.object(self.installer.shutil,'which',return_value='ffmpeg'),patch.dict(os.environ):
            self.installer.main(['--alignment'])
        self.assertEqual(self.invoke.call_count,3)
        self.assertFalse(any('venv' in call.args or '-r' in call.args for call in self.invoke.call_args_list))

    def test_default_install_adds_alignment_after_base_environments(self):
        from unittest.mock import patch
        with patch.object(studio,'DATA',self.root),patch.object(studio,'CFG',self.config), \
             patch.object(self.installer.shutil,'which',return_value='ffmpeg'),patch.dict(os.environ):
            self.installer.main([])
        calls=[list(map(str,call.args)) for call in self.invoke.call_args_list]
        self.assertTrue(any('venv' in call for call in calls))
        self.assertEqual(calls[-1],[str(self.python),'-m','pip','check'])
        self.verify.assert_called_once_with(self.python,self.model)

    def test_offline_verification_is_isolated_cpu_and_blocks_network(self):
        from unittest.mock import patch
        # Exercise the real verifier, with only its process launch mocked.
        with patch.object(self.installer.subprocess,'run') as run:
            self.real_verify(self.python,self.model)
        args=run.call_args.args[0]
        self.assertEqual(args[:5],[str(self.python),'-I','-B','-X','utf8'])
        self.assertEqual(args[-1],str(self.model))
        code=args[args.index('-c')+1]
        self.assertIn("HF_HUB_OFFLINE='1'",code)
        self.assertIn("CUDA_VISIBLE_DEVICES=''",code)
        self.assertIn('socket.socket.connect_ex',code)
        self.assertIn("device='cpu'",code)
        self.assertIn('trust_remote_code=False',code)
        self.assertTrue(run.call_args.kwargs['check'])
        self.assertEqual(run.call_args.kwargs['timeout'],180)


if __name__=='__main__':
    unittest.main()
