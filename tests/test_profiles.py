import json
from pathlib import Path
import tempfile
import time
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import app
import profiles as m
import launch
import cards
from test_cards import fixture


class Profiles(unittest.TestCase):
    def test_mednafen(self):
        import mednafen as med
        with tempfile.TemporaryDirectory() as d:
            data=Path(d).resolve()
            exe=data/'mednafen.exe'
            paths=['game.cue','bios.bin',str(exe)]
            self.assertTrue(med.selected(paths))
            self.assertFalse(med.selected(['','','duckstation.exe']))
            self.assertNotEqual(med.card(data).path, cards.Card(data).path)
            with patch.object(m,'verify',return_value=(exe,'game.cue','bios.bin',data)), \
                 patch.object(med.subprocess,'call',return_value=0) as call:
                (data/'stdout.txt').write_text('Using module: psx   Initializing video')
                m.run(paths,dict(m.DEFAULT,speed=5))
                argv=call.call_args.args[0]
                self.assertIn('Reforged.%x',argv)
                self.assertIn('5',argv)
                self.assertEqual(call.call_args.kwargs['env']['MEDNAFEN_HOME'],str(data))
                self.assertNotIn('HOME',call.call_args.kwargs['env'])
                self.assertTrue(med.card(data).path.exists())
                self.assertFalse(cards.Card(data).path.exists())
                self.assertIn('gamepad.start keyboard 0x0 40',(data/'mednafen.cfg').read_text())

    def test_graphics(self):
        p=m.fresh()['profiles']['Default']
        for name,(scale,flt,color,flags) in m.PRESETS.items():
            m.preset(p,name)
            ini=m.compile_ini(p,Path('bios.bin'))
            for v in [f'ResolutionScale = {scale}',f'TextureFilter = {flt}',f'DitheringMode = {color}']:
                self.assertIn(v,ini)
            self.assertEqual('PGXPEnable = true' in ini,name!='Original')
        p['features']=['sharpen','wide']
        ini=m.compile_ini(p,Path('bios.bin'))
        for key in ['simple-sharpen','AspectRatio = 16:9','Force4_3For24Bit = true']:
            self.assertIn(key,ini)
        m.preset(p,'Original')
        self.assertNotIn('PostProcessing',m.compile_ini(p,Path('bios.bin')))

    def test_reject(self):
        for features in [['perspective'],['wide','native'],['unknown'],[{}]]:
            with self.assertRaises(ValueError):
                m.check(dict(m.DEFAULT,features=features))
        with patch.dict(m.MANIFEST,serial='SLES'),self.assertRaises(ValueError):
            m.check(m.DEFAULT)
        with self.assertRaises((ValueError,OSError)):
            m.verify(['missing.cue','',''])

    def test_input(self):
        for i,pad in enumerate(m.CHOICES['pad']):
            p=dict(m.DEFAULT,pad=pad,states=True,mouse=False,speed=5)
            ini=m.compile_ini(p,Path('a.bin'))
            self.assertIn('Keyboard/Enter',ini)
            self.assertIn('Keyboard/F2',ini)
            self.assertIn('FastForwardSpeed = 5',ini)
            self.assertNotIn('Macro',ini)
            self.assertEqual('SDL-' in ini,i<2)
            if i<2:
                self.assertIn(f'SDL-{i}/Start',ini)

    def test_patch_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            with self.assertRaisesRegex(ValueError,'patch'):
                launch.play(None,None,root,'',False,wide=True)
            file=root/'gamesettings/SLUS-00597.ini'
            cards.atomic(file,b'custom')
            with self.assertRaisesRegex(ValueError,'override'):
                launch.play(None,None,root,'',False)
            self.assertEqual(file.read_bytes(),b'custom')


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        path=self.root/'profiles.json'
        self.path=path
        for p in (patch.object(m,'DATA',self.root/'runtime'),patch.object(m,'CONFIG',path),
                  patch.object(m,'save',lambda db,f=m.save:f(db,path)),
                  patch.object(m,'load',lambda f=m.load:f(path))):
            p.start()
            self.addCleanup(p.stop)
        self.a=app.App()
        self.addCleanup(self.a.quit_app)
        self.a.update()

    def wait(self):
        end=time.monotonic()+5
        while self.a.busy and time.monotonic()<end:
            time.sleep(.02)
            self.a.update()
        self.assertFalse(self.a.busy)

    def test_wizard(self):
        a=self.a
        self.assertEqual(a.page,'Setup')
        with self.assertLogs(level='ERROR'), patch.object(app.msg,'showerror') as error:
            a.validate_files(['invalid.cue','',''])
            self.wait()
            error.assert_called_once()
            self.assertFalse(self.path.exists())
        with patch.object(m,'verify',return_value=('e','c','b','d')):
            a.validate_files(['c','b','e'])
            self.wait()
        self.assertEqual(m.load()['paths'],['c','b','e'])
        with patch.object(m,'run',return_value=125):
            a.start(False)
            self.wait()
        self.assertEqual(m.load()['seconds'],125)
        self.assertEqual(m.load()['recent'],['Default'])

    def test_layout(self):
        self.a.db['paths'][0]='example.cue'
        for size in ['910x620','1100x690','1340x760']:
            self.a.geometry(size)
            for page in ['Setup']+app.PAGES:
                self.a.show(page)
                self.a.update()
                if page!='Home':
                    inner=self.a.inner
                    self.assertLessEqual(inner.winfo_reqheight(),inner.winfo_height(),(page,size))
                    self.assertLessEqual(inner.winfo_reqwidth(),inner.winfo_width(),(page,size))

    def test_med_layout(self):
        self.a.geometry('910x620')
        self.a.db['paths']=['test.cue','bios.bin','mednafen.exe']
        for page in app.PAGES:
            self.a.show(page)
            self.a.update()
            if page!='Home':
                widget=self.a.inner
                self.assertLessEqual(widget.winfo_reqwidth(),widget.winfo_width())
                self.assertLessEqual(widget.winfo_reqheight(),widget.winfo_height())

    def test_edit(self):
        a=self.a
        a.show('Graphics')
        a.change('preset','Enhanced')
        a.change('geometry',False)
        self.assertEqual(m.load()['profiles']['Default']['features'],[])
        a.rollback()
        self.assertIn('perspective',a.profile['features'])
        a.change('scale',2)
        a.change('sharpen',True)
        a.change('sharpen',False)
        a.change('inputs',True)
        a.change('speed',5)
        self.assertEqual(m.load()['profiles']['Default']['speed'],5)
        a.defaults()
        self.assertEqual(a.profile,m.DEFAULT)
        self.path.write_text('{"schema":999}')
        new=app.App()
        self.assertEqual(new.page,'Setup')
        self.assertTrue(list(self.root.glob('*.invalid')))
        new.quit_app()

    def test_portable(self):
        a=self.a
        target=self.root/'portable.json'
        with patch.object(app.files,'asksaveasfilename',return_value=target):
            a.export_profile()
        self.assertEqual(set(json.loads(target.read_text())),{'schema','profile'})
        with patch.object(app.files,'askopenfilename',return_value=target),patch.object(app.simpledialog,'askstring',return_value='Test'):
            a.import_profile()
        a.select('Default')
        a.select('Test')
        with patch.object(app.msg,'askyesno',return_value=True):
            a.remove()
        self.assertNotIn('Test',m.load()['profiles'])
        a.rollback()
        self.assertIn('Test',m.load()['profiles'])

    def test_saves(self):
        a=self.a
        card=cards.Card(m.DATA)
        card.prepare()
        card.path.write_bytes(fixture())
        a.manage('backup')
        target=self.root/'export.mcd'
        with patch.object(app.files,'asksaveasfilename',return_value=target):
            a.manage('export')
        state=m.DATA/'savestates/SLUS-00597_resume.sav'
        cards.atomic(state,b'test')
        cards.atomic(m.DATA/'resume.info',str(state.stat().st_mtime_ns).encode())
        self.assertTrue(m.resumable(a.profile))
        self.assertFalse(m.resumable(dict(a.profile,features=['wide'])))
        with patch.object(app.files,'askopenfilename',return_value=target),patch.object(app.msg,'askyesno',return_value=True):
            a.manage('restore')
        self.assertFalse(m.resumable(a.profile))
        self.assertEqual(a.saves_found(),1)
        with patch.object(app.os,'startfile') as start:
            a.folder('screenshots')
            start.assert_called_once_with(m.DATA/'screenshots')
