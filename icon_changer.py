#!/usr/bin/python3
import os, tempfile, hashlib, base64, json, re
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk as G, Gio, GLib, GdkPixbuf as P

DATA=Path(GLib.get_user_data_dir())
APPS=DATA/'applications'
ROOT=DATA/'icon-studio'
MARK=b'# IconStudio-v1 '
def digest(b): return hashlib.sha256(b).hexdigest()
def atomic(p,b,mode=0o644):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(b)
            f.flush()
            os.fchmod(f.fileno(),mode)
            os.fsync(f.fileno())
        except Exception:
            tmp.unlink()
            raise
    try: tmp.replace(p)
    finally: tmp.unlink(missing_ok=True)

def target(app):
    src=Path(app.get_filename())
    ident=app.get_id()
    if not ident or Path(ident).name!=ident or not ident.endswith('.desktop'):
        raise ValueError('Invalid launcher ID')
    dst=src if APPS in src.parents else APPS/ident
    if dst.is_symlink() or (dst!=src and dst.exists()):
        raise ValueError('A conflicting local launcher exists. Refresh the list or check '+str(dst))
    return src,dst

def snapshot(app):
    src,dst=target(app)
    return dst,src.read_bytes()

def change(app,expected,icon=None):
    src,dst=target(app)
    raw=src.read_bytes()
    if (dst,raw)!=expected: raise ValueError('Launcher changed. Refresh and try again.')
    mode=src.stat().st_mode & 0o777 if src==dst else 0o644
    local=src==dst
    original=raw
    if raw.startswith(MARK):
        header,body=raw.split(b'\n',1)
        info=json.loads(header[len(MARK):])
        if digest(body)!=info['hash'] or not local:
            raise ValueError('This launcher was edited elsewhere. Your edits have been preserved.')
        local=info['local']
        original=base64.b64decode(info['original'])
    if icon is None:
        if not raw.startswith(MARK): raise ValueError('No saved change')
        if local: atomic(dst,original,mode)
        else: dst.unlink()
        return
    key=GLib.KeyFile()
    key.load_from_data(original.decode(),len(original),GLib.KeyFileFlags.KEEP_COMMENTS|GLib.KeyFileFlags.KEEP_TRANSLATIONS)
    for k in key.get_keys('Desktop Entry')[0]:
        if k.startswith('Icon['): key.remove_key('Desktop Entry',k)
    key.set_string('Desktop Entry','Icon',icon)
    body=key.to_data()[0].encode()
    info=dict(hash=digest(body),local=local,original=base64.b64encode(original).decode())
    atomic(dst,MARK+json.dumps(info).encode()+b'\n'+body,mode)

