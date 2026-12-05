import tkinter as tk
from tkinter import ttk, messagebox
import threading, queue, time, re
import requests

DEFAULT_PROXY = "https://nao-proxy.onrender.com"
DEFAULT_TOKEN = "eQCq7LszQVwEbJgBJV3AEbncZZ-kq-CWjsfoK3fsm-k"

QUESTIONS = [
    {
        "question": "What is the largest US state by land area?",
        "answers": ["Texas", "California", "Alaska", "Montana"],
        "correct": 2,
    },
    {
        "question": 'Which US state is known as the "Sunshine State"?',
        "answers": ["California", "Florida", "Hawaii", "Arizona"],
        "correct": 1,
    },
    {
        "question": "Which US state was the first to ratify the US Constitution?",
        "answers": ["Virginia", "Delaware", "Pennsylvania", "Massachusetts"],
        "correct": 1,
    },
    {
        "question": "How many US states share a land border with Canada?",
        "answers": ["12", "13", "14", "15"],
        "correct": 1,
    },
    {
        "question": "What is the smallest US state by land area?",
        "answers": ["Rhode Island", "Delaware", "Connecticut", "Hawaii"],
        "correct": 0,
    },
    {
        "question": "Which US state is home to the Grand Canyon?",
        "answers": ["Nevada", "Utah", "Arizona", "New Mexico"],
        "correct": 2,
    },
    {
        "question": "What is the capital of New York?",
        "answers": ["New York City", "Albany", "Buffalo", "Syracuse"],
        "correct": 1,
    },
    {
        "question": "Which US state borders only one other US state?",
        "answers": ["Maine", "Rhode Island", "Delaware", "Vermont"],
        "correct": 0,
    },
    {
        "question": "Mount Rushmore is located in which US state?",
        "answers": ["Wyoming", "Montana", "South Dakota", "North Dakota"],
        "correct": 2,
    },
    {
        "question": "Which US state has the largest population?",
        "answers": ["Texas", "Florida", "New York", "California"],
        "correct": 3,
    },
    {
        "question": "Which US state is the only one that commercially produces coffee?",
        "answers": ["Hawaii", "Florida", "Louisiana", "Texas"],
        "correct": 0,
    },
    {
        "question": 'Which US state is nicknamed the "Lone Star State"?',
        "answers": ["Oklahoma", "Arizona", "Texas", "New Mexico"],
        "correct": 2,
    },
    {
        "question": "New Orleans is located in which US state?",
        "answers": ["Alabama", "Mississippi", "Louisiana", "Arkansas"],
        "correct": 2,
    },
    {
        "question": "Which US state has the longest coastline?",
        "answers": ["California", "Florida", "Maine", "Alaska"],
        "correct": 3,
    },
    {
        "question": "What is the capital of California?",
        "answers": ["Los Angeles", "San Francisco", "Sacramento", "San Diego"],
        "correct": 2,
    },
    {
        "question": "Which US state was the last to join the Union?",
        "answers": ["Alaska", "Hawaii", "New Mexico", "Arizona"],
        "correct": 1,
    },
    {
        "question": "The Statue of Liberty is located in which state?",
        "answers": ["New Jersey", "New York", "Connecticut", "Pennsylvania"],
        "correct": 1,
    },
    {
        "question": 'Which US state is known as the "Peach State"?',
        "answers": ["South Carolina", "Alabama", "Georgia", "Tennessee"],
        "correct": 2,
    },
    {
        "question": "What is the largest city in Illinois?",
        "answers": ["Springfield", "Chicago", "Peoria", "Rockford"],
        "correct": 1,
    },
    {
        "question": "Which US state contains the majority of Yellowstone National Park?",
        "answers": ["Wyoming", "Montana", "Idaho", "Colorado"],
        "correct": 0,
    },
    {
        "question": "What is the capital of Texas?",
        "answers": ["Austin", "Houston", "Dallas", "San Antonio"],
        "correct": 0,
    },
    {
        "question": "Abraham Lincoln was born in which US state?",
        "answers": ["Illinois", "Indiana", "Kentucky", "Ohio"],
        "correct": 2,
    },
    {
        "question": "Which US state has the most active volcanoes?",
        "answers": ["California", "Washington", "Alaska", "Hawaii"],
        "correct": 2,
    },
    {
        "question": "Which US state is famously shaped like a mitten?",
        "answers": ["Ohio", "Wisconsin", "Minnesota", "Michigan"],
        "correct": 3,
    },
    {
        "question": "Which US state is home to Silicon Valley?",
        "answers": ["Washington", "Texas", "California", "Massachusetts"],
        "correct": 2,
    },
]

