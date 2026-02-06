Daily OS-Inspired Scheduler

A daily task planner that applies real Operating System CPU scheduling algorithms to human time management. Built with Python.

![Main View](assets/main.png)


The Idea

An OS manages hundreds of processes competing for limited CPU time. Your day is the same problem: dozens of tasks competing for limited hours. This project brings OS scheduling intelligence into a personal planner, letting you pick the algorithm that matches how you actually work.


How It Works

The scheduler treats your day as a 1440-minute timeline (0:00 to 24:00) and runs a multi-phase scheduling pipeline.

First, it computes free time. All blocked windows (sleep, meals, personal blocks) are merged using interval merging, then inverted to produce available time slots. Then fixed tasks like meetings and classes are placed at their exact time. If they conflict with a blocked window, the scheduler raises an error immediately. After that, non-splittable tasks (marked as "one-go") are fitted into the earliest contiguous free slot using an earliest-deadline-first heuristic, and free windows are recalculated after each placement. Finally, the remaining splittable tasks are scheduled using one of six algorithms.


Scheduling Algorithms

FCFS (First Come First Serve)

Tasks execute in the order they were added. No reordering, no preemption. A linear scan through free windows picks the earliest-arrived ready task and allocates time until it finishes or the window ends. Best for people who want a predictable, stable plan and prefer to follow their list top to bottom.

SJF (Shortest Job First)

Same non-preemptive skeleton as FCFS, but the ready queue is sorted by remaining time, then priority, then due time. Shortest tasks finish first, minimizing average waiting time. Best for people motivated by quick progress. Finishing small tasks early builds momentum for the bigger ones.

SRTF (Shortest Remaining Time First)

Preemptive version of SJF. Uses minute-by-minute simulation. At every tick, new arrivals are checked and the ready queue is re-sorted by remaining time. If a newly arrived task is shorter than the currently running one, preemption happens. The resulting micro-segments are merged afterward into contiguous blocks. Best for highly adaptive people who thrive on switching contexts and always finishing whatever is closest to done.

Round Robin

Classic circular queue. Each task gets a fixed time slice (quantum), then rotates to the back. The quantum is configurable and maps directly to the user's attention span. Best for people who get restless on one task for too long. The rotation keeps variety and prevents burnout on any single item.

![Round Robin](assets/rr.png)

Priority Scheduling (Preemptive)

Structurally identical to SRTF but with a different sort key: priority first, then due time, then remaining time. Highest priority task always runs. If a higher priority task arrives mid-execution, it preempts immediately. Best for deadline-driven people who need the most important thing handled first, always.

![Priority Scheduling](assets/urgency_driven.png)

AUTO / MLFQ (Multi-Level Feedback Queue)

The most advanced mode. Implements a 5-level feedback queue inspired by the same architecture used in production operating systems.

There are 5 queue levels with increasing time quanta: 10, 20, 30, 45, and 60 minutes. The initial level for each task is assigned heuristically based on its priority and duration. A high-priority short task starts at level 0, while a low-priority long task starts at level 3. When a task uses its full quantum without finishing, it gets demoted one level, receiving a longer quantum but lower scheduling priority. Within each level, tasks are sorted by remaining time, then priority, then due time.

The classic MLFQ has a starvation problem where long tasks that keep getting demoted might never run if short tasks keep arriving at the top level. This implementation solves it with a deadline-aware urgency boost. Every scheduling cycle, the algorithm scans all levels for tasks approaching their deadline. If the time remaining until a task's due time is less than or equal to the task's remaining work plus a 15-minute buffer, that task is considered urgent. Any urgent task gets pulled to the front of the highest priority queue immediately, regardless of what level it was demoted to. This check also runs mid-quantum, so if a task somewhere becomes urgent while another task is executing, the current time slice breaks early and the scheduler re-evaluates.

This single mechanism solves starvation and ensures deadline adherence at the same time. Best for people who don't fit neatly into one category and want quick wins in the morning, priority handling near deadlines, and fair rotation when energy dips.


Features

The app supports splittable and one-go tasks, so you can mark tasks as breakable across multiple sessions or as must-complete-in-one-stretch. Fixed-window tasks like meetings and classes are locked to exact times with automatic conflict detection. Sleep hours, lunch, dinner, and custom "Do-Not-Touch" blocks are all configurable. The Round Robin quantum is adjustable so you can set it to your actual focus span. Everything is visualized in a Gantt chart timeline that starts from your wake-up time and wraps around midnight. You can switch algorithms and regenerate instantly with Ctrl+G.

![Add Task](assets/Add_Task.png)


Project Structure

The project has two files. scheduler_logic.py contains the scheduling engine with all 6 algorithms, interval math, and the task model. daily_scheduler_ui.py contains the GUI, a dark-themed desktop app with a Gantt chart built using CustomTkinter.


Running

Requires Python 3.10+ and CustomTkinter. Install the dependency with pip install customtkinter, then run python daily_scheduler_ui.py. The app launches with demo tasks pre-loaded. Add your own tasks, configure your constraints, pick an algorithm, and hit Generate.


Algorithm Complexity

FCFS runs in O(T * W) and is non-preemptive. SJF runs in O(T * W * log T) and is also non-preemptive. SRTF, Priority, and MLFQ all run in O(T * 1440) and are preemptive. Round Robin runs in O(T * 1440 / Q) where Q is the quantum size. T is the number of tasks and W is the number of free windows. All of these are trivial for a day planner with under 50 tasks.
