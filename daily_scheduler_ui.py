from __future__ import annotations
import random
import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

from scheduler_logic import (
    Task, DayScheduler, SchedulingError, parse_time_hhmm, fmt_hhmm,
    merge_intervals, MINUTES_IN_DAY
)

DARK_BG = "#0f1114"
DARK_2 = "#11151a"
GRID = "#222831"
TEXT = "#cfd8dc"
SUBTLE = "#9aa4af"
PURPLE = "#8e24aa"
GREEN = "#2e7d32"
BLUE_ACCENT = "#3ea6ff"

ROW_HEIGHT = 54
LEFT_PANE_WIDTH = 420

class TimeEntry(ctk.CTkEntry):
    def __init__(self, master, value=""):
        super().__init__(master, width=80, justify="center")
        self.insert(0, value)
    def get_minutes(self):
        return parse_time_hhmm(self.get())
    def set_minutes(self, m):
        self.delete(0, "end"); self.insert(0, fmt_hhmm(m))

class NumericEntry(ctk.CTkEntry):
    def __init__(self, master, min_v, max_v, var, width=56):
        super().__init__(master, width=width, justify="center", textvariable=var)
        self.min_v, self.max_v = min_v, max_v
        self.bind("<FocusOut>", self._validate)
        self.bind("<Return>", self._validate)
    def _validate(self, _=None):
        try: v = int(self.get())
        except Exception: v = self.min_v
        v = max(self.min_v, min(self.max_v, v))
        self.delete(0, "end"); self.insert(0, str(v))

class DailySchedulerUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title("Daily Scheduler")
        self.geometry("1320x860")
        self.minsize(1120, 720)

        self.tasks: list[Task] = []
        self.personal_blocks: list[tuple[int, int, str]] = []

        self.algorithm_var = tk.StringVar(value="AUTO")
        self.algo_display_var = tk.StringVar(value="AUTO - Best Case")
        self.rr_quantum_var = tk.IntVar(value=15)
        self.lunch_enabled = tk.BooleanVar(value=True)
        self.dinner_enabled = tk.BooleanVar(value=True)
        self.sleep_start_var = tk.IntVar(value=23)
        self.sleep_dur_var = tk.IntVar(value=8)

        self._display_start_min = 0
        self._ALGO_DISPLAY_TO_INTERNAL = {
            "AUTO - Best Case": "AUTO",
            "Predictive & Stable - FCFS": "FCFS",
            "Quick Wins - SJF": "SJF",
            "Adaptability - SRTF": "SRTF",
            "Low Attenstion Span - RR": "RR",
            "Urgency Driven - PRIORITY": "PRIORITY"
        }
        self._ALGO_INTERNAL_TO_DISPLAY = {v: k for k, v in self._ALGO_DISPLAY_TO_INTERNAL.items()}

        if self.algorithm_var.get() in self._ALGO_INTERNAL_TO_DISPLAY:
            self.algo_display_var.set(self._ALGO_INTERNAL_TO_DISPLAY[self.algorithm_var.get()])

        self._build_ui()
        self._seed_demo()
        self.reschedule_and_redraw()
        self.bind_all("<Control-g>", lambda e: self.reschedule_and_redraw())

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(self, width=LEFT_PANE_WIDTH, fg_color=DARK_2, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsw", padx=10, pady=10)
        left.grid_propagate(False)

        right = ctk.CTkFrame(self, fg_color=DARK_2, corner_radius=12)
        right.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        right.grid_rowconfigure(0, weight=0)
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        sched = ctk.CTkFrame(left, fg_color=DARK_BG, corner_radius=10)
        sched.pack(fill="x", padx=10, pady=(10, 6))
        ctk.CTkLabel(sched, text="Scheduling", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=8, pady=(8, 2))

        row = ctk.CTkFrame(sched, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(2, 10))
        for i in range(6): row.grid_columnconfigure(i, weight=(1 if i in (2,5) else 0))
        ctk.CTkLabel(row, text="Algorithm").grid(row=0, column=0, sticky="w")

        display_values = list(self._ALGO_DISPLAY_TO_INTERNAL.keys())
        self.algo_cb = ctk.CTkComboBox(
            row, values=display_values,
            variable=self.algo_display_var, width=190
        )
        self.algo_cb.grid(row=0, column=1, sticky="w", padx=(8, 16))
        def _on_algo_display_change(*_):
            sel_display = self.algo_display_var.get()
            internal = self._ALGO_DISPLAY_TO_INTERNAL.get(sel_display)
            if internal:
                self.algorithm_var.set(internal)

        self.algo_display_var.trace_add("write", _on_algo_display_change)

        ctk.CTkLabel(row, text="Attention Span(min)").grid(row=0, column=3, sticky="e")
        self.rr_entry = NumericEntry(row, 1, 120, self.rr_quantum_var, width=64)
        self.rr_entry.grid(row=0, column=4, sticky="w", padx=(8, 0))

        presets = ctk.CTkFrame(left, fg_color=DARK_BG, corner_radius=10)
        presets.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(presets, text="Presets", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        srow = ctk.CTkFrame(presets, fg_color="transparent"); srow.pack(fill="x", padx=8, pady=(2,2))
        ctk.CTkLabel(srow, text="Sleep start hour").pack(side="left")
        self.sleep_start_slider = ctk.CTkSlider(
            srow, from_=0, to=23, number_of_steps=23, width=160, variable=self.sleep_start_var
        ); self.sleep_start_slider.pack(side="left", padx=(8,6))
        NumericEntry(srow, 0, 23, self.sleep_start_var).pack(side="left")

        srow2 = ctk.CTkFrame(presets, fg_color="transparent"); srow2.pack(fill="x", padx=8, pady=(2,8))
        ctk.CTkLabel(srow2, text="Sleep duration (h)").pack(side="left")
        self.sleep_dur_slider = ctk.CTkSlider(
            srow2, from_=1, to=12, number_of_steps=11, width=160, variable=self.sleep_dur_var
        ); self.sleep_dur_slider.pack(side="left", padx=(8,6))
        NumericEntry(srow2, 1, 12, self.sleep_dur_var).pack(side="left")

        meals = ctk.CTkFrame(left, fg_color=DARK_BG, corner_radius=10)
        meals.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(meals, text="Meals", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        mrow1 = ctk.CTkFrame(meals, fg_color="transparent"); mrow1.pack(fill="x", padx=8, pady=(0,4))
        ctk.CTkCheckBox(mrow1, text="Lunch", variable=self.lunch_enabled).pack(side="left")
        ctk.CTkLabel(mrow1, text="From").pack(side="left", padx=(10,4))
        self.lunch_start = TimeEntry(mrow1, "13:00"); self.lunch_start.pack(side="left")
        ctk.CTkLabel(mrow1, text="to").pack(side="left", padx=(8,4))
        self.lunch_end = TimeEntry(mrow1, "13:45"); self.lunch_end.pack(side="left")

        mrow2 = ctk.CTkFrame(meals, fg_color="transparent"); mrow2.pack(fill="x", padx=8, pady=(0,8))
        ctk.CTkCheckBox(mrow2, text="Dinner", variable=self.dinner_enabled).pack(side="left")
        ctk.CTkLabel(mrow2, text="From").pack(side="left", padx=(10,4))
        self.dinner_start = TimeEntry(mrow2, "20:00"); self.dinner_start.pack(side="left")
        ctk.CTkLabel(mrow2, text="to").pack(side="left", padx=(8,4))
        self.dinner_end = TimeEntry(mrow2, "20:45"); self.dinner_end.pack(side="left")

        pb = ctk.CTkFrame(left, fg_color=DARK_BG, corner_radius=10)
        pb.pack(fill="both", expand=True, padx=10, pady=6)
        ctk.CTkLabel(pb, text="Do-Not-Touch Blocks", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        self.pb_list = tk.Listbox(pb, height=4, bg=DARK_2, fg=TEXT, highlightbackground=GRID,
                                  selectbackground="#1d2630", relief="flat")
        self.pb_list.pack(fill="both", expand=True, padx=8)
        btnrow = ctk.CTkFrame(pb, fg_color="transparent"); btnrow.pack(fill="x", padx=8, pady=8)
        ctk.CTkButton(btnrow, text="Add", command=self._add_block).pack(side="left", expand=True, padx=(0,6))
        ctk.CTkButton(btnrow, text="Remove", command=self._remove_block).pack(side="left", expand=True, padx=6)
        ctk.CTkButton(btnrow, text="Clear", command=self._clear_blocks).pack(side="left", expand=True, padx=(6,0))

        self.toolbar = ctk.CTkFrame(right, fg_color=DARK_BG, corner_radius=10)
        self.toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 0))
        self.toolbar.grid_columnconfigure(1, weight=1)
        self.gen_btn = ctk.CTkButton(self.toolbar, text="Generate Schedule  (Ctrl+G)",
                                     command=self.reschedule_and_redraw)
        self.gen_btn.grid(row=0, column=0, sticky="w", padx=10, pady=8)
        self.status_var = tk.StringVar(value="")
        self.unscheduled_var = tk.StringVar(value="")
        ctk.CTkLabel(self.toolbar, textvariable=self.status_var, text_color=SUBTLE)\
            .grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(self.toolbar, textvariable=self.unscheduled_var, text_color=BLUE_ACCENT)\
            .grid(row=0, column=2, sticky="e", padx=10)

        self.info_btn = ctk.CTkButton(
            self.toolbar, text="i", width=28, height=28,
            fg_color=DARK_2, hover_color="#182029",
            text_color=BLUE_ACCENT, corner_radius=14,
            command=self._open_info
        )
        self.info_btn.grid(row=0, column=3, sticky="e", padx=(0, 10), pady=8)

        canvas_wrap = ctk.CTkFrame(right, fg_color=DARK_BG, corner_radius=10)
        canvas_wrap.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        canvas_wrap.grid_rowconfigure(0, weight=1)
        canvas_wrap.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(canvas_wrap, bg=DARK_BG, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.hbar = ttk.Scrollbar(canvas_wrap, orient="horizontal", command=self.canvas.xview)
        self.hbar.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(xscrollcommand=self.hbar.set)
        self.canvas.bind("<Button-3>", self._canvas_menu)

        tasks = ctk.CTkFrame(left, fg_color=DARK_BG, corner_radius=10)
        tasks.pack(fill="both", expand=True, padx=10, pady=(6, 10))
        ctk.CTkLabel(tasks, text="Tasks", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=8, pady=(8, 4))

        style = ttk.Style()
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("Dark.Treeview",
                        background=DARK_2, fieldbackground=DARK_2, foreground=TEXT,
                        bordercolor=GRID, rowheight=26)
        style.map("Dark.Treeview",
                  background=[("selected", "#1e3a5f")],
                  foreground=[("selected", "#ffffff")])
        style.configure("Dark.Treeview.Heading",
                        background=DARK_BG, foreground=TEXT, bordercolor=GRID, relief="flat")
        style.map("Dark.Treeview.Heading",
                  background=[("active", DARK_BG)])

        cols = ("title","dur","minstart","due","prio","fixed","mode")
        tv_frame = ctk.CTkFrame(tasks, fg_color="transparent")
        tv_frame.pack(fill="both", expand=True, padx=8)
        tv_frame.grid_rowconfigure(0, weight=1)
        tv_frame.grid_columnconfigure(0, weight=1)

        self.task_tv = ttk.Treeview(tv_frame, columns=cols, show="headings", height=8, style="Dark.Treeview")
        for name, width, anchor in [
            ("title", 170, "w"), ("dur", 60, "center"), ("minstart", 72, "center"),
            ("due", 72, "center"), ("prio", 46, "center"), ("fixed", 56, "center"), ("mode", 76, "center")
        ]:
            self.task_tv.heading(name, text=name.capitalize(), anchor="center")
            self.task_tv.column(name, width=width, anchor=anchor)
        self.task_tv.grid(row=0, column=0, sticky="nsew")

        tv_scroll = ttk.Scrollbar(tv_frame, orient="vertical", command=self.task_tv.yview)
        tv_scroll.grid(row=0, column=1, sticky="ns")
        self.task_tv.configure(yscrollcommand=tv_scroll.set)

        tbtnrow = ctk.CTkFrame(tasks, fg_color="transparent"); tbtnrow.pack(fill="x", padx=8, pady=8)
        ctk.CTkButton(tbtnrow, text="Add Task", command=self._open_add_task).pack(side="left", expand=True, padx=(0,6))
        ctk.CTkButton(tbtnrow, text="Edit Selected", command=self._edit_selected_task).pack(side="left", expand=True, padx=6)
        ctk.CTkButton(tbtnrow, text="Delete Selected", command=self._delete_selected_task).pack(side="left", expand=True, padx=(6,0))

    def _add_block(self):
        dlg = BlockDialog(self, "Add Do-Not-Touch Block")
        self.wait_window(dlg)
        if dlg.result:
            s, e, label = dlg.result
            if s is None or e is None or s >= e:
                messagebox.showerror("Invalid Block", "Please enter a valid HH:MM start < end.")
                return
            self.personal_blocks.append((s, e, label or "Personal"))
            self._refresh_blocks()

    def _remove_block(self):
        sel = self.pb_list.curselection()
        if not sel: return
        idx = sel[0]
        if 0 <= idx < len(self.personal_blocks):
            self.personal_blocks.pop(idx)
            self._refresh_blocks()

    def _clear_blocks(self):
        self.personal_blocks.clear()
        self._refresh_blocks()

    def _refresh_blocks(self):
        self.pb_list.delete(0, "end")
        for s, e, lbl in self.personal_blocks:
            self.pb_list.insert("end", f"{lbl}: {fmt_hhmm(s)}–{fmt_hhmm(e)}")

    def _open_add_task(self):
        dlg = TaskDialog(self, "Add Task")
        self.wait_window(dlg)
        t = dlg.result
        if t:
            self.tasks.append(t)
            self._refresh_task_table()

    def _edit_selected_task(self):
        sel = self.task_tv.selection()
        if not sel: return
        tid = int(sel[0])
        task = next((x for x in self.tasks if x.id == tid), None)
        if not task: return
        dlg = TaskDialog(self, "Edit Task", task)
        self.wait_window(dlg)
        t = dlg.result
        if t:
            task.title = t.title
            task.duration_min = t.duration_min
            task.min_start = t.min_start
            task.due_time = t.due_time
            task.priority = t.priority
            task.is_fixed = t.is_fixed
            task.fixed_start = t.fixed_start
            task.fixed_end = t.fixed_end
            task.category = t.category
            task.done = t.done
            task.color = t.color
            task.allow_split = t.allow_split
            task.reset_schedule()
            self._refresh_task_table()

    def _delete_selected_task(self):
        sel = self.task_tv.selection()
        if not sel: return
        tid = int(sel[0])
        self.tasks = [t for t in self.tasks if t.id != tid]
        self._refresh_task_table()
        self.reschedule_and_redraw()

    def _refresh_task_table(self):
        self.task_tv.delete(*self.task_tv.get_children())
        for t in self.tasks:
            mode = "One-go" if not t.allow_split else "Split"
            self.task_tv.insert("", "end", iid=str(t.id), values=(
                t.title, t.duration_min, fmt_hhmm(t.min_start), fmt_hhmm(t.due_time),
                t.priority, "Yes" if t.is_fixed else "No", mode
            ))

    def _compute_blocked(self):
        annotations = []
        ss = int(self.sleep_start_var.get()) % 24
        sd = int(self.sleep_dur_var.get())
        s_start = ss * 60
        s_end = (s_start + sd * 60)
        sleep_blocks = []
        if s_end <= MINUTES_IN_DAY:
            sleep_blocks.append((s_start, s_end))
        else:
            sleep_blocks.append((s_start, MINUTES_IN_DAY))
            sleep_blocks.append((0, s_end - MINUTES_IN_DAY))
        for s, e in sleep_blocks: annotations.append((s, e, "SLEEP"))

        blocks = []
        if self.lunch_enabled.get():
            ls = self.lunch_start.get_minutes(); le = self.lunch_end.get_minutes()
            if ls is not None and le is not None and ls < le:
                blocks.append((ls, le)); annotations.append((ls, le, "LUNCH"))
        if self.dinner_enabled.get():
            ds = self.dinner_start.get_minutes(); de = self.dinner_end.get_minutes()
            if ds is not None and de is not None and ds < de:
                blocks.append((ds, de)); annotations.append((ds, de, "DINNER"))

        for s, e, _ in self.personal_blocks:
            blocks.append((s, e))

        sleep_end_mod = (s_end % MINUTES_IN_DAY)
        self._display_start_min = (sleep_end_mod - 60) % MINUTES_IN_DAY

        return merge_intervals(sleep_blocks + blocks), annotations

    def reschedule_and_redraw(self):
        blocked, annotations = self._compute_blocked()
        algo = self.algorithm_var.get().strip().upper()
        rrq = int(self.rr_quantum_var.get())

        sched = DayScheduler(self.tasks, blocked)
        try:
            mapping = sched.schedule(algorithm=algo, rr_quantum=rrq)
            for t in self.tasks:
                t.segments = mapping.get(t.id, [])
                t.remaining = max(0, t.duration_min - sum((e - s) for s, e in t.segments))
        except SchedulingError as e:
            messagebox.showerror("Scheduling Error", str(e))
            return

        uns = [t for t in self.tasks if not t.done and t.remaining > 0]
        self.unscheduled_var.set(
            f"Unscheduled: {len(uns)} ({', '.join(t.title for t in uns[:3])}{'…' if len(uns)>3 else ''})" if uns else ""
        )

        self._draw_gantt(blocked, annotations)

        total_sched = sum(sum((e - s) for s, e in t.segments) for t in self.tasks)
        total_tasks = len([t for t in self.tasks if not t.done])
        self.status_var.set(f"{algo} • Scheduled {total_sched} minutes across {total_tasks} active task(s)")
        self._refresh_task_table()

    def _project_interval(self, s: int, e: int) -> list[tuple[int, int]]:
        """Project [s,e) minutes-of-day into relative minutes from display_start,
        splitting if it wraps. Returns list of (start_rel, end_rel) within [0,1440)."""
        start = self._display_start_min
        s_rel = (s - start) % MINUTES_IN_DAY
        e_rel = (e - start) % MINUTES_IN_DAY
        if e_rel <= s_rel:
            return [(s_rel, MINUTES_IN_DAY), (0, e_rel)]
        return [(s_rel, e_rel)]

    def _draw_gantt(self, blocked, annotations):
        self.canvas.delete("all")

        view_w = max(self.canvas.winfo_width(), 800)
        base_w = 2400
        cw = max(view_w, base_w)

        active = self.tasks[:]
        nrows = max(1, len(active))

        margin_top = 40
        margin_bottom = 18
        margin_left = 70
        margin_right = 12

        row_height = ROW_HEIGHT
        row_gap = 10
        gantt_h = nrows * (row_height + row_gap) - row_gap
        ch = max(self.canvas.winfo_height(), gantt_h + margin_top + margin_bottom + 28)
        self.canvas.config(scrollregion=(0, 0, cw, ch))

        usable_w = cw - margin_left - margin_right
        gantt_top = margin_top
        gantt_bottom = gantt_top + gantt_h

        def x_of_rel(m_rel):
            return margin_left + (m_rel / MINUTES_IN_DAY) * usable_w

        self.canvas.create_rectangle(0, 0, cw, ch, fill=DARK_BG, outline="")
        for h in range(25):
            m_rel = h * 60
            x = x_of_rel(m_rel)
            self.canvas.create_line(x, margin_top - 26, x, ch - margin_bottom, fill=GRID)
            if h < 24:
                label_min = (self._display_start_min + m_rel) % MINUTES_IN_DAY
                self.canvas.create_text(x + 2, margin_top - 30, text=fmt_hhmm(label_min),
                                        anchor="w", fill=SUBTLE, font=("Segoe UI", 9))

        for idx, t in enumerate(active):
            top = gantt_top + idx * (row_height + row_gap)
            bot = top + row_height
            if idx % 2 == 1:
                self.canvas.create_rectangle(margin_left, top, cw - margin_right, bot, fill=DARK_2, outline="")
            label_txt = t.title if len(t.title) <= 26 else t.title[:24] + "…"
            mode = "●" if not t.allow_split else "≡"
            self.canvas.create_text(margin_left - 10, (top + bot) / 2, text=f"{mode} {label_txt}",
                                    anchor="e", fill=TEXT, font=("Segoe UI", 10, "bold"))

        for s, e in blocked:
            for s_r, e_r in self._project_interval(s, e):
                xs = x_of_rel(s_r); xe = x_of_rel(e_r)
                self.canvas.create_rectangle(xs, gantt_top, xe, gantt_bottom, fill="#151a1f", outline="")

        for s, e, lbl in annotations:
            for s_r, e_r in self._project_interval(s, e):
                if e_r - s_r > 20:
                    xc = (x_of_rel(s_r) + x_of_rel(e_r)) / 2
                    yc = (gantt_top + gantt_bottom) / 2
                    self.canvas.create_text(xc, yc, text=lbl, angle=90, fill=BLUE_ACCENT, font=("Segoe UI", 12, "bold"))

        def task_color(t: Task) -> str:
            if t.done: return GREEN
            if t.is_fixed: return PURPLE
            if t.color: return t.color
            palette = ["#2196f3", "#00bcd4", "#4caf50", "#9c27b0", "#03a9f4", "#e91e63", "#ffc107", "#3f51b5"]
            return palette[(t.id * 9973) % len(palette)]

        for idx, t in enumerate(active):
            top = gantt_top + idx * (row_height + row_gap)
            bot = top + row_height
            for (s, e) in t.segments:
                for s_r, e_r in self._project_interval(s, e):
                    xs = x_of_rel(s_r); xe = x_of_rel(e_r)
                    self.canvas.create_rectangle(xs, top, xe, bot, fill=task_color(t), outline="#0b0d10", width=1)
                    self.canvas.create_text(xs + 8, (top + bot) / 2, anchor="w", fill="white",
                                            text=self._seg_label(t, s, e), font=("Segoe UI", 10, "bold"))
                    if e > (t.due_time or MINUTES_IN_DAY):
                        self.canvas.create_line(xe, top, xe, bot, fill="#ff5252", width=2)

        self.canvas.create_text(margin_left, margin_top - 8,
                                text="≡ split, ● one-go. Shaded = do-not-touch.",
                                anchor="w", fill=BLUE_ACCENT, font=("Segoe UI", 9, "bold"))

    def _seg_label(self, t: Task, s: int, e: int) -> str:
        name = t.title if len(t.title) <= 20 else t.title[:18] + "…"
        return f"{name}  {fmt_hhmm(s)}–{fmt_hhmm(e)}"

    def _canvas_menu(self, event):
        menu = tk.Menu(self, tearoff=0, bg="#1f2429", fg=TEXT, activebackground="#232a31", activeforeground=TEXT, bd=1)
        menu.add_command(label="Generate Schedule", command=self.reschedule_and_redraw)
        menu.post(event.x_root, event.y_root)

    def _open_info(self):
        InfoDialog(self)

    def _seed_demo(self):
        rnd_names = ["Deck", "Report", "Email Sweep", "Rehearsal", "Bugfix", "Reading", "Exercise"]
        for i in range(6):
            title = rnd_names[i % len(rnd_names)]
            dur = random.choice([30, 45, 60, 90, 120])
            minstart = random.choice([8*60, 9*60, 10*60, 11*60])
            due = random.choice([15*60, 16*60, 17*60, 18*60])
            pr = random.choice([2, 3, 3, 4])
            allow_split = random.choice([True, True, False])
            self.tasks.append(Task(
                title=f"{title} {i+1}",
                duration_min=dur,
                min_start=minstart,
                due_time=due,
                priority=pr,
                is_fixed=False,
                allow_split=allow_split
            ))
        self.tasks.append(Task(
            title="Team Standup",
            duration_min=30,
            is_fixed=True,
            fixed_start=parse_time_hhmm("10:30"),
            fixed_end=parse_time_hhmm("11:00"),
            priority=1,
            allow_split=False
        ))
        self._refresh_task_table()

class TaskDialog(ctk.CTkToplevel):
    def __init__(self, master, title, task: Task | None = None):
        super().__init__(master)
        self.title(title); self.transient(master); self.grab_set(); self.resizable(False, False)
        self.result: Task | None = None

        frame = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ctk.CTkLabel(frame, text="Title").grid(row=0, column=0, sticky="w")
        self.title_var = tk.StringVar(value=task.title if task else "")
        ctk.CTkEntry(frame, textvariable=self.title_var, width=280).grid(row=0, column=1, columnspan=3, sticky="ew")

        ctk.CTkLabel(frame, text="Duration (min)").grid(row=1, column=0, sticky="w", pady=(6,0))
        self.dur_var = tk.IntVar(value=task.duration_min if task else 60)
        NumericEntry(frame, 1, 720, self.dur_var).grid(row=1, column=1, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="Earliest Start").grid(row=2, column=0, sticky="w", pady=(6,0))
        self.minstart = TimeEntry(frame, fmt_hhmm(task.min_start) if task else "08:00")
        self.minstart.grid(row=2, column=1, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="Due Time").grid(row=2, column=2, sticky="w", pady=(6,0))
        self.due = TimeEntry(frame, fmt_hhmm(task.due_time) if task else "18:00")
        self.due.grid(row=2, column=3, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="Priority (1=High)").grid(row=3, column=0, sticky="w", pady=(6,0))
        self.prio_var = tk.IntVar(value=task.priority if task else 3)
        NumericEntry(frame, 1, 5, self.prio_var).grid(row=3, column=1, sticky="w", pady=(6,0))

        self.fixed_var = tk.BooleanVar(value=task.is_fixed if task else False)
        ctk.CTkCheckBox(frame, text="Fixed window", variable=self.fixed_var).grid(row=4, column=0, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="Fixed From").grid(row=4, column=1, sticky="e", pady=(6,0))
        self.fx_start = TimeEntry(frame, fmt_hhmm(task.fixed_start) if (task and task.is_fixed) else "")
        self.fx_start.grid(row=4, column=2, sticky="w", pady=(6,0))
        ctk.CTkLabel(frame, text="to").grid(row=4, column=3, sticky="w", pady=(6,0))
        self.fx_end = TimeEntry(frame, fmt_hhmm(task.fixed_end) if (task and task.is_fixed) else "")
        self.fx_end.grid(row=4, column=4, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="Category").grid(row=5, column=0, sticky="w", pady=(6,0))
        self.cat_var = tk.StringVar(value=task.category if task else "General")
        ctk.CTkEntry(frame, textvariable=self.cat_var, width=180).grid(row=5, column=1, sticky="w", pady=(6,0))
        self.done_var = tk.BooleanVar(value=task.done if task else False)
        ctk.CTkCheckBox(frame, text="Mark complete", variable=self.done_var).grid(row=5, column=2, columnspan=2, sticky="w", pady=(6,0))

        self.one_go_var = tk.BooleanVar(value=(not task.allow_split) if task else False)
        ctk.CTkCheckBox(frame, text="Do in one go (non-preemptive)", variable=self.one_go_var).grid(row=6, column=0, columnspan=3, sticky="w", pady=(10,0))

        btns = ctk.CTkFrame(frame, fg_color="transparent"); btns.grid(row=7, column=0, columnspan=5, sticky="e", pady=(12,0))
        ctk.CTkButton(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(8,0))
        ctk.CTkButton(btns, text="Save", command=self._save).pack(side="right")

        for i in range(5): frame.grid_columnconfigure(i, weight=1)

    def _save(self):
        title = self.title_var.get().strip()
        if not title: messagebox.showerror("Required", "Title is required."); return
        try: dur = int(self.dur_var.get())
        except Exception: messagebox.showerror("Invalid", "Duration must be a number."); return
        ms = self.minstart.get_minutes()
        if ms is None: messagebox.showerror("Invalid time", "Enter a valid Earliest Start (HH:MM)."); return
        due = self.due.get_minutes()
        if due is None: messagebox.showerror("Invalid time", "Enter a valid Due Time (HH:MM)."); return
        pr = max(1, min(5, int(self.prio_var.get())))
        fixed = self.fixed_var.get()
        fx_s = self.fx_start.get_minutes(); fx_e = self.fx_end.get_minutes()
        if fixed and (fx_s is None or fx_e is None or fx_s >= fx_e):
            messagebox.showerror("Invalid fixed window", "Enter a valid Fixed From < to (HH:MM)."); return
        allow_split = not self.one_go_var.get()
        self.result = Task(title=title, duration_min=max(1, dur), min_start=ms, due_time=due,
                           priority=pr, is_fixed=fixed, fixed_start=fx_s if fixed else None,
                           fixed_end=fx_e if fixed else None, category=self.cat_var.get().strip() or "General",
                           done=self.done_var.get(), allow_split=allow_split)
        self.destroy()

class BlockDialog(ctk.CTkToplevel):
    def __init__(self, master, title="Add Block"):
        super().__init__(master)
        self.title(title); self.transient(master); self.grab_set(); self.resizable(False, False)
        self.result = None

        frame = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ctk.CTkLabel(frame, text="Label").grid(row=0, column=0, sticky="w")
        self.label_var = tk.StringVar(value="Personal")
        ctk.CTkEntry(frame, textvariable=self.label_var, width=200).grid(row=0, column=1, sticky="ew")

        ctk.CTkLabel(frame, text="From (HH:MM)").grid(row=1, column=0, sticky="w", pady=(6,0))
        self.start = TimeEntry(frame, "07:30"); self.start.grid(row=1, column=1, sticky="w", pady=(6,0))

        ctk.CTkLabel(frame, text="To (HH:MM)").grid(row=2, column=0, sticky="w", pady=(6,0))
        self.end = TimeEntry(frame, "09:00"); self.end.grid(row=2, column=1, sticky="w", pady=(6,0))

        btns = ctk.CTkFrame(frame, fg_color="transparent"); btns.grid(row=3, column=0, columnspan=2, sticky="e", pady=(12,0))
        ctk.CTkButton(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(8,0))
        ctk.CTkButton(btns, text="Add", command=self._add).pack(side="right")

        frame.grid_columnconfigure(1, weight=1)

    def _add(self):
        s = self.start.get_minutes(); e = self.end.get_minutes()
        label = self.label_var.get().strip() or "Personal"
        self.result = (s, e, label); self.destroy()

class InfoDialog(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Info"); self.transient(master); self.grab_set(); self.resizable(True, True)

        frame = ctk.CTkFrame(self, fg_color=DARK_BG, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        ctk.CTkLabel(frame, text="About Scheduling", font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(2,8))

        self.textbox = ctk.CTkTextbox(frame, fg_color=DARK_2, text_color=TEXT, width=560, height=320, wrap="word")
        self.textbox.pack(fill="both", expand=True)
        self.textbox.insert("1.0",
            "About the App\nThis application is designed to transform the way individuals plan and manage their daily routines by applying the proven efficiency of Operating System scheduling algorithms. Just like an OS efficiently manages and allocates CPU time among tasks, this planner brings the same logic to human schedules—considering different working styles, time constraints, and even the psychological tendencies of the user. Since operating systems are masters at ensuring fairness, efficiency, and responsiveness, we decided to bring that intelligence into a personal scheduling tool, helping anyone optimize their day in the most effective way possible.\n\nFeatures\n- Add tasks with customizable names, durations, and details.\n- Mark tasks as one-go tasks (completed in a single stretch) or breakable tasks (can be split across multiple sessions).\n- Define fixed-time tasks (must occur at a specific time, like meetings or classes).\n- Set sleep time and automatically generate schedules around it.\n- Choose from multiple scheduling algorithms to fit your psychology and working style.\n- Visualize your day in a clear Gantt chart timeline.\n- Adjust Round Robin quantum time for better focus control.\n- Merge overlapping intervals intelligently for optimized scheduling.\n- Regenerate and experiment with schedules instantly.\n\nScheduling Modes\n- AUTO – Best Case: Automatically selects the most suitable algorithm based on your psychology and working style. Perfect for those who don’t want to think about which method to use and just want the “best fit” plan.\n\n- Predictive & Stable – FCFS (First Come First Serve): Ideal for those who prefer a natural, queue-based approach. Tasks are handled in the order they are added, ensuring fairness and predictability.\n\n- Quick Wins – SJF (Shortest Job First): Best for people motivated by quick progress. Short tasks are completed first, giving a sense of accomplishment early on.\n\n- Adaptability – SRTF (Shortest Remaining Time First): Suitable for highly flexible individuals who can adapt quickly. Tasks are dynamically interrupted if a shorter one arrives, keeping the flow optimized.\n\n- Low Attention Span – RR (Round Robin): Tailored for those who get bored or distracted easily. Each task is given a fixed slice of time (quantum), rotating through all tasks to maintain variety and engagement.\n\n- Urgency Driven – PRIORITY: Perfect for users who need to focus on high-priority or urgent tasks first. Tasks are executed based on their assigned importance, ensuring deadlines and critical items are never missed."

        )

        self.textbox.configure(state="disabled")

        btns = ctk.CTkFrame(frame, fg_color="transparent")
        btns.pack(fill="x", pady=(10,0))
        ctk.CTkButton(btns, text="Close", command=self.destroy).pack(side="right")

if __name__ == "__main__":
    app = DailySchedulerUI()
    app.mainloop()