# Deliberate-wrong-answer demos: question_index -> answer_index NAO will claim.
WRONG_ANSWERS = {
    9: 2,    # Q10: correct is California; NAO says New York
    19: 1,   # Q20: correct is Wyoming;    NAO says Montana
}

# Timing for the auto-select / auto-confirm sequence that follows "My Turn"
AUTO_ACTION_DELAY_MS = 400
SPEECH_MIN_MS        = 2500

# Auto-trigger timing
AUTO_READ_DELAY_MS   = 500     # delay between quiz change and NAO reading
AUTO_TURN_BUFFER_MS  = 200     # extra gap after estimated question speech

gui_state = {"screen": "start", "current_question": 0,
             "selected_index": -1, "confirmed": False}

status_queue = queue.Queue()
stop_event = threading.Event()
poller_started = False
proxy_url = ""
auth_token = ""
connected = False

# Auto-trigger state
auto_mode = None                                   # tk.BooleanVar, set after root
last_seen = {"screen": None, "question": None}
pending_after_ids = []                             # auto_sequence timers
my_turn_after_ids = []                             # my_turn's timers


# ---------------- networking ----------------

def _headers():
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


def _phonetics(text):
    return re.sub(r'\bUS\b', 'you es', text)


def estimate_speech_ms(text):
    words = len(text.split())
    return max(SPEECH_MIN_MS, int(words / 2.5 * 1000) + 500)


def send_command(action, payload=None, target="nao"):
    if not connected:
        messagebox.showerror("Not connected", "Connect to the proxy first.")
        return
    try:
        r = requests.post(
            f"{proxy_url}/api/command",
            headers=_headers(),
            json={"action": action, "payload": payload or {}, "target": target},
            timeout=5,
        )
        r.raise_for_status()
    except Exception as e:
        print(f"[ui] send failed: {e}")
        messagebox.showerror("Send error", str(e))


def test_connection():
    global proxy_url, auth_token, connected, poller_started
    proxy_url  = proxy_entry.get().strip().rstrip("/")
    auth_token = token_entry.get().strip()
    if not proxy_url or not auth_token:
        messagebox.showerror("Error", "Proxy URL and token required.")
        return

    status_label.config(text="Connecting...", foreground="orange")
    root.update()

    try:
        r = requests.get(f"{proxy_url}/api/status", headers=_headers(), timeout=5)
        r.raise_for_status()
        connected = True
        if not poller_started:
            poller_started = True
            threading.Thread(target=status_poller, daemon=True).start()
        status_label.config(text="Connected", foreground="green")
        set_actions_enabled(True)
    except Exception as e:
        connected = False
        status_label.config(text=f"Failed: {e}", foreground="red")
        set_actions_enabled(False)


def status_poller():
    while not stop_event.is_set():
        try:
            r = requests.get(f"{proxy_url}/api/status", headers=_headers(), timeout=3)
            if r.ok:
                status_queue.put(("ok", r.json()))
            else:
                status_queue.put(("err", f"HTTP {r.status_code}"))
        except Exception as e:
            status_queue.put(("err", str(e)))
        time.sleep(0.2)


def drain_queue():
    global connected
    try:
        while True:
            kind, payload = status_queue.get_nowait()
            if kind == "ok":
                connected = True
                d = payload
                n_quiz   = d.get("quiz_clients", 0)
                n_bridge = d.get("bridge_clients", 0)
                n_cmds   = d.get("command_count", 0)
                status_label.config(
                    text=f"Connected | quiz={n_quiz} bridge={n_bridge} cmds={n_cmds}",
                    foreground="green" if (n_quiz and n_bridge) else "orange",
                )
                if n_quiz > 0:
                    qs = d.get("quiz_state", {})
                    render_quiz_from_state(qs)
                    detect_and_trigger(qs)
                else:
                    render_quiz_disconnected()
            else:
                connected = False
                status_label.config(text=f"Proxy error: {payload}", foreground="red")
                set_actions_enabled(False)
                render_quiz_disconnected()
    except queue.Empty:
        pass
    root.after(100, drain_queue)


