import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .bridge import convert
from .automatic import detect_source, default_output
from . import __version__


def launch():
    root = tk.Tk()
    root.title(f'魔法使之夜 · SaveBridge {__version__}')
    root.geometry('820x500');root.minsize(700, 450)
    panel = ttk.Frame(root, padding=18);panel.pack(fill='both', expand=True)
    panel.columnconfigure(1, weight=1)
    source = tk.StringVar()
    direction = tk.StringVar(value='自动识别原存档')
    output = tk.StringVar(value='自动保存在原存档旁的新文件夹')
    ttk.Label(panel, text='魔法使之夜 存档双向转换', font=('', 16)).grid(row=0, column=0, columnspan=4, sticky='w', pady=(0, 12))
    ttk.Label(panel, text='原存档').grid(row=1, column=0, sticky='w')
    ttk.Entry(panel, textvariable=source).grid(row=1, column=1, sticky='ew', padx=8, pady=7)
    def browse_file():
        p = filedialog.askopenfilename(parent=root, title='选择原存档：UserData.zip、.sud 或 savedata000')
        if p:source.set(p)
    def browse_folder():
        p = filedialog.askdirectory(parent=root, title='选择原存档文件夹')
        if p:source.set(p)
    ttk.Button(panel, text='选择文件', command=browse_file).grid(row=1, column=2, padx=3)
    ttk.Button(panel, text='选择文件夹', command=browse_folder).grid(row=1, column=3)
    ttk.Label(panel, text='转换方向').grid(row=2, column=0, sticky='w')
    ttk.Label(panel, textvariable=direction).grid(row=2, column=1, columnspan=3, sticky='w', padx=8, pady=5)
    ttk.Label(panel, text='结果位置').grid(row=3, column=0, sticky='w')
    ttk.Entry(panel, textvariable=output, state='readonly').grid(row=3, column=1, columnspan=3, sticky='ew', padx=8, pady=5)
    def preview(*_):
        try:
            p, d = detect_source(source.get().strip())
            direction.set('Windows → Switch' if d=='pc-to-switch' else 'Switch → Windows（实验）')
            output.set(str(default_output(p, d)))
        except (OSError, ValueError):
            direction.set('自动识别原存档')
            output.set('自动保存在原存档旁的新文件夹')
    source.trace_add('write', preview)
    hint = ('只需选择原存档，程序会识别方向并生成新的结果文件夹。\n'
            'Windows → Switch 使用默认系统设置；CG、已读等全局数据不跨平台迁移。\n'
            '支持 Switch v0；反向转换的游戏内读档仍待验证。')
    ttk.Label(panel, text=hint, wraplength=750).grid(row=4, column=0, columnspan=4, sticky='w', pady=12)
    log = tk.Text(panel, height=11, wrap='word', state='disabled')
    log.grid(row=6, column=0, columnspan=4, sticky='nsew', pady=10);panel.rowconfigure(6, weight=1)
    messages = queue.Queue()
    busy = False
    def append(s):
        log.configure(state='normal');log.insert('end', s+'\n');log.see('end');log.configure(state='disabled')
    def start():
        nonlocal busy
        if busy:return
        src = source.get().strip()
        if not src:
            messagebox.showerror('尚未选择原存档', '请选择原存档文件或文件夹。');return
        busy = True;button.configure(state='disabled');append('开始转换；源文件只读。')
        def worker():
            try:
                progress = lambda s: messages.put(('log', s))
                report = convert(src, progress=progress)
                messages.put(('done', (report, report['output_directory'])))
            except Exception as e:
                messages.put(('error', str(e)))
        threading.Thread(target=worker, daemon=True).start()
    button = ttk.Button(panel, text='转换并验证', command=start)
    button.grid(row=5, column=0, columnspan=4, sticky='ew')
    def poll():
        nonlocal busy
        while True:
            try:kind, value = messages.get_nowait()
            except queue.Empty:break
            if kind == 'log':append(value)
            else:
                busy = False;button.configure(state='normal')
                if kind == 'done':
                    report, dst = value
                    output.set(dst)
                    append(f'已生成 {report["converted_records"]} 条记录；失败 {len(report["failed"])} 条。\n{dst}')
                    for failure in report['failed']:append(str(failure))
                    messagebox.showinfo('转换完成', f'输出：{dst}\n请查看 conversion_report.json。\n导入前备份，Switch → Windows 需要实际读档验证。')
                else:
                    append('错误：'+value);messagebox.showerror('转换失败', value)
        root.after(100, poll)
    def closing():
        if busy:
            messagebox.showinfo('转换进行中', '请等本次转换完成后再关闭，避免留下不完整输出。')
        else:root.destroy()
    root.protocol('WM_DELETE_WINDOW', closing)
    root.after(100, poll);root.mainloop()
