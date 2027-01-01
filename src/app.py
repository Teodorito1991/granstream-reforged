"""Reforged desktop shell. All runtime configuration lives under local/."""
import gc
import os
import json
import logging
import queue
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog as files, messagebox as msg, simpledialog
from PIL import Image, ImageOps, ImageTk
import profiles as m
import launch
import cards
import mednafen
import beetle
import difficulty as diff
import textures as tex
import guide
import sys
sys.path.insert(0, str(launch.ROOT))
from tools import rig_import
from tools.environment.staging import stage_environment, rollback_staging

INK, BG, PANEL, FIELD = '#07121e', '#0c1a29', '#14273a', '#203951'
GOLD, WHITE, MUTED = '#f2cb85', '#fff4da', '#afc6d6'
PAGES = ['Home', 'Graphics', 'Difficulty', 'Controls', 'Saves', 'Profiles', 'Diagnostics']
VERSION = 'v0.6.0'


def label(parent, text, size=15, color=WHITE, family='Segoe UI'):
    return tk.Label(parent, text=text, fg=color, bg=parent['bg'], font=(family, -size),
                    anchor='w', justify='left', bd=0)


def button(parent, text, action, selected=False, width=0, padx=13):
    b = tk.Button(parent, text=text, command=action, cursor='hand2', relief='flat',
                  bg=GOLD if selected else FIELD, fg=INK if selected else WHITE,
                  activebackground='#ffdfa3', activeforeground=INK, width=width,
                  font=('Segoe UI', -14, 'bold'), padx=padx, pady=7, bd=0, highlightthickness=1,
                  highlightbackground=parent['bg'], highlightcolor=WHITE)
    b.bind('<Return>', lambda e: b.invoke())
    b.bind('<Enter>', lambda e: b.configure(bg='#ffe1a4' if selected else '#33536b'))
    b.bind('<Leave>', lambda e: b.configure(bg=GOLD if selected else FIELD))
    return b


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def controls_in(widget):
    return [w for w in descendants(widget) if isinstance(w, (tk.Button, ttk.Combobox, tk.Scale, tk.Entry))]


def repaint(container, draw):
    """Rebuild a container's contents without losing the keyboard user's place."""
    try:
        focused = container.focus_get()
    except KeyError:  # an open combobox list is not a Tkinter widget
        focused = None
    before = controls_in(container)
    index = before.index(focused) if focused in before else None
    for child in container.winfo_children():
        child.destroy()
    draw()
    after = controls_in(container)
    if index is not None and after:
        after[min(index, len(after) - 1)].focus_set()