def set_actions_enabled(enabled):
    state = "normal" if enabled else "disabled"
    for w in action_widgets:
        try: w.configure(state=state)
        except tk.TclError: pass
    if not enabled:
        for btn in answer_buttons:
            btn.config(state="disabled")
        confirm_btn.config(state="disabled")
        next_btn.config(state="disabled")


def on_close():
    stop_event.set()
    root.destroy()


# ---------------- NAO action wrappers ----------------

def say(text):
    send_command("say", {"text": _phonetics(text)})

def say_dynamic():
    t = dyn_entry.get().strip()
    if t:
        say(t)
        dyn_entry.delete(0, tk.END)

def nod():             send_command("nod")
def shake_head():      send_command("shake_head")
def wave():            send_command("wave")
def shrug():           send_command("shrug")
def laugh():           send_command("laugh")

def laugh_voice():
    say("Ha ha ha!")

def led_green():       send_command("led", {"color": "00FF00"})
def led_off():         send_command("led_off")
def posture_cmd(name): send_command("posture", {"name": name})


# ---------------- Speech constants & composite actions ----------------

INTRO_TEXT      = ("We will be doing a trivia quiz together. "
                   "We will take turns answering each question. Are you ready? Press the start button when you are ready.")
CONCLUSION_TEXT = "Thank you for doing the trivia quiz with me, I had a lot of fun!"
HUMOROUS_TEXT_1 = ("Oops! I made a mistake on that question... "
                   "Looks like I just upgraded my error rate to expert level!")
HUMOROUS_TEXT_2 = "Error 404: Competence not found. Rebooting my dignity now."
NEUTRAL_TEXT    = ("I apologize for the mistake in that trivia question. "
                   "Shall we continue with the game?")
YOUR_TURN_TEXT  = "It's your turn! What do you think the answer is?"
GOOD_JOB_TEXT = "Good job on that one!"
ITS_OKAY = "It's okay!"


def greeting():
    wave()
    say("Hello! My name is Nao.")


def say_intro():      say(INTRO_TEXT)
def say_conclusion(): say(CONCLUSION_TEXT)


def say_humorous_1():
    shake_head()
    say(HUMOROUS_TEXT_1)


def say_humorous_2():
    shake_head()
    say(HUMOROUS_TEXT_2)


def say_neutral():
    shake_head()
    say(NEUTRAL_TEXT)


# ---------------- quiz handlers ----------------

def on_select_answer(i):
    if not connected:
        return
    if gui_state["screen"] != "quiz" or gui_state["confirmed"]:
        return
    send_command("highlight_answer", {"index": i}, target="quiz")


def on_confirm():
    if not connected:
        return
    send_command("advance_question", target="quiz")


def on_next():
    if not connected:
        return
    if gui_state["screen"] == "quiz" and gui_state["confirmed"]:
        send_command("advance_question", target="quiz")


# ---------------- quiz rendering ----------------

def _clear_answers():
    for btn in answer_buttons:
        btn.config(text="", state="disabled", bg="white", fg="black")


def render_quiz_disconnected(msg="Quiz disconnected"):
    progress_label.config(text=msg)
    question_label.config(text="Open the quiz page in a browser to reconnect.")
    _clear_answers()
    confirm_btn.config(state="disabled", text="Confirm")
    next_btn.config(state="disabled", text="Next Question")
    gui_state.update(screen="start", current_question=0,
                     selected_index=-1, confirmed=False)


def render_quiz_start():
    progress_label.config(text="Waiting for quiz to start")
    question_label.config(text="Press Start on the quiz website to begin.")
    _clear_answers()
    confirm_btn.config(state="normal", text="Start Quiz")
    next_btn.config(state="disabled", text="Next Question")
    gui_state.update(screen="start", current_question=0,
                     selected_index=-1, confirmed=False)


