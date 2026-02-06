from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Dict
import itertools

MINUTES_IN_DAY = 24 * 60

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def parse_time_hhmm(s: str) -> Optional[int]:
    try:
        s = (s or "").strip()
        if not s:
            return None
        h, m = s.split(":")
        h = int(h); m = int(m)
        if not (0 <= h <= 23 and 0 <= m <= 59):
            return None
        return h * 60 + m
    except Exception:
        return None

def fmt_hhmm(m: Optional[int]) -> str:
    if m is None:
        return "--:--"
    m = (m % MINUTES_IN_DAY + MINUTES_IN_DAY) % MINUTES_IN_DAY
    return f"{m//60:02d}:{m%60:02d}"

def overlap(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    a0, a1 = a; b0, b1 = b
    return max(0, min(a1, b1) - max(a0, b0))

def merge_intervals(intervals: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    if not intervals:
        return []
    x = sorted([(clamp(s, 0, MINUTES_IN_DAY), clamp(e, 0, MINUTES_IN_DAY)) for s, e in intervals if s < e])
    merged = [x[0]]
    for s, e in x[1:]:
        ls, le = merged[-1]
        if s <= le:
            merged[-1] = (ls, max(le, e))
        else:
            merged.append((s, e))
    return merged

def invert_intervals(blocked: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    blocked = merge_intervals(blocked)
    free = []
    prev = 0
    for s, e in blocked:
        if prev < s:
            free.append((prev, s))
        prev = e
    if prev < MINUTES_IN_DAY:
        free.append((prev, MINUTES_IN_DAY))
    return free

_task_id_counter = itertools.count(1)

@dataclass
class Task:
    title: str
    duration_min: int
    min_start: int = 0
    due_time: int = MINUTES_IN_DAY
    priority: int = 3
    is_fixed: bool = False
    fixed_start: Optional[int] = None
    fixed_end: Optional[int] = None
    category: str = "General"
    done: bool = False
    color: Optional[str] = None
    allow_split: bool = True

    id: int = field(default_factory=lambda: next(_task_id_counter))
    remaining: int = field(init=False)
    segments: List[Tuple[int, int]] = field(default_factory=list)

    def __post_init__(self):
        self.duration_min = int(max(1, self.duration_min))
        self.remaining = self.duration_min
        if self.is_fixed:
            if self.fixed_start is None or self.fixed_end is None or self.fixed_start >= self.fixed_end:
                raise ValueError("Fixed task must have valid fixed_start < fixed_end.")
            self.min_start = min(self.min_start or 0, self.fixed_start)

    def reset_schedule(self):
        self.remaining = self.duration_min
        self.segments.clear()

    @property
    def scheduled_minutes(self) -> int:
        return sum((e - s) for s, e in self.segments)

class SchedulingError(Exception):
    pass

class DayScheduler:
    def __init__(self, tasks: List[Task], blocked: List[Tuple[int, int]]):
        self.tasks = [t for t in tasks if not t.done]
        self.blocked = merge_intervals(blocked)

    def schedule(self, algorithm: str = "AUTO", rr_quantum: int = 15) -> Dict[int, List[Tuple[int, int]]]:
        algo = (algorithm or "AUTO").upper().strip()
        for t in self.tasks:
            t.reset_schedule()

        occupied = list(self.blocked)
        fixed_map = self._place_fixed_tasks(occupied)
        occupied.extend(itertools.chain.from_iterable(fixed_map.values()))
        occupied = merge_intervals(occupied)
        free = invert_intervals(occupied)

        flex = [t for t in self.tasks if not t.is_fixed]
        one_go = [t for t in flex if not t.allow_split]
        split_ok = [t for t in flex if t.allow_split]

        one_go_map, free2 = self._place_one_go_tasks(one_go, free)

        occupied2 = merge_intervals(occupied + list(itertools.chain.from_iterable(one_go_map.values())))
        free3 = invert_intervals(occupied2)

        if not split_ok:
            return {**fixed_map, **one_go_map}

        if algo == "AUTO":
            rest = self._auto_mlfq(split_ok, free3)
        elif algo == "FCFS":
            rest = self._fcfs(split_ok, free3)
        elif algo == "SJF":
            rest = self._sjf_non_preemptive(split_ok, free3)
        elif algo == "SRTF":
            rest = self._srtf(split_ok, free3)
        elif algo == "RR":
            rest = self._round_robin(split_ok, free3, rr_quantum)
        elif algo == "PRIORITY":
            rest = self._priority_preemptive(split_ok, free3)
        else:
            raise SchedulingError(f"Unknown algorithm: {algo}")
        return {**fixed_map, **one_go_map, **rest}

    def _iterate_free(self, free: List[Tuple[int, int]]):
        for s, e in free:
            if e > s:
                yield s, e

    def _place_fixed_tasks(self, occupied: List[Tuple[int, int]]) -> Dict[int, List[Tuple[int, int]]]:
        out: Dict[int, List[Tuple[int, int]]] = {}
        occ = merge_intervals(occupied)
        for t in self.tasks:
            if not t.is_fixed:
                continue
            block = (t.fixed_start, t.fixed_end)
            for b in occ:
                if overlap(block, b) > 0:
                    raise SchedulingError(
                        f"Fixed task '{t.title}' {fmt_hhmm(t.fixed_start)}–{fmt_hhmm(t.fixed_end)} "
                        f"conflicts with blocked window {fmt_hhmm(b[0])}–{fmt_hhmm(b[1])}."
                    )
            t.segments.append(block)
            t.remaining = max(0, t.duration_min - (t.fixed_end - t.fixed_start))
            out[t.id] = [block]
            occ = merge_intervals(occ + [block])
        return out

    def _place_one_go_tasks(self, tasks: List[Task], free: List[Tuple[int, int]]):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        free_windows = free[:]

        def try_fit(task: Task, restrict_to_due=True):
            for (fs, fe) in free_windows:
                start = max(fs, task.min_start)
                end_cap = min(fe, task.due_time) if restrict_to_due else fe
                end = start + task.duration_min
                if end <= end_cap:
                    return (start, end)
            return None

        for t in sorted(tasks, key=lambda x: (x.due_time, x.min_start, x.priority, x.duration_min, x.id)):
            seg = try_fit(t, True) or try_fit(t, False)
            if seg:
                s, e = seg
                t.segments.append(seg)
                t.remaining = 0
                out[t.id].append(seg)
                free_windows = self._subtract(free_windows, seg)

        return out, free_windows

    @staticmethod
    def _subtract(free: List[Tuple[int, int]], seg: Tuple[int, int]):
        s, e = seg
        out = []
        for fs, fe in free:
            if e <= fs or s >= fe:
                out.append((fs, fe))
            else:
                if fs < s: out.append((fs, s))
                if e < fe: out.append((e, fe))
        return merge_intervals(out)

    def _fcfs(self, tasks, free):
        tasks = sorted(tasks, key=lambda t: (t.min_start, t.id))
        return self._pack_non_preemptive(tasks, free, "order")

    def _sjf_non_preemptive(self, tasks, free):
        return self._pack_non_preemptive(tasks, free, "sjf")

    def _pack_non_preemptive(self, tasks, free, pick):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        ready: List[Task] = []
        pending: List[Task] = tasks[:]
        for fs, fe in self._iterate_free(free):
            tcur = fs
            while tcur < fe:
                arrived = [t for t in pending if t.min_start <= tcur]
                for a in arrived:
                    pending.remove(a); ready.append(a)
                ready = [t for t in ready if t.remaining > 0]
                if not ready:
                    if pending:
                        na = min(t.min_start for t in pending)
                        tcur = min(max(tcur+1, na), fe)
                        continue
                    break
                if pick == "sjf":
                    ready.sort(key=lambda t: (t.remaining, t.priority, t.due_time, t.id))
                else:
                    ready.sort(key=lambda t: (t.id,))
                cur = ready[0]
                alloc = min(cur.remaining, fe - tcur)
                if alloc <= 0: break
                seg = (tcur, tcur + alloc)
                out[cur.id].append(seg); cur.segments.append(seg)
                cur.remaining -= alloc; tcur += alloc
                if cur.remaining <= 0:
                    ready.pop(0)
        return out

    def _srtf(self, tasks, free):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        pending, ready = tasks[:], []
        for fs, fe in self._iterate_free(free):
            tcur = fs
            while tcur < fe:
                for t in [x for x in pending if x.min_start <= tcur]:
                    ready.append(t); pending.remove(t)
                ready = [t for t in ready if t.remaining > 0]
                if not ready:
                    fa = [t.min_start for t in pending if t.min_start and t.min_start > tcur]
                    if fa:
                        tcur = min(min(fa), fe); continue
                    break
                ready.sort(key=lambda t: (t.remaining, t.priority, t.due_time, t.id))
                cur = ready[0]
                next_ev = fe
                fa = [t.min_start for t in pending if t.min_start and t.min_start > tcur]
                if fa: next_ev = min(next_ev, min(fa))
                while tcur < fe and tcur < next_ev and cur.remaining > 0:
                    ss = tcur; tcur += 1; cur.remaining -= 1
                    seg = (ss, tcur)
                    out[cur.id].append(seg); cur.segments.append(seg)
                    arrivals = [t for t in list(pending) if t.min_start == tcur]
                    if arrivals:
                        for a in arrivals: ready.append(a); pending.remove(a)
                        ready.sort(key=lambda t: (t.remaining, t.priority, t.due_time, t.id))
                        if ready[0] is not cur: break
        return {k: merge_intervals(v) for k, v in out.items()}

    def _round_robin(self, tasks, free, quantum=15):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        q = max(1, int(quantum))
        pending, ready = tasks[:], []
        for fs, fe in self._iterate_free(free):
            tcur = fs
            while tcur < fe:
                for a in [t for t in pending if t.min_start <= tcur]:
                    ready.append(a); pending.remove(a)
                ready = [t for t in ready if t.remaining > 0]
                if not ready:
                    fa = [t.min_start for t in pending if t.min_start and t.min_start > tcur]
                    if fa: tcur = min(min(fa), fe); continue
                    break
                cur = ready.pop(0)
                slice_len = min(q, cur.remaining, fe - tcur)
                if slice_len <= 0: break
                seg = (tcur, tcur + slice_len)
                out[cur.id].append(seg); cur.segments.append(seg)
                cur.remaining -= slice_len; tcur += slice_len
                if cur.remaining > 0: ready.append(cur)
        return {k: merge_intervals(v) for k, v in out.items()}

    def _priority_preemptive(self, tasks, free):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        pending, ready = tasks[:], []
        key = lambda t: (t.priority, t.due_time, t.remaining, t.id)
        for fs, fe in self._iterate_free(free):
            tcur = fs
            while tcur < fe:
                for a in [t for t in pending if t.min_start <= tcur]:
                    ready.append(a); pending.remove(a)
                ready = [t for t in ready if t.remaining > 0]
                if not ready:
                    fa = [t.min_start for t in pending if t.min_start and t.min_start > tcur]
                    if fa: tcur = min(min(fa), fe); continue
                    break
                ready.sort(key=key)
                cur = ready[0]
                next_ev = fe
                fa = [t.min_start for t in pending if t.min_start and t.min_start > tcur]
                if fa: next_ev = min(next_ev, min(fa))
                while tcur < fe and tcur < next_ev and cur.remaining > 0:
                    ss = tcur; tcur += 1; cur.remaining -= 1
                    seg = (ss, tcur)
                    out[cur.id].append(seg); cur.segments.append(seg)
                    arrivals = [t for t in list(pending) if t.min_start == tcur]
                    if arrivals:
                        for a in arrivals: ready.append(a); pending.remove(a)
                        ready.sort(key=key)
                        if ready[0] is not cur: break
        return {k: merge_intervals(v) for k, v in out.items()}

    def _auto_mlfq(self, tasks, free):
        out: Dict[int, List[Tuple[int, int]]] = {t.id: [] for t in tasks}
        quanta = [10, 20, 30, 45, 60]
        LEVELS = len(quanta)

        def init_lvl(t: Task) -> int:
            lvl = 0
            if t.priority >= 4: lvl += 2
            if t.duration_min >= 90: lvl += 1
            if t.duration_min >= 180: lvl += 1
            return clamp(lvl, 0, LEVELS-1)

        level_q: List[List[Task]] = [[] for _ in range(LEVELS)]
        pending = tasks[:]
        for t in pending: t._level = init_lvl(t)

        def urgent(t: Task, now: int) -> bool:
            due = t.due_time if t.due_time is not None else MINUTES_IN_DAY
            return (due - now) <= (t.remaining + 15)

        for fs, fe in self._iterate_free(free):
            tcur = fs
            for a in [x for x in pending if x.min_start <= tcur]:
                pending.remove(a); level_q[a._level].append(a)

            while tcur < fe:
                for a in [x for x in pending if x.min_start <= tcur]:
                    pending.remove(a); level_q[a._level].append(a)
                if not any(level_q):
                    fa = [x.min_start for x in pending if x.min_start and x.min_start > tcur]
                    if fa: tcur = min(min(fa), fe); continue
                    break

                urgent_list = []
                for lvl in range(LEVELS):
                    keep = []
                    for t in level_q[lvl]:
                        if urgent(t, tcur): urgent_list.append(t)
                        else: keep.append(t)
                    level_q[lvl] = keep
                if urgent_list:
                    urgent_list.sort(key=lambda t: (t.due_time, t.remaining, t.priority, t.id))
                    level_q[0] = urgent_list + level_q[0]

                pick = next((i for i in range(LEVELS) if level_q[i]), LEVELS-1)
                cand = level_q[pick]
                cand.sort(key=lambda t: (t.remaining, t.priority, t.due_time, t.id))
                cur = cand.pop(0)

                q = quanta[pick]
                slice_len = min(q, cur.remaining, fe - tcur)
                ran = 0
                while ran < slice_len and tcur < fe and cur.remaining > 0:
                    ss = tcur; tcur += 1; ran += 1; cur.remaining -= 1
                    seg = (ss, tcur)
                    out[cur.id].append(seg); cur.segments.append(seg)
                    for a in [x for x in list(pending) if x.min_start == tcur]:
                        pending.remove(a); level_q[a._level].append(a)
                    if any(urgent(t, tcur) for L in level_q for t in L):
                        break
                if cur.remaining > 0:
                    if pick < LEVELS-1: cur._level = pick + 1
                    level_q[cur._level].append(cur)
        return {k: merge_intervals(v) for k, v in out.items()}
