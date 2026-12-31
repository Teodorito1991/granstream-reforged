"""Reforged desktop shell. All runtime configuration lives under local/."""
import os
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog as files, messagebox as msg, simpledialog
from PIL import Image, ImageOps, ImageTk
import profiles as m
import launch
import cards
import mednafen

INK, BG, PANEL, FIELD = '#07121e', '#0c1a29', '#14273a', '#203951'
GOLD, WHITE, MUTED = '#f2cb85', '#fff4da', '#afc6d6'
PAGES = ['Home','Graphics','Controls','Saves','Profiles','Diagnostics']


def label(parent, text, size=15, color=WHITE, family='Segoe UI'):
    return tk.Label(parent, text=text, fg=color, bg=parent['bg'], font=(family,-size),
                    anchor='w', justify='left', bd=0)


def button(parent, text, action, selected=False, width=0):
    b = tk.Button(parent, text=text, command=action, cursor='hand2', relief='flat',
                  bg=GOLD if selected else FIELD, fg=INK if selected else WHITE,
                  activebackground='#ffdfa3', activeforeground=INK, width=width,
                  font=('Segoe UI',-14,'bold'), padx=13, pady=7, bd=0, highlightthickness=1,
                  highlightbackground=parent['bg'], highlightcolor=WHITE)
    b.bind('<Return>', lambda e:b.invoke())
    b.bind('<Enter>',lambda e:b.configure(bg='#ffe1a4' if selected else '#33536b'))
    b.bind('<Leave>',lambda e:b.configure(bg=GOLD if selected else FIELD))
    return b


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Reforged  •  The Granstream Saga')
        self.geometry('1100x690')
        self.minsize(910,620)
        self.configure(bg=BG)
        theme=ttk.Style(self)
        theme.theme_use('clam')
        theme.configure('TCombobox',padding=5,arrowsize=14,arrowcolor=GOLD,bordercolor=FIELD,
                        darkcolor=FIELD,lightcolor=FIELD,background=FIELD)
        theme.map('TCombobox',fieldbackground=[('readonly',FIELD)],foreground=[('readonly',WHITE)],
                  selectbackground=[('readonly',FIELD)],selectforeground=[('readonly',WHITE)])
        self.option_add('*TCombobox*Listbox.background',FIELD)
        self.option_add('*TCombobox*Listbox.foreground',WHITE)
        self.option_add('*TCombobox*Listbox.selectBackground','#386083')
        self.art = Image.open(Path(__file__).with_name('sky.png')).convert('RGB')
        self.pool = ThreadPoolExecutor(1)
        self.busy = False
        self.undo = None
        self.note = ''
        self.valid = False
        self.protocol('WM_DELETE_WINDOW',self.quit_app)
        try:
            self.db = m.load()
        except (ValueError,TypeError):
            backup = m.CONFIG.with_suffix(f'.{time.time_ns()}.invalid')
            m.CONFIG.rename(backup)
            self.db = m.fresh()
            self.note = 'Invalid configuration archived. Verify your files to start again.'
        self.show('Home' if self.db['paths'][0] else 'Setup')

    def quit_app(self):
        if self.busy:
            msg.showinfo('Session active','Close the game or wait for verification to finish.')
        else:
            self.pool.shutdown(False)
            self.destroy()

    def report_callback_exception(self, kind, error, trace):
        logging.error('Action failed',exc_info=(kind,error,trace))
        self.busy = False
        self.show(self.page)
        msg.showerror('Reforged', str(error), parent=self)

    @property
    def profile(self):
        return self.db['profiles'][self.db['active']]

    def show(self, page):
        if self.busy:
            return
        self.page = page
        for child in self.winfo_children():
            child.destroy()
        nav = tk.Frame(self,bg=INK,height=64)
        nav.pack(fill='x')
        nav.pack_propagate(False)
        label(nav,'  ✧  ',34,GOLD,'Segoe UI Symbol').pack(side='left',padx=8)
        label(nav,'v0.2.0',13,MUTED).pack(side='right',padx=24)
        for name in PAGES if self.db['paths'][0] else ['Setup']:
            b = button(nav,name,lambda n=name:self.show(n))
            b.configure(bg=INK,fg=GOLD if name==page else MUTED)
            b.bind('<Leave>',lambda e:e.widget.configure(bg=INK))
            b.pack(side='left',padx=3)
            if name==page:
                tk.Frame(b,bg=GOLD).place(relx=.15,rely=.97,relwidth=.7,height=2)
        bar = tk.Frame(self,bg=INK,height=44)
        bar.pack(side='bottom',fill='x')
        bar.pack_propagate(False)
        seconds = self.db['seconds']
        label(bar,f"{seconds//3600}h {seconds//60%60:02}m   played",13,MUTED).pack(side='right',padx=24)
        self.info = label(bar,self.note or ('●   Files verified' if self.valid else '◇   Files checked at launch'),14,GOLD)
        self.info.pack(side='left',padx=26)
        self.body = tk.Frame(self,bg=BG)
        self.body.pack(fill='both',expand=True)
        if page=='Home':
            self.home()
        else:
            self.inner = tk.Frame(self.body,bg=BG)
            self.inner.pack(fill='both',expand=True,padx=44,pady=20)
            label(self.inner,page if page!='Setup' else 'Set up your game',32,WHITE,'Georgia').pack(anchor='w',pady=(0,12))
            getattr(self,page.lower())()

    @property
    def med(self):
        return mednafen.selected(self.db['paths'])

    def home(self):
        p = self.profile
        canvas = tk.Canvas(self.body,highlightthickness=0,bg=BG)
        canvas.pack(fill='both',expand=True)
        resume = not self.med and m.resumable(p)
        try:
            n = self.saves_found()
        except (ValueError,OSError):
            n = 0
            self.info.configure(text='Card needs attention. Open Saves.')
        play = button(canvas,'▶    Play',lambda:self.start(False),True)
        cont = button(canvas,'Continue',lambda:self.start(resume,True))
        def resize(e):
            w,h = e.width,e.height
            x,y = int(.075*w),int(.5*h)
            canvas.delete('all')
            self.photo = ImageTk.PhotoImage(ImageOps.fit(self.art,(w,h),centering=(.65,.5)))
            canvas.create_image(0,0,image=self.photo,anchor='nw')
            def line(dy,text,size,color=WHITE,font='Segoe UI'):
                for offset,c in [(2,INK),(0,color)]:
                    canvas.create_text(x+offset,y+dy+offset,text=text,anchor='w',font=(font,-size),fill=c)
            line(-131,'T H E   G R A N S T R E A M   S A G A',16,GOLD,'Georgia')
            line(-73,'REFORGED',min(84,w//14),WHITE,'Georgia')
            canvas.create_line(x,y-12,x+320,y-12,fill=GOLD)
            canvas.create_polygon(x+154,y-12,x+160,y-18,x+166,y-12,x+160,y-6,fill=GOLD)
            aspect = '16:9' if 'wide' in p['features'] else '4:3'
            line(22,"Mednafen    /    Native    ·    4:3" if self.med else f"{self.db['active'][:20]}    /    {p['preset']}    ·    {p['scale']}×    ·    {aspect}",17)
            canvas.create_window(x,y+87,anchor='w',window=play,width=155,height=48)
            if n or resume:
                canvas.create_window(x+165,y+87,anchor='w',window=cont,width=155,height=48)
                line(142,'Continue from last exit' if resume else 'Continue via Data Load at the title screen',14)
        canvas.bind('<Configure>',resize)
        play.focus_set()

    def row(self,text=''):
        r = tk.Frame(self.inner,bg=PANEL)
        r.pack(fill='x',pady=3,ipady=4)
        if text:
            label(r,text).pack(side='left',padx=16,pady=5)
        return r

    def hint(self,text):
        label(self.inner,text,14,MUTED).pack(anchor='w',pady=6)

    def actions(self,*items):
        r=self.row()
        for i,(text,fn) in enumerate(items):
            button(r,text,fn,i==0).pack(side='left',padx=(8,0))

    def apply(self,new):
        m.check(new)
        self.undo = deepcopy(self.db)
        self.db['profiles'][self.db['active']] = new
        self.persist()

    def persist(self):
        m.save(self.db)
        self.note = 'Saved   ·   '+self.db['active']
        self.show(self.page)

    def change(self,key,value):
        p=deepcopy(self.profile)
        if key=='preset':
            m.preset(p,value)
        elif key in m.FEATURES:
            if key=='wide' and value and not launch.wide_available(m.DATA):
                raise ValueError('This experimental camera needs the verified local patch. See patches/README.md.')
            flags=set(p['features'])
            if value:
                flags.update(m.FEATURES[key].get('requires',[]))
                flags.add(key)
            else:
                flags.discard(key)
                flags={k for k in flags if key not in m.FEATURES[k].get('requires',[])}
            p.update(features=sorted(flags),preset='Custom')
        else:
            p[key]=value
            if key in ('scale','filter','color'):
                p['preset']='Custom'
        self.apply(p)

    def choice(self,row,key):
        choices=m.CHOICES[key]
        combo=ttk.Combobox(row,values=choices,state='readonly',width=19,font=('Segoe UI',-14))
        combo.current(choices.index(self.profile[key]))
        combo.pack(side='left',padx=10,pady=4)
        combo.bind('<<ComboboxSelected>>',lambda e:self.change(key,choices[combo.current()]))

    def switches(self,r,items):
        for key,name in items:
            active = key in self.profile['features'] if key in m.FEATURES else self.profile[key]
            button(r,('✓  ' if active else '○  ')+name,
                   lambda k=key,v=active:self.change(k,not v),active).pack(side='left',padx=(8,0))

    def graphics(self):
        if self.med:
            self.hint('Mednafen   /   Native PlayStation rendering   •   4:3   •   960 × 720 window')
            self.switches(self.row(),[('fullscreen','Fullscreen')])
            self.hint('PGXP, higher internal resolutions and shaders require the optional DuckStation backend.')
            self.actions(('Change backend',lambda:self.show('Setup')),('Undo',self.rollback))
            return
        r=self.row()
        for k in [*m.PRESETS,'Custom']:
            button(r,k,lambda name=k:self.change('preset',name),self.profile['preset']==k,14).pack(side='left',padx=6)
        self.hint('Internal scale                              Texture filtering                            Dithering / color')
        r=self.row()
        for k in ['scale','filter','color']:
            self.choice(r,k)
        for group in ['stable','experimental']:
            r=self.row(group.capitalize())
            self.switches(r,[(k,f['label']) for k,f in m.FEATURES.items() if f['status']==group])
        self.hint('Wide camera requires a local patch. Menus and HUD stretch. Choose a preset to reset enhancements.')
        self.switches(self.row(),[('fullscreen','Borderless fullscreen'),('stats','Performance overlay')])
        self.actions(('Restore defaults',self.defaults),('Undo last change',self.rollback))

    def controls(self):
        if self.med:
            self.choice(self.row('Fast-forward multiplier'),'speed')
            self.hint('Initial layout   /   Enter for Start, arrows to move, K / L / J / I for Cross / Circle / Square / Triangle')
            self.hint('Backspace   Select      •      Q / E   L1 / R1      •      1 / 3   L2 / R2')
            self.hint('Alt + Shift + 1   Configure controller port 1 in game. Follow the prompts for each button.')
            self.hint('F9   Screenshot      •      Alt + Enter   Fullscreen      •      F12   Exit      •      Grave key   Fast-forward')
            self.hint('Mednafen saves remaps in its own configuration. Automatic DualSense mapping uses DuckStation.')
            return
        self.choice(self.row('Player 1   ·   Digital pad'),'pad')
        self.choice(self.row('Fast-forward multiplier'),'speed')
        self.switches(self.row(),[('inputs','Input overlay'),('mouse','Mouse shortcuts')])
        self.switches(self.row(),[('states','F1 load / F2 save state'),('auto','Resume on supported exits')])
        self.hint('Enter or Space   Start     •     Backspace   Select     •     Arrows   D-pad     •     K / L / J / I   Cross / Circle / Square / Triangle')
        self.hint('Q / E   L1 / R1      •      1 / 3   L2 / R2      •      DualSense Options   Start      •      Create   Select')
        self.hint('F5   Pause      •      F6   Fast-forward      •      F10   Screenshot      •      F11   Fullscreen')
        self.hint('Mouse left / middle / right   Cross / Start / Down     •     Wheel   Move     •     Save at crystals for lasting progress.')

    def defaults(self):
        self.apply(deepcopy(m.DEFAULT))

    def rollback(self):
        if self.undo:
            self.db['profiles']=self.undo['profiles']
            self.db['active']=self.undo['active']
            self.db['recent']=self.undo['recent']
            self.undo=None
            self.persist()
        else:
            self.info.configure(text='No profile change to undo this session.')

    def setup(self):
        self.hint('Choose a backend and your own US disc and BIOS. Each backend uses a separate memory card.')
        def backend(med):
            self.paths[1].set('' if med else str(launch.APP/'DuckStation/bios/ps-22a.bin'))
            self.paths[2].set(str(mednafen.PROGRAM if med else launch.APP/'Programs/DuckStation'/launch.EXE))
        self.actions(('Mednafen  +  SCPH-5501',lambda:backend(True)),('DuckStation  +  ps-22a',lambda:backend(False)))
        self.paths=[]
        for title,path,pattern in zip(['USA disc sheet','PlayStation BIOS','Emulator executable'],self.db['paths'],['*.cue','*.bin','*.exe']):
            self.hint(title)
            r=self.row()
            v=tk.StringVar(value=path)
            self.paths.append(v)
            def browse(var=v,ext=pattern):
                name=files.askopenfilename(filetypes=[('Select file',ext)])
                if name:
                    var.set(name)
            button(r,'Browse',browse).pack(side='right',padx=8)
            tk.Entry(r,textvariable=v,font=('Segoe UI',-15),bg=PANEL,fg=WHITE,insertbackground=WHITE,
                     relief='flat').pack(fill='x',expand=True,side='left',padx=12)
        self.actions(('Verify and finish',lambda:self.validate_files([v.get().strip().strip('"') for v in self.paths])))

    def validate_files(self,paths):
        def done(result):
            self.db['paths']=[str(result[i]) for i in (1,2,0)]
            m.save(self.db)
            self.valid=True
            self.note='Verified   ·   SLUS-00597   /   BIOS   /   DuckStation'
            self.show('Home')
        self.worker(lambda:m.verify(paths),done,'Checking files…')

    def worker(self,fn,done,status):
        self.busy=True
        self.info.configure(text=status)
        self.body.pack_forget()
        wait=label(self,status,24,GOLD,'Georgia')
        wait.pack(expand=True)
        for b in self.winfo_children()[0].winfo_children():
            if isinstance(b,tk.Button):
                b.configure(state='disabled')
        task=self.pool.submit(fn)
        def poll():
            if not task.done():
                self.after(150,poll)
                return
            self.busy=False
            wait.destroy()
            try:
                result=task.result()
            except Exception:
                self.valid=False
                self.note='Check your files and settings in Diagnostics.'
                if self.page=='Setup':
                    self.body.pack(fill='both',expand=True)
                    for b in self.winfo_children()[0].winfo_children():
                        if isinstance(b,tk.Button):
                            b.configure(state='normal')
                    self.info.configure(text='Verification failed. Check the selected files.')
                    try:
                        task.result()
                    except Exception as error:
                        logging.exception('Setup')
                        msg.showerror('Verification failed',str(error))
                    return
                raise
            done(result)
        self.after(100,poll)

    def start(self,resume,continuing=False):
        if continuing and not resume:
            msg.showinfo('Continue from memory card','Press Start at the title, choose Data Load and select your saved slot.')
        def done(seconds):
            self.db['seconds']+=seconds
            self.touch()
            m.save(self.db)
            self.valid=True
            self.note=f'Session complete   ·   {seconds//60}m {seconds%60}s'
            logging.info('Session finished in %ds',seconds)
            self.show('Home')
        logging.info('Launch %s resume=%s',self.profile['preset'],resume)
        self.worker(lambda:m.run(self.db['paths'],self.profile,resume),done,
                    'Checking files and running the game…')

    def saves_found(self):
        card=cards.Card(m.DATA,self.med)
        return cards.count(cards.read(card.path)) if card.path.exists() else 0

    def folder(self,name):
        path=m.DATA/name
        path.mkdir(parents=True,exist_ok=True)
        os.startfile(path)

    def saves(self):
        try:
            self.hint(f'{self.saves_found()} of 15 blocks in use    •    Shared within this backend    •    Automatic backup before each launch')
        except (ValueError,OSError) as error:
            self.hint(str(error))
        self.actions(('Back up now',lambda:self.manage('backup')),('Export card',lambda:self.manage('export')),
                     ('Import card',lambda:self.manage('restore')))
        self.hint('Import replaces the whole card. Reforged backs up the current card first. Use Data Load after import.')
        self.actions(('Open backups',lambda:self.folder('backups')),('Memory cards',lambda:self.folder('medcards' if self.med else 'memcards')))
        shots=sorted((m.DATA/'screenshots').glob('*.png'),key=lambda f:f.stat().st_mtime,reverse=True)
        self.hint(f'Screenshots   /   {len(shots)} PNG files   •   Press F{9 if self.med else 10} during play')
        self.actions(('Open screenshots',lambda:self.folder('screenshots')))
        for shot in shots[:3]:
            button(self.inner,shot.name[:80],lambda f=shot:os.startfile(f)).pack(anchor='w',pady=2)

    def manage(self,mode):
        card=cards.Card(m.DATA,self.med)
        with launch.locked(m.DATA):
            if mode=='restore':
                source=files.askopenfilename(filetypes=[('Raw memory card','*.mcd')])
                if not source or not msg.askyesno('Import','Back up and replace the shared card?'):
                    return
                card.restore(Path(source))
                (m.DATA/'resume.info').unlink(missing_ok=True)
            else:
                card.prepare()
                if mode=='backup':
                    card.backup()
                else:
                    target=files.asksaveasfilename(defaultextension='.mcd',filetypes=[('Raw memory card','*.mcd')])
                    if not target:
                        return
                    card.export(Path(target))
        self.note='Card operation complete   ·   '+mode
        self.show('Saves')

    def touch(self):
        name=self.db['active']
        self.db['recent']=[name]+[k for k in self.db['recent'] if k!=name][:4]

    def select(self,name):
        self.undo=deepcopy(self.db)
        self.db['active']=name
        self.touch()
        self.persist()

    def profiles(self):
        r=self.row('Active profile')
        c=ttk.Combobox(r,state='readonly',values=list(self.db['profiles']),font=('Segoe UI',-15))
        c.set(self.db['active'])
        c.pack(side='left',padx=10)
        c.bind('<<ComboboxSelected>>',lambda e:self.select(c.get()))
        self.hint('Recent   /   '+('   ·   '.join(self.db['recent'])[:94] or 'Choose a profile or play to begin'))
        self.actions(('Duplicate',lambda:self.create(self.profile)),('Delete',self.remove),
                     ('Restore defaults',self.defaults),('Undo',self.rollback))
        self.hint('Portable profiles include settings only. Each backend has its own memory card.')
        self.actions(('Export settings',self.export_profile),('Import settings',self.import_profile))

    def create(self,p):
        m.check(p)
        name=simpledialog.askstring('New profile','Choose a unique name (1–20 characters)')
        if not name:
            return
        name=name.strip()
        if not name or len(name)>20 or name in self.db['profiles']:
            raise ValueError('Choose a different name.')
        self.undo=deepcopy(self.db)
        self.db['profiles'][name]=deepcopy(p)
        self.db['active']=name
        self.touch()
        self.persist()

    def remove(self):
        name=self.db['active']
        if name=='Default':
            raise ValueError('Keep Default as a recovery profile. Use Restore defaults to reset it.')
        if msg.askyesno('Delete profile',f'Remove {name}? Saves will stay on disk.'):
            self.undo=deepcopy(self.db)
            del self.db['profiles'][name]
            self.db['recent']=[k for k in self.db['recent'] if k!=name]
            self.db['active']='Default'
            self.persist()

    def export_profile(self):
        path=files.asksaveasfilename(defaultextension='.json',filetypes=[('Profile','*.json')])
        if path:
            if Path(path).suffix.lower()!='.json':
                raise ValueError('Use a new JSON filename.')
            with open(path,'x',encoding='utf-8') as f:
                json.dump(dict(schema=1,profile=self.profile),f,indent=2)
            self.info.configure(text='Profile exported.')

    def import_profile(self):
        path=files.askopenfilename(filetypes=[('Profile','*.json')])
        if path:
            obj=json.loads(Path(path).read_text(encoding='utf-8-sig'))
            if not isinstance(obj,dict) or obj.get('schema')!=1 or 'profile' not in obj:
                raise ValueError('Unsupported profile format.')
            self.create(obj['profile'])

    def diagnostics(self):
        self.actions(('Verify files',lambda:self.validate_files(self.db['paths'])),('Change paths',lambda:self.show('Setup')),
                     ('Restore defaults',self.defaults),('Open logs',lambda:self.folder(mednafen.PROGRAM.parent if self.med else '.')))
        self.hint('Mednafen   •   Press Alt + Shift + 1 in game to configure pad 1.' if self.med else 'No input? Focus the game, enable the input overlay and try Enter. Check SDL 0 or SDL 1 in Controls.')
        self.hint('Visual problems? Restore defaults and use Play for a clean boot. Choose Data Load to recover your save.')
        self.hint('Last emulator log   /   Local only   •   Logs can contain private paths and device information')
        box=tk.Text(self.inner,height=9,width=55,bg=INK,fg=MUTED,font=('Consolas',-13),padx=12,pady=10,wrap='word',relief='flat')
        box.pack(fill='both',expand=True)
        log=mednafen.PROGRAM.parent/'session.log' if self.med else m.DATA/'duckstation.log'
        if log.exists():
            with log.open(encoding='utf-8',errors='replace') as f:
                for line in f:
                    if self.med or any(x in line for x in ('E/','W/','SDL-','Scale:','Filtering:','Dithering:','booted in','entry point','Memory Card 1','game patch is active')):
                        box.insert('end',line)
        else:
            box.insert('end','Launch the game to collect diagnostics.')
        box.configure(state='disabled')


if __name__=='__main__':
    m.HOME.mkdir(exist_ok=True)
    m.DATA.mkdir(exist_ok=True)
    logging.basicConfig(filename=m.DATA/'launcher.log',
                        level=logging.INFO,format='%(asctime)s %(message)s')
    try:
        with launch.locked(m.HOME):
            App().mainloop()
    except Exception as error:
        logging.exception('Startup')
        msg.showerror('Reforged',str(error))