def render_quiz_question(cq, si, confirmed):
    if not (0 <= cq < len(QUESTIONS)):
        return
    q = QUESTIONS[cq]
    gui_state.update(screen="quiz", current_question=cq,
                     selected_index=si, confirmed=confirmed)

    progress_label.config(text=f"Question {cq + 1} of {len(QUESTIONS)}")
    question_label.config(text=q["question"])

    for i, btn in enumerate(answer_buttons):
        text = q["answers"][i] if i < len(q["answers"]) else ""
        prefix = "* " if i == q["correct"] else "  "
        btn.config(text=prefix + text)
        if confirmed:
            if i == q["correct"]:
                btn.config(bg="#b6f4b6", fg="black",
                           disabledforeground="black", state="disabled")
            elif i == si:
                btn.config(bg="#ffb6b6", fg="black",
                           disabledforeground="black", state="disabled")
            else:
                btn.config(bg="white", fg="black",
                           disabledforeground="black", state="disabled")
        else:
            btn.config(state="normal", fg="black",
                       bg="#fff3b0" if i == si else "white")

    if confirmed:
        confirm_btn.config(state="disabled", text="Confirm")
        next_btn.config(state="normal",
                        text="See Results" if cq == len(QUESTIONS) - 1
                        else "Next Question")
    else:
        confirm_btn.config(state="normal" if si >= 0 else "disabled",
                           text="Confirm")
        next_btn.config(state="disabled", text="Next Question")


def render_quiz_results(score):
    progress_label.config(text="Quiz complete")
    question_label.config(text=f"Final score: {score}")
    _clear_answers()
    confirm_btn.config(state="disabled", text="Confirm")
    next_btn.config(state="disabled", text="Next Question")
    gui_state.update(screen="results", selected_index=-1, confirmed=True)


def render_quiz_from_state(qs):
    if not isinstance(qs, dict) or not qs:
        render_quiz_disconnected("Waiting for quiz state...")
        return
    screen = qs.get("screen", "start")
    if screen == "start":
        render_quiz_start()
    elif screen == "quiz":
        render_quiz_question(
            qs.get("currentQuestion", 0),
            qs.get("selectedIndex", -1),
            qs.get("confirmed", False),
        )
    elif screen == "results":
        render_quiz_results(qs.get("score", 0))
    else:
        render_quiz_disconnected(f"Unknown screen: {screen}")


# ---------------- auto-trigger ----------------

def cancel_all_auto():
    for aid in pending_after_ids + my_turn_after_ids:
        try:
            root.after_cancel(aid)
        except Exception:
            pass
    pending_after_ids.clear()
    my_turn_after_ids.clear()


def _schedule(delay_ms, callback):
    aid = root.after(delay_ms, callback)
    pending_after_ids.append(aid)
    return aid


def auto_sequence(q_index):
    """Read question + run your_turn/my_turn based on 0-based parity."""
    cancel_all_auto()

    question_text = QUESTIONS[q_index]["question"]
    speech_ms = estimate_speech_ms(question_text)
    is_human_question = (q_index % 2 == 0)   # Q1, Q3, Q5 → 0-based even

    def read_question():
        ask_question(q_index)

    def do_turn():
        if current_question_index != q_index:
            return  # operator manually switched questions mid-sequence
        if is_human_question:
            your_turn()
        else:
            my_turn()

    _schedule(AUTO_READ_DELAY_MS, read_question)
    _schedule(AUTO_READ_DELAY_MS + speech_ms + AUTO_TURN_BUFFER_MS, do_turn)


def detect_and_trigger(qs):
    """Fire auto_sequence on real quiz state changes only."""
    if not auto_mode or not auto_mode.get():
        return
    if not isinstance(qs, dict) or not qs:
        return

    screen = qs.get("screen", "start")
    cq = qs.get("currentQuestion", 0)
    prev_screen = last_seen["screen"]
    prev_cq     = last_seen["question"]

    last_seen["screen"] = screen
    last_seen["question"] = cq

    if prev_screen is None:
        return  # first poll — no trigger on connect
    if screen != "quiz":
        return

    trigger = False
    if prev_screen != "quiz":
        trigger = True                       # just entered quiz screen
    elif prev_cq != cq:
        trigger = True                       # advanced to new question

    if trigger:
        auto_sequence(cq)


