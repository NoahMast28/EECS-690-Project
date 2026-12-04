# NAO Wizard-of-Oz Demo — Setup Guide

This guide covers the two machines that drive the live demo:

- **PC 1** Lab machine — runs the **bridge** (talks to the NAO robot) and shows the **quiz** in a browser. This is the PC used by the participant.
- **PC 2** WoZ Operator — runs the **Tkinter controller** that sends commands to the robot and the quiz. This is the PC used by the operator.

The cloud proxy at `https://nao-proxy.onrender.com` relays everything between them. It is already deployed — no setup needed for the proxy itself.

---

## Startup order

1. Wake the proxy.
2. Start the bridge on PC 1.
3. Open the quiz on PC 1.
4. Launch and connect the controller on PC 2.
5. Start the quiz.
6. Put NAO into standing mode (so gestures work)

## Step 1 — Wake the proxy (any machine)

Open the following URL in a browser:

```
https://nao-proxy.onrender.com/
```

Wait until the page returns JSON. When it looks like this, the proxy is awake:

```json
{"status": "ok", "quiz_clients": 0, "bridge_clients": 0}
```

---

## Step 2 — Start the bridge on PC 1 (Lab Machine)

### One-time setup

```bash
git clone https://github.com/NoahMast28/EECS-690-Project.git
cd EECS-690-Project
python3 -m pip install -r bridge/requirements.txt
```

### Each session

Enter the project directory and make sure the IP in bridge_script matches the NAO you're using then run:

```bash
chmod +x bridge_script.sh
./bridge_script.sh
```

The bridge terminal should print:

```
[bridge] connecting to NAO at 10.117.35.236:9559 ...
[bridge] NAO ready
[bridge] connected to proxy wss://nao-proxy.onrender.com/ws/bridge?token=...
```

Leave this terminal running in the background. The proxy should show this now:

```json
{"status": "ok", "quiz_clients": 0, "bridge_clients": 1}
```

## Step 3 — Open the quiz on PC 1

In a browser on PC 1, go to the the quiz hosted on my student website:

[https://<your-school-url>/quiz_demo.html](https://people.eecs.ku.edu/~n882m961/quiz_demo.html)

You should see a green **`NAO: connected`** and the proxy should show a connected quiz client now.

---

## Step 4 — Launch the controller on PC 2 (WoZ Operator)

### One-time setup

Ensure Tkinter is installed on your machine.

For Ubuntu:
```bashexport NAO_IP="10.117.35.236"
sudo apt install python3-tk
```

For Arch:
```bash
sudo pacman -S tk
```

Next, verify its installed:
```bash
python3 -c "import tkinter; print('tk OK')"
```

Then clone the repo and install requirements:
nao_bridge
```bash
git clone https://github.com/NoahMast28/EECS-690-Project.git
cd EECS-690-Project
python3 -m pip install -r controller/requirements.txt
```

### Each session

```bash
cd nao-woz
python3 controller/nao_woz_gui.py
```

The window opens with all action buttons **disabled**. In the **Proxy Connection** frame, enter:

- **Proxy URL:** `https://nao-proxy.onrender.com`
- **Token:** `PROXY_TOKEN`

Click **Connect**. The status label should turn green. And you should see a start quiz option.

Before starting the quiz ensure the NAO is in the standing position, otherwise the gestures will not work correctly.

---