def import_icon(path):
    path=Path(path)
    if path.suffix.lower()=='.svg':
        import cairo, io
        gi.require_version('Rsvg','2.0')
        from gi.repository import Rsvg
        with path.open('rb') as f:
            data=f.read(16*1024*1024+1)
        if len(data)>16*1024*1024:
            raise ValueError('Choose an SVG up to 16 MiB.')
        # Load without a base URI so the image cannot read neighboring files.
        svg=Rsvg.Handle.new_from_data(data)
        ok,w,h=svg.get_intrinsic_size_in_pixels()
        if not ok:
            _,_,_,_,has_box,box=svg.get_intrinsic_dimensions()
            w,h=(box.width,box.height) if has_box else (512,512)
        if not (w>0 and h>0):
            raise ValueError('SVG has an empty canvas.')
        scale=512/max(w,h)
        rect=Rsvg.Rectangle()
        rect.width,rect.height=w*scale,h*scale
        rect.x,rect.y=(512-rect.width)/2,(512-rect.height)/2
        surface=cairo.ImageSurface(cairo.FORMAT_ARGB32,512,512)
        svg.render_document(cairo.Context(surface),rect)
        buf=io.BytesIO()
        surface.write_to_png(buf)
        return buf.getvalue()
    fmt,w,h=P.Pixbuf.get_file_info(str(path))
    if not fmt or fmt.get_name()!='png' or not 0<w*h<=32000000:
        raise ValueError('Choose a valid PNG up to 32 megapixels.')
    pix=P.Pixbuf.new_from_file_at_scale(str(path),min(512,w),min(512,h),True)
    size=max(pix.get_width(),pix.get_height())
    square=P.Pixbuf.new(P.Colorspace.RGB,True,8,size,size)
    square.fill(0)
    pix.copy_area(0,0,pix.get_width(),pix.get_height(),square,(size-pix.get_width())//2,(size-pix.get_height())//2)
    return bytes(square.save_to_bufferv('png',[],[])[1])

def box(vertical=False,gap=10):
    return G.Box(orientation=G.Orientation.VERTICAL if vertical else G.Orientation.HORIZONTAL,spacing=gap)
def add(b,w,grow=False):
    b.pack_start(w,grow,grow,0)
    return w
def scroll(b,w):
    s=add(b,G.ScrolledWindow(min_content_height=130),True)
    s.set_policy(G.PolicyType.NEVER,G.PolicyType.AUTOMATIC)
    s.add(w)
def button(b,label,fn):
    w=add(b,G.Button(label=label))
    w.connect('clicked',lambda *_:fn())
    return w
def label(b,title='',grow=False):
    return add(b,G.Label(label=title,xalign=0,ellipsize=3,max_width_chars=36),grow)
def picture(icon,size):
    w=G.Image()
    w.set_from_gicon(icon or Gio.ThemedIcon.new('application-x-executable'),G.IconSize.DIALOG)
    w.set_pixel_size(size)
    return w

class Studio(G.ApplicationWindow):
    def __init__(self,application):
        super().__init__(application=application,title='Icon Changer',default_width=960,default_height=680)
        self.set_icon_name('io.local.IconChanger')
        bar=G.HeaderBar(title='Icon Changer',show_close_button=True)
        self.set_titlebar(bar)
        refresh=G.Button.new_from_icon_name('view-refresh-symbolic',G.IconSize.BUTTON)
        refresh.set_tooltip_text('Refresh applications and icons')
        refresh.connect('clicked',lambda *_:self.load())
        bar.pack_start(refresh)
        main=box(False,0)
        self.add(main)
        left=add(main,box(True))
        left.set_border_width(14)
        left.set_size_request(288,-1)
        self.search=add(left,G.SearchEntry(placeholder_text='Search applications'))
        self.hidden=add(left,G.CheckButton(label='Include hidden launchers'))
        self.count=label(left)
        self.rows=G.ListBox(selection_mode=G.SelectionMode.SINGLE)
        scroll(left,self.rows)
        self.rows.connect('row-selected',self.select)
        self.search.connect('search-changed',lambda *_:self.filter())
        self.hidden.connect('toggled',lambda *_:self.filter())
        add(main,G.Separator(orientation=G.Orientation.VERTICAL))
        right=add(main,box(True,14),True)
        right.set_border_width(22)
        top=add(right,box(False,18))
        self.preview=add(top,G.Image())
        self.preview.set_size_request(96,96)
        detail=add(top,box(True,5),True)
        self.title_label=label(detail)
        self.ident=label(detail)
        self.status=label(detail)
        button(top,'Open PNG or SVG…',self.choose)
        add(right,G.Separator())
        self.query=add(right,G.SearchEntry(placeholder_text='Search installed icons by name'))
        self.query.connect('search-changed',lambda *_:self.page(0))
        self.model=G.ListStore(P.Pixbuf,str)
        self.grid=G.IconView.new_with_model(self.model)
        self.grid.set_pixbuf_column(0)
        self.grid.set_tooltip_column(1)
        self.grid.set_item_width(56)
        self.grid.connect('selection-changed',self.pick)
        scroll(right,self.grid)
        nav=add(right,box())
        self.range=label(nav,'',True)
        self.prev=button(nav,'Previous',lambda:self.page(self.offset-60))
        self.next=button(nav,'Next',lambda:self.page(self.offset+60))
        add(right,G.Separator())
        bottom=add(right,box())
        self.restore=button(bottom,'Restore original',lambda:self.save(True))
        add(bottom,box(),True)
        self.cancel=button(bottom,'Discard',lambda:self.select(None,self.rows.get_selected_row()))
        self.apply=button(bottom,'Apply icon',lambda:self.save(False))
        self.apply.get_style_context().add_class('suggested-action')
        self.load()
        self.show_all()

    def load(self,wanted=None):
        self.theme=G.IconTheme.get_default()
        self.names=sorted(set(self.theme.list_icons(None)),key=lambda n:(n.endswith('-symbolic'),n.lower()))
        self.page(0)
        for r in self.rows.get_children(): r.destroy()
        for app in sorted(Gio.AppInfo.get_all(),key=lambda a:a.get_display_name().casefold()):
            if not isinstance(app,Gio.DesktopAppInfo) or not app.get_filename(): continue
            r=G.ListBoxRow()
            r.app=app
            b=box()
            b.set_border_width(7)
            r.add(b)
            add(b,picture(app.get_icon(),32))
            name=app.get_display_name()
            label(b,name,True).set_max_width_chars(20)
            r.set_tooltip_text(app.get_id())
            self.rows.add(r)
        self.rows.show_all()
        self.filter(wanted)

    def filter(self,wanted=None):
        q=self.search.get_text().casefold()
        visible=[]
        for r in self.rows.get_children():
            a=r.app
            show=(self.hidden.get_active() or a.should_show()) and q in (a.get_display_name()+' '+a.get_id()).casefold()
            r.set_visible(show)
            if show: visible.append(r)
        self.count.set_text(f'{len(visible)} launchers')
        row=next((r for r in visible if r.app.get_id()==wanted),visible[0] if visible else None)
        self.rows.select_row(row)
        self.select(None,row)

    def select(self,_,row):
        self.grid.unselect_all()
        self.apply.set_sensitive(False)
        self.cancel.set_sensitive(False)
        self.restore.set_sensitive(False)
        self.app=None
        self.pending=None
        self.preview.clear()
        self.status.set_text('')
        self.ident.set_text('')
        self.title_label.set_text('No matching applications')
        if not row: return
        a=row.app
        self.title_label.set_markup('<big><b>'+GLib.markup_escape_text(a.get_display_name())+'</b></big>')
        self.ident.set_text(a.get_id())
        self.ident.set_tooltip_text(a.get_filename())
        try:
            self.expected=snapshot(a)
            self.app=a
            changed=self.expected[1].startswith(MARK)
            self.restore.set_sensitive(changed)
            self.status.set_text('Custom icon' if changed else 'Current icon')
            self.preview.set_from_gicon(a.get_icon() or Gio.ThemedIcon.new('application-x-executable'),G.IconSize.DIALOG)
            self.preview.set_pixel_size(88)
        except Exception as e:
            self.status.set_text(str(e))
        self.status.set_tooltip_text(self.status.get_text())

    def page(self,start):
        q=self.query.get_text().casefold()
        names=[n for n in self.names if q in n.casefold()]
        self.offset=start
        self.model.clear()
        for n in names[start:start+60]:
            try:
                pix=self.theme.load_icon(n,48,G.IconLookupFlags.FORCE_SIZE)
                if pix: self.model.append([pix,n])
            except GLib.Error: pass
        self.range.set_text(f'{start+1}–{min(start+60,len(names))} of {len(names)} icons' if names else 'No matching icons')
        self.prev.set_sensitive(start>0)
        self.next.set_sensitive(start+60<len(names))
        self.grid.get_vadjustment().set_value(0)

    def stage(self,value,pix,name):
        self.pending=value
        self.preview.set_from_pixbuf(pix)
        self.status.set_text('Preview · '+name)
        self.status.set_tooltip_text(name)
        self.apply.set_sensitive(True)
        self.cancel.set_sensitive(True)

    def pick(self,grid):
        paths=grid.get_selected_items()
        if paths and self.app:
            n=self.model[paths[0]][1]
            try: self.stage(n,self.theme.load_icon(n,88,G.IconLookupFlags.FORCE_SIZE),n)
            except GLib.Error as e: self.error(e)

    def error(self,e):
        d=G.MessageDialog(transient_for=self,modal=True,message_type=G.MessageType.ERROR,buttons=G.ButtonsType.CLOSE,text=str(e))
        d.run()
        d.destroy()

    def choose(self):
        if not self.app: return
        d=G.FileChooserNative.new('Choose a PNG or SVG',self,G.FileChooserAction.OPEN,'Open','Cancel')
        f=G.FileFilter()
        f.set_name('PNG and SVG images')
        f.add_mime_type('image/png')
        f.add_mime_type('image/svg+xml')
        d.add_filter(f)
        if d.run()==G.ResponseType.ACCEPT:
            try:
                path=Path(d.get_filename())
                data=import_icon(path)
                loader=P.PixbufLoader.new_with_type('png')
                loader.write(data)
                loader.close()
                self.grid.unselect_all()
                self.stage(data,loader.get_pixbuf().scale_simple(88,88,P.InterpType.BILINEAR),path.name)
            except Exception as e: self.error(e)
        d.destroy()

    def save(self,restore):
        try:
            a=self.app
            icon=None if restore else self.pending
            if isinstance(icon,bytes):
                p=ROOT/(digest(icon)+'.png')
                atomic(p,icon)
                icon=str(p)
            change(a,self.expected,icon)
            self.load(a.get_id())
            self.status.set_text('Original restored' if restore else 'Icon saved')
        except Exception as e: self.error(e)

if __name__=='__main__':
    GLib.set_application_name('Icon Changer')
    app=G.Application(application_id='io.local.IconChanger')
    app.connect('activate',lambda a:(a.get_active_window() or Studio(a)).present())
    app.run()