# ---------------- GUI layout ----------------

root = tk.Tk()
root.title("NAO WoZ Controller (proxy mode)")
root.protocol("WM_DELETE_WINDOW", on_close)

auto_mode = tk.BooleanVar(value=True)

def on_auto_toggle(*_):
    if not auto_mode.get():
        cancel_all_auto()

auto_mode.trace_add("write", on_auto_toggle)

# Proxy connection
conn = ttk.LabelFrame(root, text="Proxy Connection", padding=10)
conn.grid(row=0, column=0, padx=10, pady=5, sticky="ew")

ttk.Label(conn, text="Proxy URL:").grid(row=0, column=0, sticky="e", padx=4)
proxy_entry = ttk.Entry(conn, width=42)
proxy_entry.insert(0, DEFAULT_PROXY)
proxy_entry.grid(row=0, column=1, columnspan=3, sticky="ew", padx=4)

ttk.Label(conn, text="Token:").grid(row=1, column=0, sticky="e", padx=4)
token_entry = ttk.Entry(conn, width=42, show="*")
token_entry.insert(0, DEFAULT_TOKEN)
token_entry.grid(row=1, column=1, columnspan=2, sticky="ew", padx=4)
ttk.Button(conn, text="Connect", command=test_connection).grid(row=1, column=3, padx=4)

status_label = ttk.Label(conn, text="Not connected", foreground="red")
status_label.grid(row=2, column=0, columnspan=4, sticky="w", padx=4, pady=(6, 0))


# ---------------- Pre-scripted speech ----------------

sf = ttk.LabelFrame(root, text="Pre-scripted Utterances", padding=10)
sf.grid(row=1, column=0, padx=10, pady=5, sticky="ew")

prescripts = [
    ("Greeting", greeting),
    ("Intro to Exercise", say_intro),
    ("Conclusion", say_conclusion),
    ("Humorous mistake 1", say_humorous_1),
    ("Humorous mistake 2", say_humorous_2),
    ("Neutral Mistake", say_neutral),
]

for i, (label, cmd) in enumerate(prescripts):
    ttk.Button(sf, text=label, command=cmd).grid(
        row=0, column=i, padx=5, pady=3, sticky="ew")


# ---------------- Trivia Question Scripts ----------------

qf_scripts = ttk.LabelFrame(root, text="Trivia Question Scripts", padding=10)
qf_scripts.grid(row=2, column=0, padx=10, pady=5, sticky="ew")

current_question_index = None


def ask_question(index):
    global current_question_index
    current_question_index = index
    say(QUESTIONS[index]["question"])


def your_turn():
    shrug()
    say(YOUR_TURN_TEXT)

def good_job():
    shrug()
    say(GOOD_JOB_TEXT)

def its_okay():
    shrug()
    say(ITS_OKAY)


def my_turn():
    if current_question_index is None:
        say("Let's select a question first!")
        return

    idx = current_question_index
    question_data = QUESTIONS[idx]

    if idx in WRONG_ANSWERS:
        answer_index = WRONG_ANSWERS[idx]
    else:
        answer_index = question_data["correct"]
    answer_text = question_data["answers"][answer_index]

    spoken_line = f"It's my turn! I think the answer is {answer_text}."
    say(spoken_line)
    nod()

    def do_select():
        if current_question_index != idx:
            return
        send_command("highlight_answer", {"index": answer_index}, target="quiz")
        aid = root.after(AUTO_ACTION_DELAY_MS, do_confirm)
        my_turn_after_ids.append(aid)

    def do_confirm():
        if current_question_index != idx:
            return
        send_command("advance_question", target="quiz")

    aid = root.after(estimate_speech_ms(spoken_line), do_select)
    my_turn_after_ids.append(aid)


turn_frame = ttk.Frame(qf_scripts)
turn_frame.grid(row=0, column=0, columnspan=3, pady=5)

ttk.Button(turn_frame, text="Your Turn", command=your_turn).grid(
    row=0, column=0, padx=5)
ttk.Button(turn_frame, text="My Turn", command=my_turn).grid(
    row=0, column=1, padx=5)
