from flask import Flask, render_template, request, jsonify, session
from flask_session import Session
import matplotlib.pyplot as plt
import os
import uuid
import copy
from collections import deque

app = Flask(__name__)
app.secret_key = "roundrobin-secret"
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Folder to save generated gantt images
PLOT_FOLDER = "static/plots"
os.makedirs(PLOT_FOLDER, exist_ok=True)


# -------------------------
# Authoritative Round Robin (robust)
# returns (proc_list_sorted_by_arrival, ct_list, tat_list, wt_list, rt_list, gantt_list)
# processes: list of tuples (pid, arrival, burst)
# -------------------------
def round_robin(processes, quantum):
    n = len(processes)
    if n == 0:
        return [], [], [], [], [], []

    # Sort by arrival
    procs = sorted([(str(p[0]), int(p[1]), int(p[2])) for p in processes], key=lambda x: x[1])
    remaining = {p[0]: p[2] for p in procs}
    completion = {p[0]: None for p in procs}
    first_response = {p[0]: None for p in procs}
    gantt = []
    time = 0

    incoming = deque(procs)  # items (pid, arrival, burst) not yet admitted to ready queue
    ready = deque()

    # move initial arrivals at time 0
    while incoming and incoming[0][1] <= time:
        pid, a, b = incoming.popleft()
        ready.append((pid, a, b))

    # if nothing ready, jump to first arrival
    if not ready and incoming:
        pid, a, b = incoming.popleft()
        if time < a:
            time = a
        ready.append((pid, a, b))
        while incoming and incoming[0][1] <= time:
            ready.append(incoming.popleft())

    # simulate
    while ready:
        pid, a, b = ready.popleft()

        if first_response[pid] is None:
            first_response[pid] = time - a

        run = min(quantum, remaining[pid])
        gantt.append((pid, time, time + run))
        time += run
        remaining[pid] -= run

        # admit arrivals that come during this run
        while incoming and incoming[0][1] <= time:
            ready.append(incoming.popleft())

        if remaining[pid] > 0:
            # put back at end of ready queue
            ready.append((pid, a, b))
        else:
            completion[pid] = time

        # if ready empty but there are incoming processes, jump to next arrival
        if not ready and incoming:
            pid2, a2, b2 = incoming.popleft()
            if time < a2:
                time = a2
            ready.append((pid2, a2, b2))
            while incoming and incoming[0][1] <= time:
                ready.append(incoming.popleft())

    # create output lists in the order of procs (sorted by arrival)
    pids = [p[0] for p in procs]
    ct = [completion[pid] for pid in pids]
    tat = [ct[i] - procs[i][1] for i in range(n)]
    wt = [tat[i] - procs[i][2] for i in range(n)]
    rt = [first_response[pid] for pid in pids]

    return procs, ct, tat, wt, rt, gantt


# -------------------------
# Plot helper (list of dicts or tuples)
# returns: web path like "/static/plots/gantt_<id>.png"
# -------------------------
def plot_gantt_from_list(gantt_list):
    if not gantt_list:
        return ""

    fig, ax = plt.subplots(figsize=(10, 2.5))
    colors = plt.cm.tab20.colors
    y = 0
    for idx, g in enumerate(gantt_list):
        if isinstance(g, dict):
            pid, start, end = g["pid"], g["start"], g["end"]
        else:
            pid, start, end = g  # tuple
        ax.barh(y, end - start, left=start, height=0.6, color=colors[idx % 20], edgecolor="black")
        ax.text((start + end) / 2, y, str(pid), ha="center", va="center", color="white", fontsize=9)
    ax.set_yticks([])
    ax.set_xlabel("Time")
    ax.set_title("Round Robin Gantt Chart")
    ax.grid(axis="x", linestyle="--", alpha=0.3)

    fname = f"gantt_{uuid.uuid4().hex}.png"
    file_path = os.path.join(PLOT_FOLDER, fname)
    plt.tight_layout()
    plt.savefig(file_path, bbox_inches="tight")
    plt.close()
    # return path usable in <img src="...">
    return "/" + os.path.join("static", "plots", fname).replace("\\", "/")


