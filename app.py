import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from image_processor import crop_image, get_image_files, process_folder


class ImageCropApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("이미지 크롭 도구")
        self.root.geometry("960x700")
        self.root.minsize(700, 520)

        self.folder_path: str | None = None
        self.image_files: list[str] = []
        self.preview_photo = None
        self._updating = False
        self.controls: dict[str, dict] = {}

        self._build()

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build(self):
        # Pack order matters: bottom items must be packed before the expanding center
        self._build_toolbar()
        ttk.Separator(self.root).pack(fill='x')
        self._build_bottom()                              # side='bottom'
        ttk.Separator(self.root).pack(fill='x', side='bottom')
        self._build_content()                             # fill='both' expand=True

    def _build_toolbar(self):
        f = ttk.Frame(self.root, padding=(8, 5))
        f.pack(fill='x', side='top')
        ttk.Button(f, text="폴더 열기", command=self._open_folder).pack(side='left')
        self.path_lbl = ttk.Label(f, text="폴더를 선택해주세요.", foreground='gray')
        self.path_lbl.pack(side='left', padx=10)

    def _build_bottom(self):
        f = ttk.Frame(self.root, padding=(8, 5))
        f.pack(fill='x', side='bottom')
        self.run_btn = ttk.Button(f, text="크롭 실행", command=self._run)
        self.run_btn.pack(side='left')
        self.pbar = ttk.Progressbar(f, maximum=100, mode='determinate', length=200)
        self.pbar.pack(side='left', fill='x', expand=True, padx=10)
        self.status_lbl = ttk.Label(f, text="", width=14, anchor='e')
        self.status_lbl.pack(side='left')

    def _build_content(self):
        outer = ttk.Frame(self.root)
        outer.pack(fill='both', expand=True, side='top')

        # Left panel — fixed width file list
        lf = ttk.LabelFrame(outer, text="이미지 목록", padding=4, width=240)
        lf.pack(side='left', fill='y', padx=6, pady=6)
        lf.pack_propagate(False)

        sb = ttk.Scrollbar(lf)
        self.listbox = tk.Listbox(lf, yscrollcommand=sb.set, font=('', 9), activestyle='none')
        sb.config(command=self.listbox.yview)
        sb.pack(side='right', fill='y')
        self.listbox.pack(fill='both', expand=True)
        self.listbox.bind('<<ListboxSelect>>', lambda _: self._update_preview())
        self.count_lbl = ttk.Label(lf, text="", foreground='gray', font=('', 8))
        self.count_lbl.pack(anchor='w', pady=(3, 0))

        # Right panel
        rf = ttk.Frame(outer)
        rf.pack(side='left', fill='both', expand=True, padx=(0, 6), pady=6)

        self._build_settings(rf)

        self.preview_frame = ttk.LabelFrame(rf, text="미리보기", padding=4)
        self.preview_frame.pack(fill='both', expand=True, pady=(6, 0))

        self.canvas = tk.Canvas(self.preview_frame, bg='#d0d0d0')
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda _: self._update_preview())

    def _build_settings(self, parent):
        sf = ttk.LabelFrame(parent, text="크롭 설정  ·  제거할 영역 비율 (%)", padding=(12, 8))
        sf.pack(fill='x')

        directions = [
            ('top',    '위  ▲'),
            ('bottom', '아래  ▼'),
            ('left',   '왼쪽  ◀'),
            ('right',  '오른쪽  ▶'),
        ]
        for key, label in directions:
            self._add_row(sf, key, label)

    def _add_row(self, parent, key: str, label: str):
        dv = tk.DoubleVar(value=0.0)
        sv = tk.StringVar(value="0.0")
        self.controls[key] = {'dv': dv, 'sv': sv}

        row = ttk.Frame(parent)
        row.pack(fill='x', pady=3)

        ttk.Label(row, text=label, width=11, anchor='e').pack(side='left')
        scale = ttk.Scale(row, from_=0, to=49, variable=dv, orient='horizontal',
                          command=lambda v, k=key: self._scale_moved(k, v))
        scale.pack(side='left', fill='x', expand=True, padx=8)

        entry = ttk.Entry(row, textvariable=sv, width=7, justify='right')
        entry.pack(side='left')
        ttk.Label(row, text="%").pack(side='left', padx=(2, 4))

        sv.trace_add('write', lambda *_: self._entry_typed(key))
        entry.bind('<Return>',   lambda _: self._clamp(key))
        entry.bind('<FocusOut>', lambda _: self._clamp(key))

    # ── Control sync ──────────────────────────────────────────────────────────

    def _scale_moved(self, key: str, v: str):
        if self._updating:
            return
        self._updating = True
        self.controls[key]['sv'].set(f"{float(v):.1f}")
        self._updating = False
        self._update_preview()

    def _entry_typed(self, key: str):
        if self._updating:
            return
        try:
            val = max(0.0, min(49.0, float(self.controls[key]['sv'].get())))
            self._updating = True
            self.controls[key]['dv'].set(val)
            self._updating = False
            self._update_preview()
        except ValueError:
            pass

    def _clamp(self, key: str):
        try:
            val = max(0.0, min(49.0, float(self.controls[key]['sv'].get())))
        except ValueError:
            val = 0.0
        self.controls[key]['sv'].set(f"{val:.1f}")
        self.controls[key]['dv'].set(val)
        self._update_preview()

    # ── Folder open ───────────────────────────────────────────────────────────

    def _open_folder(self):
        folder = filedialog.askdirectory(title="폴더 선택")
        if not folder:
            return
        self.folder_path = folder
        self.path_lbl.config(text=folder, foreground='black')
        self.image_files = get_image_files(folder)

        self.listbox.delete(0, 'end')
        for f in self.image_files:
            self.listbox.insert('end', f)
        if self.image_files:
            self.listbox.selection_set(0)
            self.listbox.activate(0)

        n = len(self.image_files)
        self.count_lbl.config(text=f"총 {n}개 파일")
        self.status_lbl.config(text=f"총 {n}개")
        self._update_preview()

    # ── Preview ───────────────────────────────────────────────────────────────

    def _vals(self) -> dict[str, float]:
        return {k: v['dv'].get() for k, v in self.controls.items()}

    def _display_image(self, img: Image.Image):
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        scale = min(cw / img.width, ch / img.height)
        nw = max(1, int(img.width * scale))
        nh = max(1, int(img.height * scale))
        img = img.resize((nw, nh), Image.LANCZOS)
        self.preview_photo = ImageTk.PhotoImage(img)
        self.canvas.delete('all')
        self.canvas.create_image(cw // 2, ch // 2, anchor='center', image=self.preview_photo)

    def _selected_index(self) -> int:
        sel = self.listbox.curselection()
        return sel[0] if sel else 0

    def _update_preview(self):
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        self.canvas.delete('all')

        if not self.image_files:
            self.preview_frame.config(text="미리보기")
            self.canvas.create_text(cw // 2, ch // 2, fill='#888', font=('', 11),
                                    text="폴더를 선택하면 미리보기가 표시됩니다.")
            return

        idx = self._selected_index()
        name = self.image_files[idx]
        self.preview_frame.config(text=f"미리보기 - {name}")
        v = self._vals()
        path = os.path.join(self.folder_path, name)
        try:
            img = crop_image(path, v['top'], v['bottom'], v['left'], v['right'])
        except Exception:
            self.canvas.create_text(cw // 2, ch // 2, fill='#cc0000', font=('', 10),
                                    text="크롭 영역이 유효하지 않습니다.\n비율 합계를 줄여주세요.")
            return

        self._display_image(img)

    # ── Crop execution ────────────────────────────────────────────────────────

    def _run(self):
        if not self.folder_path or not self.image_files:
            messagebox.showwarning("경고", "먼저 폴더를 선택해주세요.")
            return

        v = self._vals()
        self.run_btn.config(state='disabled')
        self.pbar['value'] = 0

        def worker():
            def cb(done, total, cropped_img):
                pct = done / total * 100
                img_copy = cropped_img.copy()
                self.root.after(0, lambda: self.pbar.config(value=pct))
                self.root.after(0, lambda: self.status_lbl.config(text=f"{done} / {total}"))
                self.root.after(0, self._display_image, img_copy)

            try:
                crop_dir = process_folder(
                    self.folder_path, v['top'], v['bottom'], v['left'], v['right'], cb)
                self.root.after(0, self._finished, crop_dir)
            except Exception as exc:
                err = str(exc)
                self.root.after(0, lambda: messagebox.showerror("오류", err))
                self.root.after(0, lambda: self.run_btn.config(state='normal'))

        threading.Thread(target=worker, daemon=True).start()

    def _finished(self, crop_dir: str):
        self.run_btn.config(state='normal')
        self.pbar['value'] = 100
        n = len(self.image_files)
        messagebox.showinfo("완료",
            f"크롭 완료!\n{n}개 파일을 저장했습니다.\n\n저장 위치:\n{crop_dir}")
        self._update_preview()
        _open_dir(crop_dir)


def _open_dir(path: str):
    if sys.platform == 'win32':
        os.startfile(path)
    elif sys.platform == 'darwin':
        subprocess.run(['open', path])
    else:
        subprocess.run(['xdg-open', path])
