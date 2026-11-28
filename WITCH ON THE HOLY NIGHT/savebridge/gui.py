from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .bridge import to_switch, to_pc


def launch():
    root = tk.Tk()
    root.title('魔法使之夜 · SaveBridge 0.2')
    root.geometry('820x580');root.minsize(700, 520)
    panel = ttk.Frame(root, padding=18);panel.pack(fill='both', expand=True)
    panel.columnconfigure(1, weight=1)
    direction = tk.StringVar(value='Windows → Switch')
    source = tk.StringVar();base = tk.StringVar();template = tk.StringVar()
    output = tk.StringVar(value=str(Path.home()/'WoH-converted'/datetime.now().strftime('%Y%m%d-%H%M%S')))
    ttk.Label(panel, text='魔法使之夜 存档双向转换', font=('', 16)).grid(row=0, column=0, columnspan=4, sticky='w', pady=(0, 12))
    ttk.Label(panel, text='转换方向').grid(row=1, column=0, sticky='w')
    box = ttk.Combobox(panel, textvariable=direction, state='readonly',
                       values=['Windows → Switch', 'Switch → Windows（实验）'])
    box.grid(row=1, column=1, columnspan=3, sticky='ew', pady=6)

    def file_row(row, label, value, folder=False, optional=False):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky='w')
        ttk.Entry(panel, textvariable=value).grid(row=row, column=1, sticky='ew', padx=8, pady=7)
        def browse():
            p = filedialog.askopenfilename(parent=root, title=label)
            if p:value.set(p)
        ttk.Button(panel, text='选择文件', command=browse).grid(row=row, column=2, padx=3)
        if folder:
            def browse_dir():
                p = filedialog.askdirectory(parent=root, title=label)
                if p:value.set(p)
            ttk.Button(panel, text='选择文件夹', command=browse_dir).grid(row=row, column=3)
    file_row(2, '源存档', source, folder=True)
    file_row(3, 'Switch 基础存档', base)
    file_row(4, 'Windows 参考档（可选）', template, folder=True)
    ttk.Label(panel, text='输出到新目录').grid(row=5, column=0, sticky='w')
    ttk.Entry(panel, textvariable=output).grid(row=5, column=1, columnspan=2, sticky='ew', padx=8, pady=7)
    def browse_output():
        p = filedialog.askdirectory(parent=root, title='选择父目录，将在其中创建新的结果文件夹')
        if p:output.set(str(Path(p)/('WoH-'+datetime.now().strftime('%Y%m%d-%H%M%S'))))
    ttk.Button(panel, text='选择父目录', command=browse_output).grid(row=5, column=3)
    hint = ('Windows → Switch：源可选 UserData.zip、UserData 文件夹或单个 .sud；另选一个 Switch 基础存档。\n'
            'Switch → Windows：源选 savedata000；Windows 参考档可提升同位置状态保留。\n'
            '支持配置：Switch v0。反向转换待游戏验证；全局解锁、历史和复杂特效不会完整迁移。')
    ttk.Label(panel, text=hint, wraplength=750).grid(row=6, column=0, columnspan=4, sticky='w', pady=12)
    log = tk.Text(panel, height=11, wrap='word', state='disabled')
    log.grid(row=8, column=0, columnspan=4, sticky='nsew', pady=10);panel.rowconfigure(8, weight=1)
    messages = queue.Queue()
    busy = False
    def append(s):
        log.configure(state='normal');log.insert('end', s+'\n');log.see('end');log.configure(state='disabled')
    def start():
        nonlocal busy
        if busy:return
        src, dst, b, t = source.get().strip(), output.get().strip(), base.get().strip(), template.get().strip()
        forward = direction.get() == 'Windows → Switch'
        if not src or not dst or (forward and not b):
            messagebox.showerror('信息不完整', '请选择源存档、输出新目录，以及正向转换所需的 Switch 基础存档。');return
        if Path(dst).exists():
            messagebox.showerror('输出目录已存在', '请选择尚不存在的输出目录，避免覆盖现有文件。');return
        busy = True;button.configure(state='disabled');append('开始转换；源文件只读。')
        def worker():
            try:
                progress = lambda s: messages.put(('log', s))
                report = to_switch(src, b, dst, progress=progress) if forward else to_pc(src, dst, template_path=t or None, progress=progress)
                messages.put(('done', (report, dst)))
            except Exception as e:
                messages.put(('error', str(e)))
        threading.Thread(target=worker, daemon=True).start()
    button = ttk.Button(panel, text='转换并验证', command=start)
    button.grid(row=7, column=0, columnspan=4, sticky='ew')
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