def scroller(parent, bg=PANEL, **pack):
    """Return a frame that scrolls vertically by wheel, scrollbar or keyboard focus."""
    outer = tk.Frame(parent, bg=bg)
    outer.pack(fill='both', expand=True, **pack)
    canvas = tk.Canvas(outer, bg=bg, highlightthickness=0, height=60)
    bar = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview)
    inner = tk.Frame(canvas, bg=bg)
    item = canvas.create_window((0, 0), window=inner, anchor='nw')
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(item, width=e.width))

    def overflow():
        return inner.winfo_height() > canvas.winfo_height()

    def wheel(event):
        if overflow():
            canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')

    def reveal(event):
        widget = event.widget
        if not isinstance(widget, tk.Misc) or not str(widget).startswith(str(inner) + '.') or not overflow():
            return
        top = widget.winfo_rooty() - inner.winfo_rooty()
        bottom, view = top + widget.winfo_height(), canvas.canvasy(0)
        if top < view:
            canvas.yview_moveto(top / inner.winfo_height())
        elif bottom > view + canvas.winfo_height():
            canvas.yview_moveto((bottom - canvas.winfo_height()) / inner.winfo_height())

    window = parent.winfo_toplevel()
    window.bind('<MouseWheel>', wheel)
    window.bind('<FocusIn>', reveal, add='+')
    inner.canvas = canvas
    return inner


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Reforged  •  The Granstream Saga')
        self.geometry('1100x690')
        self.minsize(910, 620)
        self.configure(bg=BG)
        theme = ttk.Style(self)
        theme.theme_use('clam')
        theme.configure('TCombobox', padding=5, arrowsize=14, arrowcolor=GOLD, bordercolor=FIELD,
                        darkcolor=FIELD, lightcolor=FIELD, background=FIELD)
        theme.map('TCombobox', fieldbackground=[('readonly', FIELD)], foreground=[('readonly', WHITE)],
                  selectbackground=[('readonly', FIELD)], selectforeground=[('readonly', WHITE)])
        self.option_add('*TCombobox*Listbox.background', FIELD)
        self.option_add('*TCombobox*Listbox.foreground', WHITE)
        self.option_add('*TCombobox*Listbox.selectBackground', '#386083')
        self.art = Image.open(Path(__file__).with_name('sky.png')).convert('RGB')
        self.pool = ThreadPoolExecutor(1)
        self.busy = False
        self.undo = None
        self.note = ''
        self.valid = False
        self._thumbs = []
        self._guide = None
        self._build = None
        self.protocol('WM_DELETE_WINDOW', self.quit_app)
        try:
            self.db = m.load()
        except (ValueError, TypeError, KeyError, AttributeError):
            backup = m.CONFIG.with_suffix(f'.{time.time_ns()}.invalid')
            m.CONFIG.rename(backup)
            self.db = m.fresh()
            self.note = 'Invalid configuration archived. Verify your files to start again.'
        self.recover_card()
        self.show('Home' if self.db['paths'][0] else 'Setup')

    def quit_app(self):
        if self.busy:
            msg.showinfo('Session active', 'Close the game or wait for verification to finish.')
        else:
            self.pool.shutdown(False)
            self.destroy()

    def report_callback_exception(self, kind, error, trace):
        logging.error('Action failed', exc_info=(kind, error, trace))
        self.show(self.page)
        try:
            owner = self.grab_current() or self
        except KeyError:
            owner = self
        msg.showerror('Reforged', str(error), parent=owner)

    def dialog(self, title, width, height, heading=None, modal=True):
        """Open a window that stays usable at the launcher's minimum size. Esc closes it."""
        win = tk.Toplevel(self)
        win.title(title)
        win.geometry(f'{width}x{height}')
        win.minsize(width, min(height, 360))
        win.configure(bg=BG)
        win.bind('<Escape>', lambda e: win.destroy())
        if modal:
            win.transient(self)
            win.grab_set()
        win.focus_set()
        frame = tk.Frame(win, bg=BG)
        frame.pack(fill='both', expand=True, padx=20, pady=14)
        if heading:
            label(frame, heading, 22, WHITE, 'Georgia').pack(anchor='w', pady=(0, 6))
        return win, frame

    def recover_card(self):
        """Adopt a card that v0.3.0 left in RetroArch's per-core save folder."""
        if self.med or not self.db['paths'][0]:
            return
        try:
            with launch.locked(m.DATA):
                if beetle.adopt_sorted_card(self.active_card(), self.profile['backup_limit']):
                    self.note = 'Recovered your Beetle PSX HW saves from an earlier version.'
        except (OSError, ValueError):
            logging.exception('Card recovery')

    @property
    def profile(self):
        return self.db['profiles'][self.db['active']]

    def show(self, page):
        if self.busy:
            return
        same = getattr(self, 'page', None) == page
        self.page = page
        self._thumbs = []
        try:
            focused = self.focus_get()
        except KeyError:
            focused = None
        before = controls_in(self.body) if same else []
        index = before.index(focused) if focused in before else None
        for child in self.winfo_children():
            # Dialogs are children too, and the one that asked for this refresh is still in use.
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        nav = self.nav = tk.Frame(self, bg=INK, height=64)
        nav.pack(fill='x')
        nav.pack_propagate(False)
        label(nav, '  ✧  ', 30, GOLD, 'Segoe UI Symbol').pack(side='left', padx=6)
        label(nav, VERSION, 13, MUTED).pack(side='right', padx=14)
        g_btn = button(nav, 'Guide', self.open_guide, padx=10)
        g_btn.configure(bg=INK, fg=GOLD)
        g_btn.bind('<Leave>', lambda e: e.widget.configure(bg=INK))
        g_btn.pack(side='right', padx=2)
        for name in PAGES if self.db['paths'][0] else ['Setup']:
            b = button(nav, name, lambda n=name: self.show(n), padx=10)
            b.configure(bg=INK, fg=GOLD if name == page else MUTED)
            b.bind('<Leave>', lambda e: e.widget.configure(bg=INK))
            b.pack(side='left', padx=2)
            if name == page:
                tk.Frame(b, bg=GOLD).place(relx=.15, rely=.97, relwidth=.7, height=2)
        bar = tk.Frame(self, bg=INK, height=44)
        bar.pack(side='bottom', fill='x')
        bar.pack_propagate(False)
        seconds = self.db['seconds']
        label(bar, f"{seconds//3600}h {seconds//60%60:02}m   played", 13, MUTED).pack(side='right', padx=24)
        self.info = label(bar, self.note or ('●   Files verified' if self.valid else '◇   Files checked at launch'), 14, GOLD)
        self.info.pack(side='left', padx=26)
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill='both', expand=True)
        if page == 'Home':
            self.home()
        else:
            self.inner = tk.Frame(self.body, bg=BG)
            self.inner.pack(fill='both', expand=True, padx=44, pady=18)
            label(self.inner, page if page != 'Setup' else 'Set up your game', 30, WHITE, 'Georgia').pack(anchor='w', pady=(0, 10))
            getattr(self, page.lower())()
        after = controls_in(self.body)
        if index is not None and after:
            after[min(index, len(after) - 1)].focus_set()
        elif focused and focused.winfo_exists():
            focused.focus_set()  # still working in a dialog or the Guide

    @property
    def med(self):
        return mednafen.selected(self.db['paths'])

    def active_card(self):
        if self.med:
            return mednafen.card(m.DATA)
        return beetle.card(m.DATA, self.db['paths'][0] or None)

    def home(self):
        p = self.profile
        canvas = tk.Canvas(self.body, highlightthickness=0, bg=BG)
        canvas.pack(fill='both', expand=True)
        try:
            n = self.saves_found()
        except (ValueError, OSError):
            n = 0
            self.info.configure(text='Card needs attention. Open Saves.')
        play = button(canvas, '▶    Play', self.start, True)
        cont = button(canvas, 'Continue', lambda: self.start(True))

        def resize(e):
            w, h = e.width, e.height
            x, y = int(.075 * w), int(.5 * h)
            canvas.delete('all')
            self.photo = ImageTk.PhotoImage(ImageOps.fit(self.art, (w, h), centering=(.65, .5)))
            canvas.create_image(0, 0, image=self.photo, anchor='nw')

            def line(dy, text, size, color=WHITE, font='Segoe UI'):
                for offset, c in [(2, INK), (0, color)]:
                    canvas.create_text(x + offset, y + dy + offset, text=text, anchor='w', font=(font, -size), fill=c)

            line(-131, 'T H E   G R A N S T R E A M   S A G A', 16, GOLD, 'Georgia')
            line(-73, 'REFORGED', min(84, w // 14), WHITE, 'Georgia')
            canvas.create_line(x, y - 12, x + 320, y - 12, fill=GOLD)
            canvas.create_polygon(x + 154, y - 12, x + 160, y - 18, x + 166, y - 12, x + 160, y - 6, fill=GOLD)
            if self.med:
                subtitle = f"Mednafen   /   {p['med_preset']}  ·  {p['med_scale']}×  ·  {p['difficulty']}"
            else:
                subtitle = f"Beetle PSX HW   /   {p['beetle_preset']}  ·  {p['beetle_scale']}  ·  {p['beetle_aspect']}  ·  {p['difficulty']}"
            line(22, subtitle.replace('Standard', 'Classic'), 17)
            canvas.create_window(x, y + 87, anchor='w', window=play, width=155, height=48)
            if n:
                canvas.create_window(x + 165, y + 87, anchor='w', window=cont, width=155, height=48)
                line(142, 'Continue via Data Load at the title screen', 14)

        canvas.bind('<Configure>', resize)
        play.focus_set()

    def row(self, text=''):
        r = tk.Frame(self.inner, bg=PANEL)
        r.pack(fill='x', pady=3, ipady=3)
        if text:
            label(r, text).pack(side='left', padx=14, pady=4)
        return r

    def hint(self, text):
        label(self.inner, text, 13, MUTED).pack(anchor='w', pady=4)

    def actions(self, *items):
        r = self.row()
        for i, (text, fn) in enumerate(items):
            button(r, text, fn, i == 0).pack(side='left', padx=(8, 0))
        return r

    def apply(self, new):
        m.check(new)
        self.undo = deepcopy(self.db)
        self.db['profiles'][self.db['active']] = new
        self.persist()

    def persist(self):
        m.save(self.db)
        self.note = 'Saved   ·   ' + self.db['active']
        self.show(self.page)

    def change(self, key, value):
        p = deepcopy(self.profile)
        if key == 'med_preset':
            m.med_preset(p, value)
        elif key == 'beetle_preset':
            m.beetle_preset(p, value)
        elif key == 'difficulty':
            diff.apply_preset(p, value)
        elif key in diff.CHALLENGES:
            active = set(p['challenges'])
            if value:
                active.update(diff.CHALLENGES[key].get('requires', []))
                active.add(key)
                if 'no_states' in active or 'ironman' in active:
                    p['states'] = False
            else:
                active.discard(key)
                active = {k for k in active if key not in diff.CHALLENGES[k].get('requires', [])}
            p.update(challenges=sorted(active), difficulty='Custom')
        else:
            p[key] = value
            if key in ('beetle_replace_tex', 'beetle_dump_tex') and value:
                p['beetle_driver'] = 'vulkan'  # the only renderer that tracks textures
            if key in ('med_shader', 'med_scale', 'med_scanlines', 'med_stretch', 'med_videoip'):
                p['med_preset'] = 'Custom'
            elif key == 'focus_speed':
                p['difficulty'] = 'Custom'
            elif key in ('beetle_scale', 'beetle_filter', 'beetle_dither', 'beetle_msaa', 'beetle_pgxp',
                         'beetle_pgxp_tex', 'beetle_pgxp_vertex', 'beetle_wide', 'beetle_aspect', 'beetle_cpu',
                         'beetle_depth', 'beetle_ssaa', 'beetle_gte_oc', 'beetle_cd_precache', 'beetle_shader'):
                p['beetle_preset'] = 'Custom'
        self.apply(p)

    def choice(self, row, key, width=18, display=None):
        choices = m.CHOICES[key]
        labels = [display(v) for v in choices] if display else choices
        combo = ttk.Combobox(row, values=labels, state='readonly', width=width, font=('Segoe UI', -14))
        combo.current(choices.index(self.profile[key]))
        combo.pack(side='left', padx=8, pady=4)
        combo.bind('<<ComboboxSelected>>', lambda e: self.change(key, choices[combo.current()]))
        return combo

    def switches(self, r, items):
        for key, name in items:
            if key in diff.CHALLENGES:
                active = key in self.profile['challenges']
            elif key == 'med_videoip':
                active = bool(self.profile['med_videoip'])
            else:
                active = self.profile[key]
            target = (0 if active else 1) if key == 'med_videoip' else (not active)
            button(r, ('✓  ' if active else '○  ') + name,
                   lambda k=key, v=target: self.change(k, v), active, padx=10).pack(side='left', padx=(6, 0))

    def graphics(self):
        if self.med:
            r = self.row()
            for k in [*mednafen.MED_PRESETS, 'Custom']:
                button(r, k, lambda name=k: self.change('med_preset', name),
                       self.profile['med_preset'] == k, width=11, padx=8).pack(side='left', padx=5)
            self.hint('Shader                         Scale             Scanlines          Stretch / Aspect')
            r = self.row()
            self.choice(r, 'med_shader', width=14)
            self.choice(r, 'med_scale', width=7, display=lambda v: f'{v}×')
            self.choice(r, 'med_scanlines', width=9, display=lambda v: f'{v}%' if v else 'Off')
            self.choice(r, 'med_stretch', width=13)
            self.switches(self.row('Display'), [('fullscreen', 'Fullscreen'), ('med_videoip', 'Bilinear filter')])
            self.hint('Mednafen renders with open-source OpenGL shaders: goat (CRT), sabr (smooth), autoipsharper (crisp).')
            self.actions(('Restore defaults', self.defaults), ('Undo', self.rollback), ('Change backend', lambda: self.show('Setup')))
        else:
            r = self.row()
            for k in [*beetle.BEETLE_PRESETS, 'Custom']:
                button(r, k, lambda name=k: self.change('beetle_preset', name),
                       self.profile['beetle_preset'] == k, width=9, padx=6).pack(side='left', padx=4)
            self.hint('Scale             Aspect         Filter           MSAA      Shader           Driver')
            r = self.row()
            self.choice(r, 'beetle_scale', width=9)
            self.choice(r, 'beetle_aspect', width=6)
            self.choice(r, 'beetle_filter', width=8)
            self.choice(r, 'beetle_msaa', width=4)
            self.choice(r, 'beetle_shader', width=10)
            self.choice(r, 'beetle_driver', width=6)
            r = self.row('PGXP & CPU')
            self.choice(r, 'beetle_pgxp', width=13)
            self.switches(r, [('beetle_pgxp_tex', 'PGXP textures')])
            label(r, 'CPU:', 13, MUTED).pack(side='left', padx=(8, 0))
            self.choice(r, 'beetle_cpu', width=11)
            self.switches(self.row('Display & QoL'), [
                ('fullscreen', 'Fullscreen'), ('fast_boot', 'Skip BIOS'),
                ('beetle_cd_precache', 'CD Precache'), ('stats', 'FPS'),
            ])
            self.hint('Wide modes stretch HUD and menus. Faithful uses 4:3 and native timing. Overclocks are experimental.')
            self.actions(('HD Texture Studio…', self.open_texture_studio),
                         ('Advanced HD…', self.open_beetle_advanced),
                         ('Restore defaults', self.defaults), ('Undo', self.rollback),
                         ('Change backend', lambda: self.show('Setup')))

    def open_beetle_advanced(self):
        win, frame = self.dialog('Beetle PSX HW · Advanced HD & Textures', 680, 430, 'Advanced HD, Widescreen & Textures')
        box = tk.Frame(frame, bg=BG)
        box.pack(fill='both', expand=True)

        def draw():
            p = self.profile

            def add_row(title):
                r = tk.Frame(box, bg=PANEL)
                r.pack(fill='x', pady=4, ipady=4)
                label(r, title, 14, WHITE).pack(side='left', padx=12)
                return r

            def add_toggle(r, key, text):
                on = bool(p[key])
                button(r, ('✓  ' if on else '○  ') + text, lambda k=key, v=not on: flip(k, v), on, padx=8).pack(side='left', padx=4)

            def add_combo(r, key, width=15):
                vals = m.CHOICES[key]
                c = ttk.Combobox(r, values=vals, state='readonly', width=width, font=('Segoe UI', -13))
                c.current(vals.index(p[key]))
                c.pack(side='left', padx=6)
                c.bind('<<ComboboxSelected>>', lambda e: flip(key, vals[c.current()]))

            r1 = add_row('Color & Dither')
            add_combo(r1, 'beetle_depth', 14)
            add_combo(r1, 'beetle_dither', 16)
            add_toggle(r1, 'crisp_sprites', 'Crisp sprites')

            r2 = add_row('3D & Geometry')
            add_toggle(r2, 'beetle_ssaa', 'Supersampling (native-res output)')
            add_toggle(r2, 'beetle_pgxp_vertex', 'PGXP vertex cache')

            r3 = add_row('Speed & Smoothness')
            add_toggle(r3, 'beetle_gte_oc', 'GTE Overclock')
            add_toggle(r3, 'beetle_cd_precache', 'CD Precache (RAM)')
            if (m.HOME / 'eon').is_dir():
                add_toggle(r3, 'hd_eon', 'HD Eon')

            r4 = add_row('HD Texture Packs (Vulkan)')
            add_toggle(r4, 'beetle_replace_tex', 'Replace Textures')
            add_toggle(r4, 'beetle_dump_tex', 'Dump Textures')

            label(box, 'Supersampling smooths edges but outputs the original PS1 resolution. Leave it off for a sharp HD picture.\nPlace HD PNG textures in <game>-texture-replacements/ next to your CUE file.', 12, MUTED).pack(anchor='w', pady=(6, 0))

        def flip(key, value):
            self.change(key, value)
            repaint(box, draw)

        def open_tex():
            cue = self.db['paths'][0]
            folder = beetle.textures_dir(cue) if cue else (m.DATA / 'beetle' / 'textures')
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)

        draw()
        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x', pady=(10, 0))
        button(bar, 'HD Texture Studio…', lambda: (win.destroy(), self.open_texture_studio()), True).pack(side='left')
        button(bar, 'Asset lab…', lambda: (win.destroy(), self.open_asset_lab()), padx=8).pack(side='left', padx=6)
        button(bar, 'Open textures folder', open_tex).pack(side='left', padx=8)
        button(bar, 'Close', win.destroy).pack(side='right')

    def open_asset_lab(self, result=''):
        win, frame = self.dialog('Reforged · Asset lab', 650, 400, 'Asset lab')
        cue = self.db['paths'][0]
        source = tex.dump_dir(cue) if cue else None
        stage = m.DATA / 'env-staging'
        pack = m.HOME / 'eon'
        profile = pack / 'eon_profile.json'

        def run(action):
            if action in ('scan', 'stage') and (not source or not source.is_dir()):
                msg.showinfo('No texture dump', 'Select a disc and use Dump Textures in Advanced HD first.', parent=win)
                return
            if action == 'undo' and not msg.askyesno('Clear staged textures',
                    'Remove the generated PNGs tracked by the staging manifest?', parent=win):
                return
            model = None
            if action == 'import':
                name = files.askopenfilename(parent=win, filetypes=[('Rigged GLB', '*.glb')])
                if not name:
                    return
                model = Path(name)
                if (pack / beetle.EON_BODY).exists() and not msg.askyesno('Replace local body',
                        'Use this mesh? The current rig will be backed up.', parent=win):
                    return

            def work():
                try:
                    with launch.locked(m.DATA):
                        if model:
                            raw, report = rig_import.build(profile, model, version=beetle.eon_format(pack) or 1)
                            rig_import.check(raw)
                            target = pack / beetle.EON_BODY
                            if target.is_file():
                                cards.atomic(pack / 'backups' / f'body-{time.time_ns()}.rig', target.read_bytes())
                            cards.atomic(target, raw)
                            look = f"Texture {report['texture']}." if report['texture'] else 'Vertex colours.'
                            look += ' Works in battle.' if report['battle'] else ' Exploration only.'
                            return f"Imported {report['triangles']:,} triangles. {look} Enable Body and HD Eon to use it."
                        if action == 'undo':
                            return f"Removed {rollback_staging(stage)['removed']} staged textures."
                        report = stage_environment(source, stage, dry_run=action == 'scan')
                        summary, stats = report['summary'], report['stats']
                        verb = 'to build' if action == 'scan' else 'built'
                        return (f"{summary['valid']} valid  ·  {stats['enhanced']} {verb}  ·  {stats['cached']} cached"
                                f"  ·  {stats['kept_unchanged']} skipped  ·  {stats['kept_unmanaged']} protected\n"
                                f"{summary['malformed']} malformed  ·  {stats['failed']} failed")
                except Exception as error:
                    logging.exception('Asset lab')
                    return f'Could not finish. {error}'

            def finish(text):
                self.show('Graphics')
                self.open_asset_lab(text)

            win.destroy()
            self.worker(work, finish, 'Preparing local assets…')

        label(frame, 'Character model', 16, GOLD).pack(anchor='w', pady=(8, 2))
        rig_ready = beetle.eon_body(pack)
        if rig_ready:
            scope = 'Exploration and battle' if beetle.body_format(pack / beetle.EON_BODY) == 3 else 'Exploration only'
            text = scope + '  ·  Requires HD Eon and Vulkan.'
        else:
            text = 'Requires a compatible local renderer, head pack and rig profile.'
        label(frame, text, 13, MUTED).pack(anchor='w')
        row = tk.Frame(frame, bg=BG)
        row.pack(fill='x', pady=8)
        enabled = self.profile['hd_body']

        def toggle():
            win.destroy()
            self.change('hd_body', not enabled)
            self.open_asset_lab(result)

        if rig_ready:
            button(row, 'Body on' if enabled else 'Body off', toggle,
               enabled).pack(side='left')
        if profile.is_file():
            button(row, 'Import GLB…', lambda: run('import')).pack(side='left', padx=6)
        label(frame, 'Environment textures   /   2×', 16, GOLD).pack(anchor='w', pady=(6, 2))
        label(frame, 'Review copies in a separate folder. Your live texture pack stays unchanged.', 13, MUTED).pack(anchor='w')
        row = tk.Frame(frame, bg=BG)
        row.pack(fill='x', pady=10)
        button(row, 'Scan', lambda: run('scan')).pack(side='left')
        button(row, 'Stage 2×', lambda: run('stage'), True).pack(side='left', padx=6)
        if stage.is_dir():
            button(row, 'Open staging', lambda: os.startfile(stage)).pack(side='left')
            button(row, 'Clear staged…', lambda: run('undo')).pack(side='left', padx=6)
        button(frame, 'Close', win.destroy).pack(side='bottom', anchor='e')
        info = label(frame, result or 'Scan estimates the work without writing textures.', 13, WHITE)
        info.configure(wraplength=590)
        info.pack(anchor='w')

    def open_texture_studio(self):
        win, frame = self.dialog('HD Texture Studio · Old ↔ Upgraded Slider', 700, 560, 'HD Texture Studio')

        cue = self.db['paths'][0]
        src_dir = tex.dump_dir(cue) if cue else (m.DATA / 'beetle' / 'texture-dump')
        dst_dir = tex.replace_dir(cue) if cue else (m.DATA / 'beetle' / 'texture-replacements')
        dumped = tex.list_textures(src_dir)
        status_text = (
            f'Found {len(dumped)} dumped texture(s) ready to upgrade.'
            if dumped else
            'No dumped textures yet — enable "Dump Textures" and play once, or test the slider on the sample below.'
        )
        status_lbl = label(frame, status_text, 12, MUTED)
        status_lbl.pack(anchor='w', pady=(0, 8))

        # Load first dumped texture or generate a built-in PS1-style sample tile for live preview
        sample_img = None
        for path in dumped[:40]:
            try:
                with Image.open(path) as im:
                    candidate = im.convert('RGBA')
            except (OSError, ValueError, SyntaxError):
                continue
            if sample_img is None or min(candidate.size) > min(sample_img.size):
                sample_img, sample_name = candidate, path.name
            if min(sample_img.size) >= 64:
                break
        if sample_img is None:
            sample_img = Image.new('RGBA', (64, 64), (24, 48, 76, 255))
            px = sample_img.load()
            for y in range(64):
                for x in range(64):
                    if (x // 8 + y // 8) % 2 == 0:
                        px[x, y] = (38, 72, 110, 255)
                    if 14 <= x <= 50 and 14 <= y <= 50 and ((x - 32) ** 2 + (y - 32) ** 2) <= 280:
                        px[x, y] = (232, 188, 108, 255)
                    if 22 <= x <= 42 and 22 <= y <= 42 and abs(x - 32) + abs(y - 32) <= 10:
                        px[x, y] = (255, 244, 218, 255)
            sample_name = 'Built-in PS1 sample tile (64×64)'

        # Slider row
        slider_panel = tk.Frame(frame, bg=PANEL)
        slider_panel.pack(fill='x', pady=(0, 10), ipady=6)
        q_var = tk.IntVar(value=self.profile['beetle_tex_quality'])

        def describe(q):
            if q == 0:
                return '0%  ·  Original PS1 Textures (Replacement Off)'
            if q <= 30:
                return f'{q}%  ·  Subtle Retro (2× crisp blend)'
            if q <= 60:
                return f'{q}%  ·  Balanced HD ({tex.scale_for_quality(q)}×)'
            if q < 100:
                return f'{q}%  ·  Crisp HD (4× enhanced)'
            return '100%  ·  Max Remastered (4× full HD)'

        top_s = tk.Frame(slider_panel, bg=PANEL)
        top_s.pack(fill='x', padx=14, pady=(4, 0))
        label(top_s, 'Old PS1', 12, MUTED).pack(side='left')
        q_lbl = label(top_s, describe(q_var.get()), 14, GOLD)
        q_lbl.pack(side='left', expand=True, padx=16)
        label(top_s, 'Upgraded HD', 12, MUTED).pack(side='right')

        slider = tk.Scale(
            slider_panel, from_=0, to=100, orient='horizontal', resolution=5,
            variable=q_var, showvalue=False, bg=PANEL, fg=GOLD, troughcolor=INK,
            activebackground=GOLD, highlightthickness=0, bd=0, length=580,
        )
        slider.pack(padx=14, pady=(2, 4))

        # Live Before / After preview
        preview = tk.Frame(frame, bg=BG)
        preview.pack(fill='both', expand=True, pady=(0, 10))
        left_col = tk.Frame(preview, bg=PANEL)
        left_col.pack(side='left', fill='both', expand=True, padx=(0, 6))
        right_col = tk.Frame(preview, bg=PANEL)
        right_col.pack(side='left', fill='both', expand=True, padx=(6, 0))
        label(left_col, f'Original PS1  ·  {sample_name[:26]}', 12, MUTED).pack(anchor='w', padx=10, pady=(6, 4))
        right_title = label(right_col, f'Upgraded ({q_var.get()}%)', 12, GOLD)
        right_title.pack(anchor='w', padx=10, pady=(6, 4))

        fit = 184 / max(sample_img.size)
        shown = tuple(max(1, round(side * fit)) for side in sample_img.size)
        before_photo = ImageTk.PhotoImage(sample_img.resize(shown, Image.Resampling.NEAREST))
        left_img_lbl = tk.Label(left_col, image=before_photo, bg=INK, bd=0)
        left_img_lbl.pack(pady=(0, 8))
        right_img_lbl = tk.Label(right_col, bg=INK, bd=0)
        right_img_lbl.pack(pady=(0, 8))
        win._preview_refs = [before_photo]

        pending = {'id': None}

        def schedule_preview(*_):
            # Coalesce slider drags so large textures do not queue up redraws.
            if pending['id']:
                win.after_cancel(pending['id'])
            pending['id'] = win.after(40, update_preview)

        def update_preview():
            pending['id'] = None
            q = q_var.get()
            q_lbl.configure(text=describe(q))
            right_title.configure(text=f'Upgraded ({q}%)')
            up = tex.upgrade_image(sample_img, q)
            disp = up.resize(shown, Image.Resampling.NEAREST if q == 0 else Image.Resampling.LANCZOS)
            after_photo = ImageTk.PhotoImage(disp)
            right_img_lbl.configure(image=after_photo)
            win._preview_refs = [before_photo, after_photo]

        slider.configure(command=schedule_preview)
        update_preview()

        def toggle_dump():
            self.change('beetle_dump_tex', not self.profile['beetle_dump_tex'])
            dump_btn.configure(
                text=('✓  Dump Textures: ON' if self.profile['beetle_dump_tex'] else '○  Dump Textures: OFF'),
                bg=GOLD if self.profile['beetle_dump_tex'] else FIELD,
                fg=INK if self.profile['beetle_dump_tex'] else WHITE,
            )

        ai_exe = tex.find_esrgan()
        use_ai = tk.BooleanVar(value=bool(ai_exe))
        ai_lbl = (
            'Engine: Real-ESRGAN AI 4× detected (tools/realesrgan/)'
            if ai_exe else
            'Engine: Built-in Pillow HD (drop realesrgan-ncnn-vulkan.exe in tools/realesrgan/ for AI 4×)'
        )
        if ai_exe:
            tk.Checkbutton(frame, text=ai_lbl, variable=use_ai, bg=BG, fg=GOLD, selectcolor=INK, activebackground=BG,
                           activeforeground=GOLD, font=('Segoe UI', -12), bd=0).pack(anchor='w', pady=(0, 4))
        else:
            label(frame, ai_lbl, 11, MUTED).pack(anchor='w', pady=(0, 4))

        gauge = ttk.Progressbar(frame, maximum=1)
        gauge.pack(fill='x', pady=(0, 8))
        job = {'cancel': None}

        def commit(q):
            p = deepcopy(self.profile)
            p['beetle_tex_quality'] = q
            p['beetle_replace_tex'] = q > 0
            if q:
                p['beetle_driver'] = 'vulkan'
            self.apply(p)

        def apply_slider():
            if job['cancel']:
                job['cancel'].set()
                status_lbl.configure(text='Cancelling after the current texture…')
                return
            q = q_var.get()
            if q == 0:
                commit(q)
                status_lbl.configure(text='Set to 0% (Original PS1). Texture replacement disabled.')
                return
            if not tex.list_textures(src_dir):
                commit(q)
                status_lbl.configure(text=f'Saved quality {q}%. Play once with Dump Textures ON, then click Build & Apply.')
                return
            if self._build and self._build.is_alive():
                status_lbl.configure(text='The previous build is still stopping. Try again in a moment.')
                return
            existing = tex.unmarked(src_dir, dst_dir)
            replace = False
            if existing:
                replace = msg.askyesnocancel(
                    'Existing HD textures',
                    f'{existing} file(s) in the HD folder were made by hand or by an older version.\n\n'
                    'Yes: replace them.   No: keep them and build the rest.', parent=win)
                if replace is None:
                    return
            with_ai = bool(use_ai.get() and ai_exe)
            engine_name = 'Real-ESRGAN AI' if with_ai else 'Pillow HD'
            cancel, updates, report = threading.Event(), queue.SimpleQueue(), {}
            job['cancel'] = cancel

            def build():
                # Worker thread: talks to the window through the queue only.
                try:
                    done = tex.build_pack(src_dir, dst_dir, q, use_ai=with_ai, esrgan_exe=ai_exe, report=report,
                                          progress=lambda *step: updates.put(('step', step)), cancelled=cancel.is_set,
                                          overwrite=replace)
                    updates.put(('done', done))
                except Exception as error:
                    logging.exception('Texture build')
                    updates.put(('error', error))

            def finish(kind, value):
                job['cancel'] = None
                build_btn.configure(text='Build & Apply')
                slider.configure(state='normal')
                gauge.configure(value=0)
                if kind == 'error':
                    status_lbl.configure(text=f'Upgrade stopped: {value}')
                    return
                extra = f" Kept {report['kept']} existing." if report['kept'] else ''
                extra += f" Skipped {report['failed']} unreadable." if report['failed'] else ''
                if report['cancelled']:
                    status_lbl.configure(text=f'Cancelled. {value} finished texture(s) stay in the HD folder.{extra}')
                    return
                commit(q)
                status_lbl.configure(text=f'Upgraded {value} texture(s) at {q}% ({engine_name}) and enabled HD Replacement!{extra}')

            def poll():
                if not win.winfo_exists():
                    return
                latest = None
                while not updates.empty():
                    kind, value = updates.get()
                    if kind != 'step':
                        finish(kind, value)
                        return
                    latest = value
                if latest and not cancel.is_set():
                    index, total, name = latest
                    gauge.configure(maximum=total, value=index)
                    status_lbl.configure(text=f'Upgrading {index} / {total} at {q}% ({engine_name})  ·  {name[:34]}')
                self.after(60, poll)

            build_btn.configure(text='Cancel')
            slider.configure(state='disabled')
            status_lbl.configure(text=f'Preparing textures at {q}% ({engine_name})…')
            gc.collect()  # free closed windows here: Tk objects must not be collected on the worker thread
            self._build = threading.Thread(target=build, name='texture-build', daemon=True)
            self._build.start()
            poll()

        def closed(event):
            if event.widget is not win:
                return
            if pending['id']:
                win.after_cancel(pending['id'])
            if job['cancel']:
                job['cancel'].set()

        win.bind('<Destroy>', closed)

        def open_dir(path):
            path.mkdir(parents=True, exist_ok=True)
            os.startfile(path)

        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x')
        build_btn = button(bar, 'Build & Apply', apply_slider, True, padx=10)
        build_btn.pack(side='left')
        dump_btn = button(
            bar,
            '✓  Dump Textures: ON' if self.profile['beetle_dump_tex'] else '○  Dump Textures: OFF',
            toggle_dump, self.profile['beetle_dump_tex'], padx=8,
        )
        dump_btn.pack(side='left', padx=6)
        button(bar, 'Dump folder', lambda: open_dir(src_dir), padx=8).pack(side='left', padx=4)
        button(bar, 'HD folder', lambda: open_dir(dst_dir), padx=8).pack(side='left', padx=4)
        button(bar, 'Close', win.destroy, padx=10).pack(side='right')

    def difficulty(self):
        p = self.profile
        r = self.row()
        for k in [*diff.DIFFICULTY_PRESETS, 'Custom']:
            button(r, 'Classic' if k == 'Standard' else k, lambda name=k: self.change('difficulty', name),
                   p['difficulty'] == k, width=12, padx=10).pack(side='left', padx=5)
        summary = (diff.DIFFICULTY_PRESETS[p['difficulty']]['summary']
                   if p['difficulty'] in diff.DIFFICULTY_PRESETS
                   else 'Choose your own challenge rules and reaction time.')
        self.hint(summary)
        r = self.row('Reaction time')
        if 'no_ff' in p['challenges']:
            label(r, 'Normal speed locked by challenge', 13, GOLD).pack(side='left')
        else:
            self.choice(r, 'focus_speed', width=8, display=lambda v: 'Off' if v == 100 else f'{v}%')
            key = 'backslash (default)' if self.med else 'F7'
            label(r, f'Hold {key} to slow play. Release for normal speed.', 13, MUTED).pack(side='left')
        r = self.row('Challenges')
        self.switches(r, [(k, v['label']) for k, v in diff.CHALLENGES.items()])
        mods_n = len(p['gameplay_mods'])
        caps_n = sum(1 for k in ('cap_hp', 'cap_def', 'cap_mp') if p[k] > 0)
        active_n = len(diff.active_cheats(p))
        total_n = len(p['custom_cheats'])
        r = self.row(f'Drafts: {mods_n}   ·   Custom caps: {caps_n}   ·   Codes: {active_n}/{total_n}')
        button(r, 'Manage cheats…', self.open_cheats, padx=8).pack(side='right', padx=(4, 10))
        button(r, 'Custom caps…', self.open_caps, padx=8).pack(side='right', padx=4)
        button(r, 'Balance & QoL mods…', self.open_modifiers, True, padx=8).pack(side='right', padx=4)
        self.hint('RAM edits are saved as drafts only. Neither backend will apply them during play.')
        self.actions(('Original gameplay', lambda: self.apply(m.original(p))),
                     ('Undo', self.rollback), ('Effective settings…', self.report))

    def report(self):
        win, frame = self.dialog('Effective settings', 650, 435, 'Next launch')
        backend = m.backend_of(self.db['paths'])
        p, notes = m.resolve(self.profile, backend)
        box = scroller(frame)
        lines = [f'SLUS-00597    /    {backend}    /    {p["difficulty"].replace("Standard", "Classic")}',
                 'Game, firmware and backend files are checked before launch.',
                 'Automatic cheats off    •    No launcher RAM writes']
        if self.med:
            lines += [f"{p['med_scale']}× window   /   {p['med_stretch']}   /   {p['med_shader']}"]
        else:
            lines += [f"{p['beetle_scale']}    /    {p['beetle_aspect']}    /    {p['beetle_driver']}    /    {p['beetle_filter']}",
                      f"PGXP   {p['beetle_pgxp']}    •    CPU   {p['beetle_cpu']}    •    GTE boost   {p['beetle_gte_oc']}"]
            shader = p['beetle_shader']
            if shader != 'none' and not beetle.shader_path(Path(self.db['paths'][2]), shader):
                notes.append('Missing shader. Post-processing skipped.')
            else:
                lines.append('Shader    ' + shader)
        for text in lines + notes:
            line = label(box, text, 14, GOLD if text in notes else WHITE)
            line.configure(wraplength=540)
            line.pack(anchor='w', padx=8, pady=6)

    def open_modifiers(self):
        win, frame = self.dialog('In-Game Balance & QoL Modifiers (SLUS-00597)', 700, 460, 'In-Game Balance & QoL Modifiers')
        label(frame, 'Research drafts only. These addresses have not passed progression and save tests.', 12, MUTED).pack(anchor='w', pady=(0, 10))

        box = scroller(frame, pady=(0, 10))

        def refresh():
            repaint(box, draw)

        def draw():
            active = set(self.profile['gameplay_mods'])
            for key, spec in diff.MODIFIERS.items():
                on = key in active
                r = tk.Frame(box, bg=PANEL)
                r.pack(fill='x', padx=10, pady=5)
                tag = 'DIFF' if spec['kind'] == 'difficulty' else 'QOL'
                button(r, ('✓  ' if on else '○  ') + spec['label'], lambda k=key, v=not on: toggle(k, v), on, padx=8).pack(side='left')
                note = label(r, f"[{tag}] {spec['note'].split(': ', 1)[-1]}", 12, MUTED)
                note.configure(wraplength=330)
                note.pack(side='left', padx=8)

        def toggle(key, enable):
            p = deepcopy(self.profile)
            active = set(p['gameplay_mods'])
            if enable:
                conflicts = set(diff.MODIFIERS[key].get('conflicts', []))
                if conflicts & set(p['challenges']):
                    raise ValueError(f"{diff.MODIFIERS[key]['label']} conflicts with an active challenge.")
                active -= conflicts
                active.add(key)
            else:
                active.discard(key)
            p['gameplay_mods'] = sorted(active)
            p['difficulty'] = 'Custom'
            self.apply(p)
            refresh()

        refresh()
        button(frame, 'Close', win.destroy).pack(anchor='e')

    def open_caps(self):
        win, frame = self.dialog('Custom Difficulty Stat Caps (SLUS-00597)', 540, 340, 'Custom Difficulty Stat Caps')
        label(frame, 'Draft only. No stat caps are written during play.', 12, MUTED).pack(anchor='w', pady=(0, 10))

        vars_map = {}
        specs = [
            ('cap_hp', 'Battle HP Cap (0 = off, 1–30)', 30),
            ('cap_def', 'Defense Cap (0 = off, 1–255)', 255),
            ('cap_mp', 'MP Cap (0 = off, 1–999)', 999),
        ]
        for key, title, hi in specs:
            r = tk.Frame(frame, bg=PANEL)
            r.pack(fill='x', pady=4, ipady=4)
            label(r, title, 14, WHITE).pack(side='left', padx=12)
            v = tk.IntVar(value=self.profile[key])
            vars_map[key] = v
            tk.Spinbox(r, from_=0, to=hi, textvariable=v, width=6, font=('Segoe UI', -14),
                       bg=FIELD, fg=WHITE, buttonbackground=FIELD, relief='flat').pack(side='right', padx=12)

        def save_caps():
            p = deepcopy(self.profile)
            for key, _, _ in specs:
                try:
                    p[key] = int(vars_map[key].get())
                except (tk.TclError, ValueError):
                    raise ValueError('Enter whole numbers for every cap, or 0 to turn one off.') from None
            if any(p[k] > 0 for k in ('cap_hp', 'cap_def', 'cap_mp')):
                p['difficulty'] = 'Custom'
            self.apply(p)
            win.destroy()

        def clear_caps():
            for v in vars_map.values():
                v.set(0)

        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x', pady=(14, 0))
        button(bar, 'Save caps', save_caps, True).pack(side='left')
        button(bar, 'Clear all', clear_caps).pack(side='left', padx=8)
        button(bar, 'Cancel', win.destroy).pack(side='right')

    def open_guide(self):
        if self._guide and self._guide.winfo_exists():
            self._guide.lift()
            self._guide.focus_set()
            return
        win, frame = self.dialog('Granstream Companion Guide', 720, 540, modal=False)
        self._guide = win
        header = label(frame, 'Companion Guide', 22, WHITE, 'Georgia')
        header.pack(anchor='w', pady=(0, 8))
        inner = scroller(frame, bg=BG)

        def refresh():
            repaint(inner, draw)

        def draw():
            done = set(self.profile['guide_done'])
            d_n, t_n = guide.progress_count(done)
            header.configure(text=f'Companion Guide  ·  {d_n}/{t_n} completed')
            for sec_title, items in guide.SECTIONS:
                label(inner, sec_title, 15, GOLD, 'Georgia').pack(anchor='w', pady=(8, 4))
                for item_id, text in items:
                    checked = item_id in done
                    r = tk.Frame(inner, bg=PANEL)
                    r.pack(fill='x', pady=2, ipady=2)
                    button(r, '✓' if checked else '○', lambda i=item_id: toggle(i), checked, width=2, padx=4).pack(side='left', padx=6)
                    line = label(r, text, 13, MUTED if checked else WHITE)
                    line.configure(wraplength=570)
                    line.pack(side='left', padx=6)

        def toggle(item_id):
            p = deepcopy(self.profile)
            done = set(p['guide_done'])
            if item_id in done:
                done.discard(item_id)
            else:
                done.add(item_id)
            p['guide_done'] = sorted(done)
            self.apply(p)
            refresh()

        refresh()

    def open_cheats(self):
        win, frame = self.dialog('GameShark & Balance Cheats', 680, 440, 'Profile GameShark Codes')
        label(frame, 'Draft codes only. Export the profile to retain these notes. No automatic writes.', 13, MUTED).pack(anchor='w', pady=(0, 10))

        list_frame = scroller(frame, pady=(0, 10))

        def refresh():
            repaint(list_frame, draw)

        def draw():
            cheats = self.profile['custom_cheats']
            if not cheats:
                label(list_frame, 'No custom cheats added yet. Click "Add code" below.', 14, MUTED).pack(padx=14, pady=14)
                return
            for idx, item in enumerate(cheats):
                r = tk.Frame(list_frame, bg=PANEL)
                r.pack(fill='x', padx=8, pady=3)
                state = '✓ ' if item['enabled'] else '○ '
                button(r, state + item['name'][:30], lambda i=idx: toggle(i), item['enabled'], padx=8).pack(side='left')
                preview = item['code'].replace('\n', ' + ')[:28]
                label(r, preview, 12, MUTED, 'Consolas').pack(side='left', padx=10)
                button(r, 'Remove', lambda i=idx: remove(i), padx=8).pack(side='right')

        def toggle(idx):
            p = deepcopy(self.profile)
            p['custom_cheats'][idx]['enabled'] = not p['custom_cheats'][idx]['enabled']
            p['difficulty'] = 'Custom'
            self.apply(p)
            refresh()

        def remove(idx):
            p = deepcopy(self.profile)
            del p['custom_cheats'][idx]
            self.apply(p)
            refresh()

        def add_code():
            name = simpledialog.askstring('Cheat name', 'Short name (e.g. Hard Mode: Half Defense)', parent=win)
            if not name:
                return
            code = simpledialog.askstring('GameShark code', 'Enter PS1 code (e.g. 8009A5D4 0064, separate lines with +)', parent=win)
            if not code:
                return
            entry = dict(name=name.strip(), code=code.strip(), enabled=True)
            diff.check_cheats([entry])
            diff.compile_mednafen_lines([entry])  # rejects code types neither backend understands
            p = deepcopy(self.profile)
            p['custom_cheats'].append(entry)
            p['difficulty'] = 'Custom'
            self.apply(p)
            refresh()

        refresh()
        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x')
        button(bar, 'Add code', add_code, True).pack(side='left')
        button(bar, 'Close', win.destroy).pack(side='right')

    def controls(self):
        challenges = set(self.profile['challenges'])
        if self.med:
            r = self.row('Fast-forward multiplier')
            self.choice(r, 'speed', width=8, display=lambda v: f'{v}×')
            if 'no_ff' in challenges or 'ironman' in challenges:
                label(r, 'Locked to 1× by active challenge', 13, GOLD).pack(side='left', padx=10)
            self.actions(('Edit keyboard bindings…', self.open_keybinds),
                         ('Modern Action preset', lambda: self.apply_med_keys(mednafen.MODERN_KEYS, 'Modern Action')),
                         ('Classic preset', lambda: self.apply_med_keys(mednafen.DEFAULT_KEYS, 'Classic')))
            b = mednafen.read_bindings(mednafen.config_path(self.db['paths'][2]))
            k = mednafen.key_label
            self.hint(f"Move: {k(b['up'])}/{k(b['down'])}/{k(b['left'])}/{k(b['right'])}   •   "
                      f"Cross/Circle/Square/Tri: {k(b['cross'])}/{k(b['circle'])}/{k(b['square'])}/{k(b['triangle'])}")
            self.hint(f"Start/Select: {k(b['start'])}/{k(b['select'])}   •   "
                      f"L1/R1/L2/R2: {k(b['l1'])}/{k(b['r1'])}/{k(b['l2'])}/{k(b['r2'])}")
            self.hint('Alt + Shift + 1   Configure gamepad in game      •      Backslash   Slow motion (Story)')
            self.hint('F9   Screenshot      •      Alt + Enter   Fullscreen      •      F12   Exit      •      Grave   Fast-forward')
        else:
            r = self.row('Layout & Speed')
            self.choice(r, 'control_scheme', width=14)
            label(r, 'FF:', 13, MUTED).pack(side='left', padx=(8, 0))
            self.choice(r, 'speed', width=6, display=lambda v: f'{v}×')
            if 'no_ff' in challenges or 'ironman' in challenges:
                label(r, '(1× locked)', 12, GOLD).pack(side='left', padx=6)
            self.switches(self.row('QoL & States'), [
                ('analog_dpad', 'Analog → D-pad'), ('beetle_rewind', 'Rewind (R)'),
                ('turbo_attack', 'Turbo (T)'), ('states', 'F2/F4 states'),
            ])
            if self.profile['control_scheme'] == 'Modern Action':
                self.hint('Modern Action: WASD move • J Attack (Cross) • K Guard (Circle) • U/I Square/Tri • Shift/Space L1/R1 • Q/E L2/R2')
            else:
                self.hint('Classic: Arrows move • K/L/J/I Cross/Circle/Square/Tri • Q/E L1/R1 • 1/3 L2/R2 • Enter/Backspace Start/Select')
            self.hint('R   Rewind   •   Hold T   Turbo Cross   •   F2 / F4   Save / load state   (states and rewind lock in Veteran and Ironman)')
            self.hint('F1   Menu   •   F5   Pause   •   F6 / ~   Fast-forward   •   F10   Screenshot   •   F11   Fullscreen   •   F12   Exit')

    def apply_med_keys(self, mapping, label_name):
        cfg = mednafen.config_path(self.db['paths'][2])
        mednafen.write_bindings(mapping, cfg)
        self.note = f'Mednafen bindings set to {label_name}'
        self.show('Controls')

    def open_keybinds(self):
        cfg = mednafen.config_path(self.db['paths'][2])
        bindings = mednafen.read_bindings(cfg)
        win, frame = self.dialog('Mednafen Keyboard Bindings', 560, 520, 'Keyboard Bindings')
        win.unbind('<Escape>')
        status = label(frame, 'Click a button, then press the new key on your keyboard.', 13, GOLD)
        status.pack(anchor='w', pady=(0, 8))

        grid = tk.Frame(frame, bg=BG)
        grid.pack(fill='both', expand=True)
        waiting = {'btn': None}
        widgets = {}

        def start_capture(key_name, title):
            def arm():
                # After this event, so the Enter that pressed the button is not captured.
                waiting['btn'] = key_name
                win.focus_set()

            win.after_idle(arm)
            status.configure(text=f'Press a key for {title} (Esc to cancel)…')

        for idx, (key_name, title) in enumerate(mednafen.BUTTON_ORDER):
            col = idx // 7
            row_i = idx % 7
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=row_i, column=col, sticky='ew', padx=4, pady=3)
            grid.columnconfigure(col, weight=1)
            label(cell, title, 13, WHITE).pack(side='left', padx=8, pady=4)
            btn = button(cell, mednafen.key_label(bindings[key_name]),
                         lambda k=key_name, t=title: start_capture(k, t), padx=8)
            btn.pack(side='right', padx=6, pady=2)
            widgets[key_name] = btn

        def on_key(event):
            target = waiting['btn']
            sym = event.keysym.lower()
            if not target:
                if sym == 'escape':
                    win.destroy()
                return
            if sym == 'escape':
                waiting['btn'] = None
                status.configure(text='Cancelled.')
                return
            code = mednafen.TK_TO_SDL.get(sym)
            if code is None:
                status.configure(text=f'Unsupported key: {event.keysym}. Try letters, arrows, numbers, Enter, Space, Shift.')
                return
            bindings[target] = code
            widgets[target].configure(text=mednafen.key_label(code))
            waiting['btn'] = None
            shared = [title for name, title in mednafen.BUTTON_ORDER if name != target and bindings[name] == code]
            status.configure(text=f'Bound {target} to {mednafen.key_label(code)}.'
                             + (f' Also used by {", ".join(shared)}.' if shared else ''))
            return 'break'

        win.bind('<Key>', on_key)

        def save_and_close():
            mednafen.write_bindings(bindings, cfg)
            self.note = 'Mednafen keyboard bindings saved'
            win.destroy()
            self.show('Controls')

        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x', pady=(10, 0))
        button(bar, 'Save bindings', save_and_close, True).pack(side='left')
        button(bar, 'Cancel', win.destroy).pack(side='right')

    def defaults(self):
        # Reset settings, not the player's own content. Codes are kept but switched off.
        p = deepcopy(m.DEFAULT)
        for key in ('guide_done', 'custom_cheats', 'backup_limit'):
            p[key] = deepcopy(self.profile[key])
        for cheat in p['custom_cheats']:
            cheat['enabled'] = False
        self.apply(p)

    def rollback(self):
        if self.undo:
            self.db['profiles'] = self.undo['profiles']
            self.db['active'] = self.undo['active']
            self.db['recent'] = self.undo['recent']
            self.undo = None
            self.persist()
        else:
            self.info.configure(text='No profile change to undo this session.')

    def setup(self):
        self.hint('Choose a backend and your own US disc and BIOS. Each backend uses a separate memory card.')

        def backend(kind):
            if kind == 'mednafen':
                self.paths[2].set(str(mednafen.PROGRAM))
            else:
                self.paths[2].set(str(beetle.PROGRAM))

        self.actions(('Beetle PSX HW (Open-Source HD · Recommended)', lambda: backend('beetle')),
                     ('Mednafen (Authentic 4:3 Retro)', lambda: backend('mednafen')))
        self.paths = []
        for title, path, pattern in zip(['USA disc sheet', 'PlayStation BIOS', 'Emulator executable'],
                                        self.db['paths'], ['*.cue', '*.bin', '*.exe']):
            self.hint(title)
            r = self.row()
            v = tk.StringVar(value=path)
            self.paths.append(v)

            def browse(var=v, ext=pattern):
                name = files.askopenfilename(filetypes=[('Select file', ext)])
                if name:
                    var.set(name)

            button(r, 'Browse', browse).pack(side='right', padx=8)
            tk.Entry(r, textvariable=v, font=('Segoe UI', -15), bg=PANEL, fg=WHITE, insertbackground=WHITE,
                     relief='flat').pack(fill='x', expand=True, side='left', padx=12)
        self.actions(('Verify and finish', lambda: self.validate_files([v.get().strip().strip('"') for v in self.paths])))

    def validate_files(self, paths):
        def done(result):
            self.db['paths'] = [str(result[i]) for i in (1, 2, 0)]
            m.save(self.db)
            self.valid = True
            backend_name = 'Mednafen' if self.med else 'Beetle PSX HW'
            self.recover_card()
            self.note = f'Verified   ·   SLUS-00597   /   BIOS   /   {backend_name}'
            self.show('Home')

        self.worker(lambda: m.verify(paths), done, 'Checking files…')

    def worker(self, fn, done, status):
        self.busy = True
        self.info.configure(text=status)
        self.body.pack_forget()
        wait = label(self, status, 24, GOLD, 'Georgia')
        wait.pack(expand=True)
        for b in self.nav.winfo_children():
            if isinstance(b, tk.Button):
                b.configure(state='disabled')
        task = self.pool.submit(fn)

        def poll():
            if not task.done():
                self.after(150, poll)
                return
            self.busy = False
            wait.destroy()
            try:
                result = task.result()
            except Exception:
                self.valid = False
                self.note = 'Check your files and settings in Diagnostics.'
                if self.page == 'Setup':
                    self.body.pack(fill='both', expand=True)
                    for b in self.nav.winfo_children():
                        if isinstance(b, tk.Button):
                            b.configure(state='normal')
                    self.info.configure(text='Verification failed. Check the selected files.')
                    try:
                        task.result()
                    except Exception as error:
                        logging.exception('Setup')
                        msg.showerror('Verification failed', str(error))
                    return
                raise
            done(result)

        self.after(100, poll)

    def start(self, continuing=False):
        if 'single_slot' in self.profile['challenges']:
            try:
                used = self.saves_found()
            except (ValueError, OSError):
                used = 0
            if used > 1 and not msg.askyesno(
                'One-slot challenge',
                f'Your memory card currently has {used} occupied slots. Continue anyway?'
            ):
                return
        if diff.effective_cheats(self.profile):
            msg.showinfo('Drafts disabled', 'Old stat edits and personal codes are stored in the profile only. This session uses original combat stats.')
        if continuing:
            msg.showinfo('Continue from memory card', 'Press Start at the title, choose Data Load and select your saved slot.')

        def done(seconds):
            self.db['seconds'] += seconds
            self.touch()
            m.save(self.db)
            self.valid = True
            self.note = f'Session complete   ·   {seconds//60}m {seconds%60}s'
            logging.info('Session finished in %ds', seconds)
            self.show('Home')

        logging.info('Launch %s difficulty=%s', m.backend_of(self.db['paths']), self.profile['difficulty'])
        self.worker(lambda: m.run(self.db['paths'], self.profile), done,
                    'Checking files and running the game…')

    def saves_found(self):
        card = self.active_card()
        return cards.count(cards.read(card.path)) if card.path.exists() else 0

    def folder(self, name):
        path = m.DATA / name
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def saves(self):
        limit = self.profile['backup_limit']
        ret = f'keep last {limit}' if limit else 'unlimited'
        try:
            self.hint(f'{self.saves_found()} of 15 slots in use   •   Backup retention: {ret}   •   Auto-backup on launch')
        except (ValueError, OSError) as error:
            self.hint(str(error))
        self.actions(('Manage slots…', self.open_slots), ('Backup history…', self.open_backups),
                     ('Back up now', lambda: self.manage('backup')),
                     ('Practice…', lambda: self.practice(self.active_card().path)))
        r = self.actions(('Export card', lambda: self.manage('export')), ('Import card', lambda: self.manage('restore')))
        label(r, 'Keep backups:', 13, MUTED).pack(side='left', padx=(14, 0))
        self.choice(r, 'backup_limit', width=10, display=lambda v: str(v) if v else 'Unlimited')
        shots = sorted((m.DATA / 'screenshots').glob('*.png'), key=lambda f: f.stat().st_mtime, reverse=True)
        card_folder = 'medcards' if self.med else 'beetlecards'
        self.actions(('Open backups', lambda: self.folder(self.active_card().backups)),
                     ('Memory cards', lambda: self.folder(card_folder)),
                     ('Open screenshots', lambda: self.folder('screenshots')),
                     (f'Gallery ({len(shots)})', lambda: self.open_gallery(shots)))
        if shots:
            strip = tk.Frame(self.inner, bg=BG)
            strip.pack(fill='x', pady=(6, 0))
            for shot in shots[:4]:
                try:
                    with Image.open(shot) as im:
                        img = ImageOps.fit(im.convert('RGB'), (116, 82))
                    photo = ImageTk.PhotoImage(img)
                    self._thumbs.append(photo)
                    b = tk.Button(strip, image=photo, command=lambda f=shot: os.startfile(f),
                                  bg=PANEL, relief='flat', cursor='hand2', bd=1)
                    b.pack(side='left', padx=(0, 8))
                except (OSError, ValueError, SyntaxError):
                    continue
        else:
            self.hint(f'No screenshots yet   •   Press F{9 if self.med else 10} during play to capture.')

    def open_slots(self):
        card = self.active_card()
        win, frame = self.dialog('Per-Slot Memory Card Manager', 640, 480, 'Memory Card Slots (1–15)')
        box = scroller(frame, pady=(0, 10))

        def refresh():
            repaint(box, draw)

        def draw():
            slots = card.slots()
            used = [s for s in slots if s['used']]
            if not used:
                label(box, 'No saved blocks on this card yet.', 14, MUTED).pack(padx=14, pady=14)
                return
            for s in used:
                r = tk.Frame(box, bg=PANEL)
                r.pack(fill='x', padx=8, pady=3)
                label(r, f"Slot {s['slot']:02d}   ·   {s['title'][:38]}", 14, WHITE).pack(side='left', padx=6)
                button(r, 'Delete', lambda n=s['slot']: delete_one(n), padx=8).pack(side='right', padx=4)

        def delete_one(slot_num):
            if not msg.askyesno('Delete slot', f'Back up card and delete Slot {slot_num}?', parent=win):
                return
            with launch.locked(m.DATA):
                card.delete_slot(slot_num, limit=self.profile['backup_limit'])
            self.note = f'Deleted slot {slot_num}'
            refresh()
            self.show('Saves')

        def import_one():
            old = m.DATA / 'memcards'  # cards of the retired DuckStation backend
            src = files.askopenfilename(parent=win, filetypes=[('PS1 memory card', '*.mcd *.mcr *.srm')],
                                        initialdir=old if old.is_dir() else m.DATA)
            if not src:
                return
            raw = cards.read(Path(src))
            occupied = [s for s in cards.list_slots(raw) if s['used']]
            if not occupied:
                raise ValueError('No SLUS-00597 saves found in the selected file.')
            choices = ', '.join(f"{s['slot']} ({s['title'][:20]})" for s in occupied)
            pick = simpledialog.askinteger('Import single slot', f'Choose slot number to import:\n{choices}',
                                           parent=win, minvalue=1, maxvalue=15)
            if not pick:
                return
            with launch.locked(m.DATA):
                dst = card.copy_slot(raw, pick, limit=self.profile['backup_limit'])
            self.note = f'Imported slot {pick} into slot {dst}'
            refresh()
            self.show('Saves')

        refresh()
        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill='x')
        button(bar, 'Import single slot…', import_one, True).pack(side='left')
        button(bar, 'Close', win.destroy).pack(side='right')

    def practice(self, path, dialog=None):
        if not path.is_file():
            raise ValueError('Save at a crystal first or choose a backup with progress.')
        with launch.locked(m.DATA):
            raw = cards.read(path)
        names = [s['title'] for s in cards.list_slots(raw) if s['used']]
        if not names:
            raise ValueError('No saved game on this card.')
        detail = '\n'.join(names[:5])
        if len(names) > 5:
            detail += f'\n+ {len(names)-5} more'
        if not msg.askyesno('Practice from a copy',
                f'{detail}\n\nChoose Data Load in the game. Saves, states and screenshots from this run '
                'are discarded on exit. Start practice?', parent=dialog or self):
            return
        if dialog:
            dialog.destroy()
        paths, profile = list(self.db['paths']), deepcopy(self.profile)

        def done(seconds):
            self.note = 'Practice ended. Your regular card is unchanged.'
            self.show('Saves')

        self.worker(lambda: m.run(paths, profile, rehearsal=raw), done,
                    'Practice   •   Temporary saves only')

    def open_backups(self):
        card = self.active_card()
        win, frame = self.dialog('Backup History', 760, 500, 'Automatic & Manual Backups')
        box = scroller(frame, pady=(0, 10))
        items = card.list_backups()
        if not items:
            label(box, 'No backups yet.', 14, MUTED).pack(padx=14, pady=14)
        else:
            for item in items:
                r = tk.Frame(box, bg=PANEL)
                r.pack(fill='x', padx=8, pady=3)
                stamp = datetime.fromtimestamp(item['mtime']).strftime('%Y-%m-%d %H:%M:%S')
                label(r, f"{stamp}   ·   {item['saves']} save(s)" + ('   ·   any backend' if item['shared'] else ''), 14, WHITE).pack(side='left', padx=6)
                if item['saves']:
                    button(r, 'Practice', lambda p=item['path']: self.practice(p, win), padx=8).pack(side='right', padx=4)
                    button(r, 'Restore', lambda p=item['path']: restore_one(p), padx=8).pack(side='right', padx=4)

                if item['saves']:
                    label(box, item['summary'], 13, MUTED).pack(anchor='w', padx=16, pady=(0, 6))

        def restore_one(path):
            if not msg.askyesno('Restore backup', f'Back up current card and restore {path.name}?', parent=win):
                return
            with launch.locked(m.DATA):
                card.restore(path, limit=self.profile['backup_limit'])
            self.note = 'Restored backup ' + path.name
            win.destroy()
            self.show('Saves')

        button(frame, 'Close', win.destroy).pack(anchor='e')

    def open_gallery(self, shots):
        win, frame = self.dialog('Screenshot Gallery', 780, 520, f'Screenshots ({len(shots)})')
        grid = scroller(frame, bg=BG)
        refs = win._refs = []
        if not shots:
            label(grid, 'No screenshots captured yet.', 14, MUTED).pack(pady=20)

        def add(index):
            # One per idle cycle: decoding dozens of 4K captures at once would freeze the window.
            if index >= len(shots) or not win.winfo_exists():
                return
            shot = shots[index]
            try:
                with Image.open(shot) as im:
                    photo = ImageTk.PhotoImage(ImageOps.fit(im.convert('RGB'), (165, 118)))
            except (OSError, ValueError, SyntaxError):
                photo = None
            if photo:
                place = len(refs)
                refs.append(photo)
                tk.Button(grid, image=photo, command=lambda f=shot: os.startfile(f), bg=PANEL, relief='flat',
                          cursor='hand2', bd=1).grid(row=place // 4, column=place % 4, padx=6, pady=6)
            self.after(1, add, index + 1)

        add(0)
        button(frame, 'Close', win.destroy).pack(anchor='e', pady=(8, 0))

    def manage(self, mode):
        card = self.active_card()
        limit = self.profile['backup_limit']
        with launch.locked(m.DATA):
            if mode == 'restore':
                source = files.askopenfilename(filetypes=[('Raw memory card', '*.mcd *.mcr *.srm')])
                if not source or not msg.askyesno('Import', 'Back up and replace the whole card for this backend?'):
                    return
                card.restore(Path(source), limit=limit)
            else:
                card.prepare()
                if mode == 'backup':
                    card.backup(limit=limit)
                else:
                    target = files.asksaveasfilename(defaultextension='.mcd', filetypes=[('Raw memory card', '*.mcd')])
                    if not target:
                        return
                    if Path(target).suffix.lower() != '.mcd':
                        raise ValueError('Use a .mcd filename.')
                    # The save dialog has already confirmed replacing an existing file.
                    cards.atomic(Path(target), cards.read(card.path))
        self.note = 'Card operation complete   ·   ' + mode
        self.show('Saves')

    def touch(self):
        name = self.db['active']
        self.db['recent'] = [name] + [k for k in self.db['recent'] if k != name][:4]

    def select(self, name):
        self.undo = deepcopy(self.db)
        self.db['active'] = name
        self.touch()
        self.persist()

    def profiles(self):
        r = self.row('Active profile')
        c = ttk.Combobox(r, state='readonly', values=list(self.db['profiles']), font=('Segoe UI', -15))
        c.set(self.db['active'])
        c.pack(side='left', padx=10)
        c.bind('<<ComboboxSelected>>', lambda e: self.select(c.get()))
        self.hint('Recent   /   ' + ('   ·   '.join(self.db['recent'])[:94] or 'Choose a profile or play to begin'))
        self.actions(('Duplicate', lambda: self.create(self.profile)), ('Delete', self.remove),
                     ('Restore defaults', self.defaults), ('Undo', self.rollback))
        self.hint('Portable profiles include settings only. Each backend has its own memory card.')
        self.actions(('Export settings', self.export_profile), ('Import settings', self.import_profile))

    def create(self, p):
        migrated = m.migrate_profile(p)
        m.check(migrated)
        name = simpledialog.askstring('New profile', 'Choose a unique name (1–20 characters)')
        if not name:
            return
        name = name.strip()
        if not name or len(name) > 20 or name in self.db['profiles']:
            raise ValueError('Choose a different name.')
        self.undo = deepcopy(self.db)
        self.db['profiles'][name] = deepcopy(migrated)
        self.db['active'] = name
        self.touch()
        self.persist()

    def remove(self):
        name = self.db['active']
        if name == 'Default':
            raise ValueError('Keep Default as a recovery profile. Use Restore defaults to reset it.')
        if msg.askyesno('Delete profile', f'Remove {name}? Saves will stay on disk.'):
            self.undo = deepcopy(self.db)
            del self.db['profiles'][name]
            self.db['recent'] = [k for k in self.db['recent'] if k != name]
            self.db['active'] = 'Default'
            self.persist()

    def export_profile(self):
        path = files.asksaveasfilename(defaultextension='.json', filetypes=[('Profile', '*.json')])
        if path:
            if Path(path).suffix.lower() != '.json':
                raise ValueError('Use a new JSON filename.')
            # The save dialog has already confirmed replacing an existing file.
            cards.atomic(Path(path), json.dumps(dict(schema=1, profile=self.profile), indent=2).encode())
            self.info.configure(text='Profile exported.')

    def import_profile(self):
        path = files.askopenfilename(filetypes=[('Profile', '*.json')])
        if path:
            obj = json.loads(Path(path).read_text(encoding='utf-8-sig'))
            if not isinstance(obj, dict) or obj.get('schema') != 1 or 'profile' not in obj:
                raise ValueError('Unsupported profile format.')
            self.create(obj['profile'])

    def diagnostics(self):
        log_folder = mednafen.PROGRAM.parent if self.med else 'beetle/logs'
        self.actions(('Verify files', lambda: self.validate_files(self.db['paths'])),
                     ('Change paths', lambda: self.show('Setup')),
                     ('Restore defaults', self.defaults),
                     ('Open logs', lambda: self.folder(log_folder)), ('Effective settings', self.report))
        self.hint('Mednafen   •   Alt + Shift + 1 for gamepad, backslash for Story slow motion.' if self.med
                  else 'Beetle PSX HW   •   Open-source Vulkan/OpenGL HD core via RetroArch. Press F1 in-game for quick menu.')
        self.hint('Visual problems? Restore defaults and use Play for a clean boot. Choose Data Load to recover your save.')
        self.hint('Last emulator log   /   Local only   •   Logs can contain private paths and device information')
        box = tk.Text(self.inner, height=9, width=55, bg=INK, fg=MUTED, font=('Consolas', -13), padx=12, pady=10, wrap='word', relief='flat')
        box.pack(fill='both', expand=True)
        log = mednafen.PROGRAM.parent / 'session.log' if self.med else m.DATA / 'beetle/logs/retroarch.log'
        hd_log = m.DATA / 'beetle-hd/logs/retroarch.log'
        if not self.med and hd_log.exists() and (not log.exists() or hd_log.stat().st_mtime > log.stat().st_mtime):
            log = hd_log
        if log.exists():
            with log.open(encoding='utf-8', errors='replace') as f:
                # Core logs grow to megabytes. The shader-module lines carry no diagnostic value.
                recent = deque((line for line in f if 'Creating shader module' not in line), maxlen=400)
            box.insert('end', ''.join(recent))
            box.see('end')
        else:
            box.insert('end', 'Launch the game to collect diagnostics.')
        box.configure(state='disabled')


if __name__ == '__main__':
    m.HOME.mkdir(exist_ok=True)
    m.DATA.mkdir(exist_ok=True)
    logging.basicConfig(filename=m.DATA / 'launcher.log',
                        level=logging.INFO, format='%(asctime)s %(message)s')
    try:
        with launch.locked(m.HOME):
            App().mainloop()
    except Exception as error:
        logging.exception('Startup')
        msg.showerror('Reforged', str(error))