# -------------------------
# Routes
# -------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/start", methods=["POST"])
def start():
    """
    Expect JSON:
      { "processes": [{"pid":"P1","arrival":0,"burst":5}, ...], "quantum": 2 }
    Initializes session state and a server-side history list (for /prev).
    """
    data = request.json or {}
    processes = data.get("processes", [])
    quantum = int(data.get("quantum", 2))

    # Build incoming list and other maps
    incoming = sorted([{"pid": str(p["pid"]), "arrival": int(p["arrival"]), "burst": int(p["burst"])} for p in processes],
                      key=lambda x: x["arrival"])

    state = {
        "time": 0,
        "quantum": int(quantum),
        "incoming": incoming.copy(),   # processes not yet admitted
        "ready_queue": [],             # will contain dicts {"pid","arrival","burst"}
        "remaining": {p["pid"]: p["burst"] for p in incoming},
        "arrival": {p["pid"]: p["arrival"] for p in incoming},
        "burst": {p["pid"]: p["burst"] for p in incoming},
        "gantt": [],                   # list of dicts {"pid","start","end"}
        "context_switches": 0,
        "completed": {},               # pid -> completion time
        "first_response": {},          # pid -> first start time
        "last_pid": None,
        # keep original tuple list for final metric calculations
        "original_processes": [(str(p["pid"]), int(p["arrival"]), int(p["burst"])) for p in processes]
    }

    # admit initial arrivals at time 0
    while state["incoming"] and state["incoming"][0]["arrival"] <= state["time"]:
        state["ready_queue"].append(state["incoming"].pop(0))

    # Save state and history
    session["state"] = state
    session["history"] = []  # we will push pre-step states here (deep copies)

    return jsonify({"status": "started"})


@app.route("/step", methods=["POST"])
def step():
    """
    Execute one quantum (or the remaining portion) for the next ready process.
    Before executing, we store a deep-copy of current state in session['history'] so /prev is possible.
    Returns:
      executed: {pid,start,end}   (the slice just executed)
      context_switches
      plot: <path to gradual gantt image>
      done: bool
      metrics: {} (if done)
    """
    state = session.get("state", None)
    if not state:
        return jsonify({"error": "No active simulation"}), 400

    # Save pre-step state to history (deep copy) to support /prev
    history = session.get("history", [])
    history.append(copy.deepcopy(state))
    session["history"] = history

    # Admit any arrivals up to current time
    while state["incoming"] and state["incoming"][0]["arrival"] <= state["time"]:
        state["ready_queue"].append(state["incoming"].pop(0))

    # If nothing ready, jump to next arrival (if any)
    if not state["ready_queue"] and state["incoming"]:
        nxt = state["incoming"].pop(0)
        if state["time"] < nxt["arrival"]:
            state["time"] = nxt["arrival"]
        state["ready_queue"].append(nxt)
        while state["incoming"] and state["incoming"][0]["arrival"] <= state["time"]:
            state["ready_queue"].append(state["incoming"].pop(0))

    if not state["ready_queue"]:
        # nothing to execute
        session["state"] = state
        return jsonify({"done": True})

    # Execute one quantum (or remainder) of the first ready process
    proc = state["ready_queue"].pop(0)
    pid = proc["pid"]
    burst_left = state["remaining"].get(pid, 0)

    # context switch counting
    if state["last_pid"] is not None and state["last_pid"] != pid:
        state["context_switches"] += 1
    state["last_pid"] = pid

    # first response
    if pid not in state["first_response"]:
        state["first_response"][pid] = state["time"]

    run_time = min(state["quantum"], burst_left)
    start, end = state["time"], state["time"] + run_time
    state["gantt"].append({"pid": pid, "start": start, "end": end})
    state["time"] = end
    state["remaining"][pid] = burst_left - run_time

    # admit arrivals that appeared during execution
    while state["incoming"] and state["incoming"][0]["arrival"] <= state["time"]:
        state["ready_queue"].append(state["incoming"].pop(0))

    if state["remaining"][pid] > 0:
        # still needs CPU
        state["ready_queue"].append(proc)
    else:
        # completed
        state["completed"][pid] = end

    # create incremental gantt plot
    plot_path = plot_gantt_from_list(state["gantt"])

    # save mutated state
    session["state"] = state

    # done?
    done = (len(state["completed"]) == len(state["remaining"]))

    metrics = {}
    if done and "original_processes" in state:
        # compute authoritative final metrics using the authoritative function
        proc_sorted, ct, tat, wt, rt, final_gantt = round_robin(state["original_processes"], state["quantum"])

        # build maps for all required fields
        at_map = {}
        bt_map = {}
        ct_map = {}
        tat_map = {}
        wt_map = {}
        rt_map = {}

        for i, p in enumerate(proc_sorted):
            pid2 = p[0]
            at_map[pid2] = p[1]
            bt_map[pid2] = p[2]
            ct_map[pid2] = ct[i]
            tat_map[pid2] = tat[i]
            wt_map[pid2] = wt[i]
            rt_map[pid2] = rt[i]

        metrics = {
            "at": at_map,
            "bt": bt_map,
            "ct": ct_map,
            "tat": tat_map,
            "wt": wt_map,
            "rt": rt_map,
            "avg_tat": sum(tat_map.values()) / len(tat_map) if tat_map else 0,
            "avg_wt": sum(wt_map.values()) / len(wt_map) if wt_map else 0,
            "avg_rt": sum(rt_map.values()) / len(rt_map) if rt_map else 0,
            "context_switches": state["context_switches"]
        }
        # generate final Gantt consistent with authoritative run (overwrite incremental plot)
        final_plot = plot_gantt_from_list(final_gantt)
        plot_path = final_plot
        # update current state's gantt to final too
        state["gantt"] = [{"pid": t[0], "start": t[1], "end": t[2]} for t in final_gantt]
        session["state"] = state
        
    # Include Ready Queue snapshot for frontend
    ready_queue = [{"pid": p["pid"]} for p in state["ready_queue"]]


    return jsonify({
    "executed": {"pid": pid, "start": start, "end": end},
    "current_process": pid,   # <-- add this
    "context_switches": state["context_switches"],
    "plot": plot_path,
    "done": done,
    "metrics": metrics,
    "ready_queue": ready_queue
    })