ttk.Button(turn_frame, text="Good Job", command=good_job).grid(
    row=0, column=2, padx=5)
ttk.Button(turn_frame, text="Its Okay", command=its_okay).grid(
    row=0, column=3, padx=5)


buttons_frame = ttk.Frame(qf_scripts)
buttons_frame.grid(row=1, column=0, sticky="ew")

for i, question_data in enumerate(QUESTIONS):
    ttk.Button(
        buttons_frame,
        text=f"Question {i + 1}",
        command=lambda index=i: ask_question(index)
    ).grid(row=i // 5, column=i % 5, padx=5, pady=3, sticky="ew")

for col in range(5):
    buttons_frame.columnconfigure(col, weight=1)


# ---------------- Dynamic Speech ----------------

df = ttk.LabelFrame(root, text="Dynamic Speech", padding=10)
df.grid(row=3, column=0, padx=10, pady=5, sticky="ew")

dyn_entry = ttk.Entry(df, width=50)
dyn_entry.grid(row=0, column=0, padx=5, pady=5)
dyn_entry.bind("<Return>", lambda e: say_dynamic())

ttk.Button(df, text="Send", command=say_dynamic).grid(row=0, column=1, padx=5)


# ---------------- Social Reactions ----------------

rf = ttk.LabelFrame(root, text="Social Reactions", padding=10)
rf.grid(row=4, column=0, padx=10, pady=5, sticky="ew")
reactions = [
    ("Nod", nod),
    ("Shake Head", shake_head),
    ("Wave", wave),
    ("Shrug", shrug),
    ("Laugh", laugh),
    ("Laugh (Voice)", laugh_voice),
    ("LED Green", led_green),
    ("LED Off", led_off),
    ("Stand", lambda: posture_cmd("Stand")),
    ("Sit", lambda: posture_cmd("Sit")),
    ("Crouch", lambda: posture_cmd("Crouch")),
]
for i, (label, cmd) in enumerate(reactions):
    ttk.Button(rf, text=label, command=cmd).grid(
        row=i // 4, column=i % 4, padx=5, pady=3, sticky="ew")


# ---------------- Quiz Control (dynamic) ----------------

qf = ttk.LabelFrame(root, text="Quiz Control", padding=10)
qf.grid(row=5, column=0, padx=10, pady=5, sticky="ew")

progress_label = ttk.Label(qf, text="Not connected", foreground="#666",
                           font=("TkDefaultFont", 9, "italic"))
progress_label.grid(row=0, column=0, columnspan=4, sticky="w")

question_label = tk.Label(qf, text="", wraplength=520, justify="left",
                          font=("TkDefaultFont", 11, "bold"), anchor="w")
question_label.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(4, 8))

answer_buttons = []
for i in range(4):
    btn = tk.Button(qf, text="", anchor="w", justify="left",
                    font=("TkFixedFont", 10), relief="raised", bd=1,
                    padx=10, pady=6, bg="white", fg="black",
                    activebackground="#e0e0e0",
                    command=lambda i=i: on_select_answer(i))
    btn.grid(row=2 + i, column=0, columnspan=4, sticky="ew", pady=1)
    answer_buttons.append(btn)

confirm_btn = ttk.Button(qf, text="Confirm", command=on_confirm)
confirm_btn.grid(row=6, column=0, columnspan=2, sticky="ew",
                 padx=(0, 4), pady=(10, 0))
next_btn = ttk.Button(qf, text="Next Question", command=on_next)
next_btn.grid(row=6, column=2, columnspan=2, sticky="ew",
              padx=(4, 0), pady=(10, 0))

ttk.Checkbutton(qf, text="Auto Mode: read question and auto-run Your/My Turn on quiz change",
                variable=auto_mode).grid(
    row=7, column=0, columnspan=4, sticky="w", pady=(10, 0))


# ---------------- Collect action widgets ----------------

action_widgets = []
for frame in (sf, df, rf):
    for child in frame.winfo_children():
        if isinstance(child, (ttk.Button, tk.Button)):
            action_widgets.append(child)
set_actions_enabled(False)

root.after(100, drain_queue)
root.mainloop()