@app.route("/prev", methods=["POST"])
def prev():
    """
    Roll back one step using server-side history.
    Returns the restored gantt image and state info.
    """
    history = session.get("history", [])
    if not history:
        return jsonify({"error": "No previous step available", "has_prev": False}), 400

    prev_state = history.pop()  # last saved pre-step state
    session["history"] = history
    session["state"] = prev_state

    # plot from restored state's gantt
    plot_path = plot_gantt_from_list(prev_state.get("gantt", []))
    done = (len(prev_state.get("completed", {})) == len(prev_state.get("remaining", {}))) if prev_state.get("remaining") else True

    metrics = {}
    if done and "original_processes" in prev_state:
        proc_sorted, ct, tat, wt, rt, final_gantt = round_robin(prev_state["original_processes"], prev_state["quantum"])
        at_map = {}
        bt_map = {}
        ct_map = {}
        tat_map = {}
        wt_map = {}
        rt_map = {}
        for i, p in enumerate(proc_sorted):
            pid2 = p[0]
            at_map[pid2] = p[1]
            bt_map[pid2] = p[2]
            ct_map[pid2] = ct[i]
            tat_map[pid2] = tat[i]
            wt_map[pid2] = wt[i]
            rt_map[pid2] = rt[i]
        metrics = {
            "at": at_map,
            "bt": bt_map,
            "ct": ct_map,
            "tat": tat_map,
            "wt": wt_map,
            "rt": rt_map,
            "avg_tat": sum(tat_map.values()) / len(tat_map) if tat_map else 0,
            "avg_wt": sum(wt_map.values()) / len(wt_map) if wt_map else 0,
            "avg_rt": sum(rt_map.values()) / len(rt_map) if rt_map else 0,
            "context_switches": prev_state.get("context_switches", 0)
        }


    # Include Ready Queue snapshot for frontend
    ready_queue = [{"pid": p["pid"]} for p in prev_state.get("ready_queue", [])]


    return jsonify({
    "plot": plot_path,
    "context_switches": prev_state.get("context_switches", 0),
    "done": done,
    "metrics": metrics,
    "has_prev": len(history) > 0,
    "ready_queue": ready_queue,
    "last_executed_pid": last_executed_pid   # <-- NEW: tells frontend who last executed in restored state
    })


@app.route("/reset", methods=["POST"])
def reset():
    session.pop("state", None)
    session.pop("history", None)
    return jsonify({"status": "reset"})


if __name__ == "__main__":
    app.run(debug=True)
