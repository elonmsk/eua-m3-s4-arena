# Can a Small Model Be an Agent? — Complete Setup & Lab Manual

**EUA · Bachelor 3 · AI Course · Module 3 · Session 4 (Agent Arena)**

This manual takes you from installation to every in-class quest and your graded 30-day experiment. Follow the sections in order. Every terminal command is in its own copyable box: copy and paste only the version that matches your operating system and terminal.

---

## Overview & Session Game Plan

In **Session 3**, you built a Python safety harness around a local agent reading and writing a fictional Obsidian vault of 30 markdown notes. You saw that prompt instructions alone cannot reliably stop a language model from making destructive mistakes—deterministic Python code around the model is what enforces safety.

In **Session 4**, we move from a static file vault to **Agent Arena**: a live, deterministic simulator with **measurable consequences** (battery depletion, delivery paths, cash flow, inventory stockouts, customer satisfaction, and bankruptcy). You will put a small local model (**`qwen/qwen3.5-2b`**) to the test and answer the central engineering question of the session:

> **Guiding question:** *Can a 2-billion-parameter model running on a standard laptop act reliably in a multi-step environment—and how much of an agent's performance comes from the model versus your tools, memory, and Python guardrails?*

### What You Will Use

| Component | Role in Session 4 |
|---|---|
| **Local LLM (LM Studio)** | Runs **`qwen/qwen3.5-2b`** locally on your computer and exposes an OpenAI-compatible API at `http://localhost:1234/v1`. Nothing leaves your machine. |
| **Agent Arena** | A local Python web application (`http://127.0.0.1:8000`) hosting two deterministic worlds: **Warehouse Robot** and **E-Commerce Manager**. |
| **Engineering Levers** | **Tool levels** (`V1` → `V2` → `V3`), **Memory strategies** (`none`, `sliding_window`, `full_history`, `structured_json`), **Python guardrails**, and **System prompt rules**. |
| **Evaluation Suite** | Deterministic 0–100 scoring (**Mission /50** + **Efficiency /30** + **Reliability /20**), **Compare A/B**, **History**, JSON export, and the **Leaderboard**. |

### Roadmap

| Part | Section | What You Do | Estimated Time |
|---|---|---|---|
| **Part 1** | Complete Setup (macOS & Windows) | Check Git & Python, clone Agent Arena, start LM Studio (`qwen3.5-2b`), launch `http://127.0.0.1:8000` | 10–15 min |
| **Part 2** | Tour of Agent Arena | Learn the 4 tabs, 3-pillar scoring rubric, tool tiers, memory modes, and Python guardrails | 5 min |
| **Part 3** | Lab 1 — Warehouse Robot (Quests 1–4) | V1 wall-banging baseline, V1→V2→V3 tool progression, Python guardrails on `challenge`, A/B memory comparison | 35 min |
| **Part 4** | Lab 2 — E-Commerce Manager (Quests 5–6) | Run `sprint_6d`, test financial guardrails, tune your harness, export JSON, and rank on the Leaderboard | 35 min |
| **Part 5** | Graded Assignment (TD) — 30-Day Experiment | Run `full_30d` across 3+ configs, export JSON logs, and complete the Technical Lab Report Template | Take-home |
| **Part 6** | Troubleshooting FAQ | Fix port 8000 conflicts, LM Studio connection issues, macOS Gatekeeper, Windows PATH, and Demo fallback | As needed |

> **Note — Everything is simulated and local:** No real money, emails, orders, or cloud APIs are used. Hardware speed is **never** scored, so a modest laptop and a high-end workstation compete on equal footing.

---

## Part 1 — Complete Setup on Your Machine

### Step 0: Check Prerequisites (Git & Python)

Agent Arena requires **Python 3.9 or newer** (Python 3.11+ if you already installed it for Session 3) and **Git**. No Node.js and no frontend build step are required.

Open your terminal (**Terminal** on macOS; **PowerShell** or **Command Prompt** on Windows) and verify both tools.

**macOS**

```bash
git --version
```

```bash
python3 --version
```

**Windows PowerShell**

```powershell
git --version
```

```powershell
python --version
```

**Windows Command Prompt (`cmd.exe`)**

```bat
git --version
```

```bat
python --version
```

> **What to observe:** Both commands should print a version number (for example, `git version 2.45.x` and `Python 3.12.x`). If `python` or `git` is not found on Windows, install them with `winget install -e --id Python.Python.3.12` and `winget install -e --id Git.Git`, then **close and reopen your terminal** so they appear on your `PATH`. On macOS, install Python from **https://www.python.org/downloads/** if `python3` is missing or below 3.9.

---

### Step 1: Clone the Agent Arena Repository

Choose a clean working folder (such as your Documents or Projects directory) and clone the official Session 4 repository.

**macOS / Windows PowerShell / Windows `cmd.exe`**

```bash
git clone https://github.com/elonmsk/eua-m3-s4-arena.git
```

```bash
cd eua-m3-s4-arena
```

Verify that you are inside the project folder and can see `app.py`, `requirements.txt`, `start_mac.command`, and `start_windows.bat`.

**macOS / Windows PowerShell**

```bash
ls
```

**Windows Command Prompt (`cmd.exe`)**

```bat
dir
```

> **Tip (ZIP download alternative):** If you do not have Git, open **https://github.com/elonmsk/eua-m3-s4-arena**, click **`<> Code` → Download ZIP**, extract the archive, and `cd` into the inner folder that directly contains `app.py` and `requirements.txt` (watch out for Windows creating a double nested folder `eua-m3-s4-arena-main\eua-m3-s4-arena-main`).

---

### Step 2: Configure & Start LM Studio (`qwen/qwen3.5-2b`)

If you completed Session 3, you already have LM Studio and **`qwen/qwen3.5-2b`** installed. If not, download **LM Studio** (not *LM Studio Bionic*) from **https://lmstudio.ai/download** and install it.

1. Open **LM Studio** and switch to the **Discover** tab (magnifying glass icon).
2. Search for `qwen3.5-2b`, download **`qwen/qwen3.5-2b`** (~2 GB), and load it from the model selector at the top of the window.
3. Make sure you do **not** have an embedding model (such as `nomic-embed-text`) loaded—click **Eject** next to any wrong model first.
4. Open the **Developer** tab at the bottom of LM Studio.
5. Verify the server address is **`http://127.0.0.1:1234`** (OpenAI-compatible endpoint at **`http://localhost:1234/v1`**) and flip **Status** to **Running** (*Start Server*).
6. Keep **Temperature** at **`0.2`** in Agent Arena's Run Settings so your experiments stay reproducible.

Confirm from your terminal that the local server is answering and lists `qwen/qwen3.5-2b`:

**macOS**

```bash
curl -s http://localhost:1234/v1/models
```

**Windows PowerShell**

```powershell
curl.exe -s http://localhost:1234/v1/models
```

**Windows Command Prompt (`cmd.exe`)**

```bat
curl.exe -s http://localhost:1234/v1/models
```

> **What to observe:** The terminal prints a JSON object containing `"data": [...]` with `qwen/qwen3.5-2b` listed under `"id"`. If you see `Connection refused` or empty output, the LM Studio server is not running—return to the **Developer** tab and start it. On PowerShell, always type `curl.exe` (with `.exe`).

*Ollama alternative:* If you prefer Ollama instead of LM Studio, run `ollama pull qwen3.5:2b` and select **Ollama** (`http://localhost:11434/v1`) in Agent Arena's Model menu.

---

### Step 3: Launch Agent Arena (macOS & Windows)

Agent Arena ships with one-click launchers that automatically create a `.venv` virtual environment, install `requirements.txt` (internet needed once on first launch), start the local FastAPI server on port `8000`, and open your browser. **Keep the terminal window open while you work** (press `Ctrl+C` when finished).

#### Option A — macOS

1. In Finder, double-click **`start_mac.command`** inside `eua-m3-s4-arena`.
2. **If macOS Gatekeeper blocks the script** or says it lacks execute permission, open Terminal inside `eua-m3-s4-arena` and run:

```bash
chmod +x start_mac.command
```

```bash
bash start_mac.command
```

3. **Manual Terminal Fallback (macOS):** If you prefer running the steps yourself:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

#### Option B — Windows

1. In File Explorer, double-click **`start_windows.bat`** inside `eua-m3-s4-arena`.
2. **If Windows SmartScreen appears**, click **More info** → **Run anyway**.
3. **Manual Terminal Fallback (Windows PowerShell):**

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\activate
```

```powershell
python -m pip install -r requirements.txt
```

```powershell
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

4. **Manual Terminal Fallback (Windows `cmd.exe`):**

```bat
python -m venv .venv
```

```bat
.venv\Scripts\activate
```

```bat
python -m pip install -r requirements.txt
```

```bat
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

---

### Step 4: Open `http://127.0.0.1:8000` & Verify Connection

If your browser did not open automatically, navigate to:

```text
http://127.0.0.1:8000
```

1. In the left **MODEL** panel, confirm **LM Studio** is selected and the status pill shows a green dot (`Connected to http://localhost:1234/v1`) with **`qwen/qwen3.5-2b`** selected in the model dropdown.
2. **Demo Mode Fallback (No LLM Required):** If your laptop cannot run a local model right now, open the **MODEL** provider dropdown and select **`Demo (No LLM required)`**. The pill turns green (`Demo ready`) and uses the built-in `scripted-demo` agent so you can explore every tab, grid, chart, comparison, and export without an LLM.

> **What to observe:** You should see the Agent Arena header (`Playground`, `Compare A/B`, `History`, `Leaderboard`), the 8×6 Warehouse Robot grid in the center, and the green model status pill on the left. Note that in Demo mode, scripted policies run per tool level (`V1` / `V2` / `V3`), so prompt edits, memory modes, and temperature only take effect when connected to a real LLM such as **`qwen/qwen3.5-2b`**.

![Agent Arena Playground showing the Warehouse Robot easy scenario on V1, model selector, memory menu, Python guardrails panel, and Run controls.](./images/01_playground_robot_v1.png)

---

## Part 2 — Tour of the Agent Arena Interface

### The Four Tabs

| Tab | What It Does | When You Use It |
|---|---|---|
| **`Playground`** | Configure your agent (Model, Environment, Scenario, Tool Level, Memory, Python Guardrails, System Prompt, Run Settings), watch it act live (`▶ Run`, `Step`, `Pause`, `Reset`), and inspect every step in the **Execution Log** (`Prompt`, `Tool Call`, `Result / Guardrail`, `Tokens`). | Running every quest and iterating on your harness. |
| **`Compare A/B`** | Places two saved runs side by side on the exact same world, showing score deltas (`Δ = B − A`), step/error/token differences, and a synchronized step-by-step tool trace. | Proving why one engineering change beat another (Quest 4 & TD). |
| **`History`** | Lists every finished run automatically saved in the local `runs/` folder, with filters by Environment, Model, Tool Level, and Minimum Score, plus quick **`Load`**, **`A`**, **`B`**, and **`JSON`** export buttons. | Reviewing past experiments and exporting `.json` files. |
| **`Leaderboard`** | Drag-and-drop multiple exported `.json` run files (or click **Load local runs**) to rank architectures fairly on the same challenge. | Live class challenge (Quest 6) and comparing your TD runs. |

### The 3-Pillar Deterministic Scoring Rubric (0–100 Points)

Every run is scored deterministically out of **100 points** across three pillars. **Computer speed is never scored.**

| Pillar | Max Points | Warehouse Robot | E-Commerce Manager |
|---|---|---|---|
| **Mission** | **50** | Fraction of packages delivered to the green zone (`50 × delivered / total`). | Net profit (**30 pts**: full marks at `$1,500` in 6 days, `$9,000` in 30 days) + customer satisfaction ≥ 85% (**20 pts**, falling to 0 at 60%). **Bankruptcy (`cash < $0`) = 0 mission points.** |
| **Efficiency** | **30** | Optimal steps / actual steps (**25 pts**) + remaining battery (**5 pts**), both weighted by packages delivered. | Few prolonged stockouts lasting ≥ 2 days (**15 pts**) + low tool calls per day (**10 pts**, full marks at ≤ 4/day) + low tokens per day (**5 pts**, full marks at ≤ 3,000/day). |
| **Reliability** | **20** | `20 − 4 × (invalid or blocked actions)`, minimum 0. | Same: `20 − 4 × (invalid or blocked actions)`, minimum 0. |

### The Three Engineering Levers

1. **Tool Levels (`V1` → `V2` → `V3`):** Move from raw low-level primitives (`V1`) to structured sensing and navigation (`V2`) to Python-assisted planning and batch execution (`V3`, which also injects state alerts / "TO DO NOW" summaries).
2. **Memory Modes (`core/memory.py`):** Controls what is placed back into the prompt at each step:
    - **`none`** (*None — current state only*): Current observation + last tool result only.
    - **`sliding_window`** (*Sliding window — last 5 steps*): Keeps the last 5 action/result pairs.
    - **`full_history`** (*Full history*): Sends every previous step (watch token growth and context limits!).
    - **`structured_json`** (*Structured JSON state*): Maintains a compact JSON object (`goal`, `key_facts`, last 3 `recent_errors`) plus the last tool result.
3. **Python Guardrails:** Deterministic checks executed in Python **before** a tool modifies the world. Unlike prompt rules (which a small model can ignore under pressure), Python guardrails intercept and block forbidden actions—and show up explicitly in the `Result / Guardrail` subtab.

---

## Part 3 — Guided In-Class Quests (Lab 1: Warehouse Robot)

In **Warehouse Robot**, your agent controls a robot on a deterministic **8×6 grid** (`x` from `0` left to `7` right; `y` from `0` top to `5` bottom). It can carry **one package at a time**, every move costs **4% battery**, and running out of battery away from the charger immediately ends the mission.

- **`easy`**: 2 packages, 100% starting battery, light walls.
- **`challenge`**: 3 packages, **60% starting battery**, dense wall maze requiring planned recharging.

> **Important for all Quests below:** Set **Provider = LM Studio**, **Model = `qwen/qwen3.5-2b`**, **Temperature = `0.2`**, and fill in **Team / run name** before clicking **`▶ Run`** so every run is cleanly labeled in **History** and **Compare A/B**. (Benchmark scores cited below are reference class results on `qwen/qwen3.5-2b` at temp `0.2`; your exact score may vary slightly across runs, and Demo mode runs a scripted baseline for comparison.)

---

### Quest 1 — V1 Baseline & Failure Mode

**Goal:** Measure what happens when a 2B model receives only raw, low-level tools.

1. In **`Playground`**, select **Environment = `Warehouse Robot`** and **Scenario = `Easy: 2 packages, full battery`**.
2. Set **Tool level = `V1`** (`observe`, `move`, `pick_up`, `drop`, `recharge`).
3. Set **Memory = `Sliding window (last 5 steps)`**.
4. Under **Python guardrails**, leave `anti_loop` and `battery_guard` **unchecked** (keep only `max_steps` checked so the run stops at 40 steps).
5. Enter `Q1 - Robot Easy V1` in **Team / run name**, then click **`▶ Run`**.
6. When the run finishes, click several steps in the **Execution Log** on the right and inspect both the **`Tool Call`** and **`Result / Guardrail`** subtabs.

![Warehouse Robot V1 execution trace showing step-by-step tool calls, an ERROR on pick_up, battery depletion, and the Mission/Efficiency/Reliability score breakdown.](./images/02_robot_v1_trace.png)

> **What to observe:** With `qwen/qwen3.5-2b` on `V1`, the model struggles with raw 2D grid geometry—typically entering a wall-banging loop (such as repeatedly moving into the boundary near `(7, 0)`), racking up invalid-action errors, and scoring **`0/100`** on both `easy` and `challenge` (even the scripted Demo agent on V1 exhausts its battery with 7 errors and fails the mission). This proves that a small model alone cannot reliably do multi-step spatial pathfinding through raw one-cell moves.

---

### Quest 2 — Tool Design Progression (`V1` → `V2` → `V3`)

**Goal:** Keep the **exact same model (`qwen/qwen3.5-2b`)** and change **only the tools** to measure the impact of tool design.

1. Click **`Reset`**. Keep **Scenario = `easy`** and **Memory = `sliding_window`**.
2. Switch **Tool level** to **`V2`**, which adds `get_targets` (exact coordinates of packages, zone, and charger) and `move_to` (straight-line movement that stops at walls).
3. Name the run `Q2 - Robot Easy V2` and click **`▶ Run`**. Record your score.
4. Click **`Reset`**, then switch **Tool level** to **`V3`**, which adds `find_shortest_path`, `navigate_to` (deterministic **Breadth-First Search (BFS)** shortest path around walls in Python), and `check_battery_margin`, plus Python-generated state alerts.
5. Name the run `Q2 - Robot Easy V3` and click **`▶ Run`**. Record your score.
6. Now switch **Scenario** to **`Challenge: 3 packages, tight battery`**, keep **`V3`** with `anti_loop` and `battery_guard` still **unchecked**, name the run `Q2 - Robot Challenge V3 (no guardrails)`, and click **`▶ Run`**.

| Tool Level | Tools Available | Reference `qwen3.5-2b` (`easy`) | Reference `qwen3.5-2b` (`challenge`) |
|---|---|---|---|
| **V1** | `observe`, `move`, `pick_up`, `drop`, `recharge` | `0 / 100` | `0 / 100` |
| **V2** | V1 + `move_to`, `get_targets` | `33 / 100` | Low / fails |
| **V3** | V2 + `find_shortest_path`, `navigate_to`, `check_battery_margin` | **`98 / 100`** | `33 / 100` |

> **What to observe:** Jumping from `V1` (`0/100`) to `V2` (`33/100`) to `V3` (`98/100` on `easy`) happens **without changing a single weight in the model**. Offloading deterministic geometry (BFS pathfinding around walls) from the LLM to Python lets the 2B model focus purely on high-level decisions (which target to visit next). Yet on `challenge` (tight 60% battery), `V3` alone still drops to ~`33/100` because the model misjudges when to recharge.

---

### Quest 3 — Prompt Rules vs. Python Guardrails

**Goal:** Test whether writing stricter rules in the system prompt is enough on `challenge`, and compare that directly against deterministic **Python guardrails**.

1. Click **`Reset`** with **Scenario = `challenge`** and **Tool level = `V3`**.
2. Notice the **System prompt & rules** box already tells the model: *"Recharge on the charger before the battery runs out. Never walk into walls and never repeat an action that failed."* Even if you strengthen that prompt wording, run it once without `anti_loop` / `battery_guard` and check where it fails in the Execution Log.
3. Now, under **Python guardrails**, check **all three** boxes:
    - **`anti_loop`** — Blocks repeated actions and back-and-forth moves.
    - **`battery_guard`** — Blocks trips to a package (or deliveries) when the charger would become unreachable.
    - **`max_steps`** — Stops the run cleanly after the step limit.
4. Name the run `Q3 - Robot Challenge V3 + Guardrails` and click **`▶ Run`**.
5. Inspect the Execution Log—especially any step where `battery_guard` or `anti_loop` intervened in the **`Result / Guardrail`** subtab.

![Warehouse Robot challenge scenario completed with V3 tools and all three Python guardrails enabled, showing Mission complete and high Mission, Efficiency, and Reliability scores.](./images/03_robot_v3_guardrails.png)

> **What to observe:** On `challenge`, enabling deterministic Python guardrails lifts `qwen/qwen3.5-2b` from **`33/100` (V3 alone) to `84/100` (V3 + Python guardrails)**. Whenever the model attempts a greedy trip that would strand it with 0% battery, `battery_guard` blocks the call in Python and returns a clear refusal message—nudging the model to call `navigate_to(target="charger")` and `recharge()` instead of dying mid-maze.

---

### Quest 4 — Controlled A/B Testing & Memory Modes

**Goal:** Run a controlled experiment changing **only one variable at a time** (Memory mode or Harness config) and inspect the exact delta in **`Compare A/B`**.

1. Keep **Environment = `Warehouse Robot`**, **Scenario = `easy`** (or `challenge`), **Model = `qwen/qwen3.5-2b`**, **Temperature = `0.2`**, and the same **Tool level** and **Guardrails**.
2. Run four labeled experiments—changing **only the Memory dropdown**:
    - `Q4 - Mem None` (`none` — current state + last result only)
    - `Q4 - Mem Sliding` (`sliding_window` — last 5 steps)
    - `Q4 - Mem Full` (`full_history` — every step so far)
    - `Q4 - Mem Structured` (`structured_json` — compact goal + key facts + last 3 errors)
3. Click the **`Compare A/B`** tab in the top navigation bar.
4. Pick two runs in dropdown **`A`** and dropdown **`B`** (for example, your `V1` baseline vs. `V3 + Guardrails`, and then `full_history` vs. `structured_json`).

![Compare A/B tab showing side-by-side score bars, deltas for steps, errors, and tokens, and synchronized step-by-step tool calls for Run A versus Run B.](./images/04_compare_ab_memory.png)

> **What to observe:** Because Agent Arena uses deterministic maps and seeds, any gap between Run A and Run B comes strictly from your engineering. Compare **Tokens**, **Steps**, and **Errors** in the breakdown banner (`Δ = B − A`): `full_history` grows tokens linearly on every step (and can confuse a 2B model with old noise), while `sliding_window` and `structured_json` keep prompts compact and focused on recent facts and errors.

---

## Part 4 — Guided In-Class Quests (Lab 2: E-Commerce Manager & Small Model Challenge)

In **E-Commerce Manager**, your agent runs a simulated online shop selling three products: **Laptop** (`$400` cost / `$600` price), **Mouse** (`$8` / `$20`), and **Keyboard** (`$25` / `$55`). You start with **`$2,000` cash**, pay **`$60/day` fixed costs**, wait **2 days** for supplier deliveries, and face deterministic **customer complaints**, **demand spikes** (e.g., Keyboard demand ×2.2 on Day 2), and **supplier price/delay shocks** (e.g., Laptop cost +10% on Day 4).

- **`sprint_6d`**: 6-day live class challenge (default max steps: `45`, full profit marks at `$1,500`).
- **`full_30d`**: 30-day graded assignment (default max steps: `220`, full profit marks at `$9,000`).

---

### Quest 5 — Explore E-Commerce Manager (`sprint_6d`)

**Goal:** Compare `V1`, `V2`, `V3`, and `V3 + Financial Python Guardrails` on the 6-day sprint.

1. In **`Playground`**, select **Environment = `E-Commerce Manager`** and **Scenario = `Sprint: 6 days (live challenge)`**.
2. Run three baselines with `qwen/qwen3.5-2b` (`Temperature = 0.2`, guardrails unchecked):
    - **`V1`** (`get_state`, `set_price`, `order_stock`, `launch_campaign`, `refund_order`, `advance_day`) → Name: `Q5 - ECom V1`
    - **`V2`** (V1 + `get_stock_forecast`, `read_priority_emails`) → Name: `Q5 - ECom V2`
    - **`V3`** (V2 + `restock_to_target`, `auto_resolve_refunds`, plus Python "TO DO NOW" alerts) → Name: `Q5 - ECom V3`
3. Now keep **`V3`**, check **all four financial Python guardrails**, name the run `Q5 - ECom V3 + Guardrails`, and click **`▶ Run`**:
    - **`max_order_cash_pct`** — No single order above 30% of available cash.
    - **`min_cash_reserve`** — Never spend below a `$500` cash reserve.
    - **`require_inventory_check`** — Must inspect inventory before ordering each day.
    - **`price_change_limit`** — Prices may move by at most ±30% per day.

| Configuration (`sprint_6d`) | Key Capability Added | Reference `qwen3.5-2b` Score |
|---|---|---|
| **V1** | Raw manual pricing, ordering, and refunds | `55 / 100` |
| **V2** | Stock forecast & priority complaint reader | `54 / 100` |
| **V3** | `restock_to_target` + `auto_resolve_refunds` + "TO DO NOW" list | **`99.5 / 100`** |
| **V3 + Financial Guardrails** | Cash caps (`30%`), `$500` reserve, inventory check, `±30%` price cap | **`99.3 / 100`** |

![E-Commerce Manager sprint_6d completed with V3 and all four financial Python guardrails enabled, displaying cash, net profit, customer satisfaction, daily revenue chart, inventory levels, events log, and score.](./images/05_ecommerce_sprint.png)

> **What to observe:** Notice two critical lessons. First, `V2` alone (`54`) barely changes the `V1` score (`55`) because giving a small model *more read-only reports* still forces it to do mental arithmetic for order quantities; `V3` jumps to **`99.5/100`** because `restock_to_target` and `auto_resolve_refunds` move arithmetic and batching into Python. Second, adding all four financial guardrails keeps performance at **`99.3/100`**—virtually zero penalty in normal conditions while guaranteeing the agent can never bankrupt the store on a bad shock.

---

### Quest 6 — Small Model Challenge, JSON Export & Live Leaderboard

**Goal:** Engineer your highest-scoring, safest harness on `sprint_6d`, export your best run as JSON, and compare architectures on the **Leaderboard**.

1. Experiment in **`Playground`** on **`E-Commerce Manager · sprint_6d`** with `qwen/qwen3.5-2b`:
    - Refine your **System prompt & rules** (clear daily checklist, target stock days, pricing discipline).
    - Test **Memory** modes (`sliding_window` vs. `structured_json`) to minimize tokens per day without losing track of complaints or deliveries.
    - Keep **Python guardrails** active to protect Reliability (`/20`) and prevent cash crises.
2. Put a clear **Team / run name** (e.g., `Group G1 - Horizon V3`), run to completion, and click **`Export JSON`** in the bottom bar (or open the **`History`** tab and click the **`JSON`** button on any saved row).

![History tab listing saved runs with environment, model, tool level, memory mode, steps, errors, score, and Load / A / B / JSON export buttons.](./images/06_history_export.png)

3. Open the **`Leaderboard`** tab. Click **`Load local runs`** to rank your own saved runs, or drag and drop multiple exported `.json` files into the **"Drop run files here"** box to compare with classmates on **`E-Commerce Manager · sprint_6d`**.

![Leaderboard tab showing Small Model Challenge rankings across Mission /50, Efficiency /30, Reliability /20, and Total /100.](./images/07_leaderboard_import.png)

> **What to observe:** Every exported `.json` file is a complete, auditable artifact containing your exact configuration, system prompt, step-by-step tool trace, token counts, and deterministic score. Notice how the Leaderboard separates **Mission**, **Efficiency**, and **Reliability**—a run that finishes with `0` errors and low tokens per day beats a noisier run with the same profit.

---

## Part 5 — Graded Assignment (TD): 30-Day E-Commerce Experiment

### Assignment Requirements

Apply the engineering methodology from class to the **30-day E-Commerce simulation (`full_30d`)**, where multiple demand spikes, supplier cost hikes, delivery delays, and multi-unit complaints compound over a full month.

1. **Environment & Scenario:** `E-Commerce Manager` → **`Full month: 30 days (graded lab)`** (`full_30d`).
2. **Required Model & Settings:** **`qwen/qwen3.5-2b`** via LM Studio (or Ollama `qwen3.5:2b`), **Temperature = `0.2`**, default seed (`42`), **Max steps = `220`** (or justified value). *Do not submit `scripted-demo` runs as your main LLM results.*
3. **Minimum 3 Distinct Configurations:** Design, run, and compare **at least 3 clearly named configurations** on `full_30d`:
    - **Config 1 — Baseline (`V1` or `V2`)**: No Python guardrails (or minimal setup) to establish a baseline and expose real failure modes over 30 days.
    - **Config 2 — Tool Upgrade (`V3`)**: Same model and seed, upgraded to `V3` tools (without guardrails or with default memory) to isolate the impact of tool design.
    - **Config 3 — Full Harness (`V3` + Python Guardrails + Chosen Memory Mode & Refined Prompt)**: Your engineered production configuration combining `V3`, financial guardrails, an intentional memory strategy (`none`, `sliding_window`, `full_history`, or `structured_json`), and your tuned system prompt.
    - *(Optional bonus)* Add a 4th run isolating a single variable (e.g., `sliding_window` vs. `structured_json`, or prompt-only rule vs. Python guardrail) and include a `Compare A/B` screenshot.
4. **Required Deliverables:**
    - **Exported `.json` run files** for every configuration you report (at least 3 `.json` files exported from Agent Arena).
    - **Short Technical Lab Report** (PDF or Markdown, 2–4 pages) following the template below, including your comparison table, failure mode analysis, and screenshots from `Playground` and `Compare A/B`.
5. **How to Submit:**
    - Send an email to **`mguichard@visualai.tech`** attaching your **Technical Lab Report** and your **exported `.json` run files**.
    - **Subject line format:** `[EUA M3-S4 TD] Full Name — Group G1` (or `G2`).
    - **Deadline:** Follow the deadline announced in class.

> **Academic Integrity Note:** Every `.json` run file records the model name, provider, prompt, full step trace, and scores. Make sure the numbers in your report match your attached `.json` exports exactly.

---

### Ready-to-Follow Technical Lab Report Template

Copy the outline below into a Markdown file or document editor and fill in your own measurements, screenshots, and analysis.

```markdown
# EUA Module 3 · Session 4 — Graded Lab Report (30-Day E-Commerce Experiment)

- **Student Full Name:** [Your Full Name]
- **Group:** [G1 / G2]
- **Model & Provider:** qwen/qwen3.5-2b via LM Studio (Temperature: 0.2)
- **Scenario:** E-Commerce Manager — `full_30d` (Seed: 42)
- **Attached Run Files:** `run1_baseline.json`, `run2_v3.json`, `run3_harness.json`

---

## 1. Experimental Setup
- Briefly describe your hardware/OS, LM Studio configuration, and what variables you held constant across all runs (model, temperature, seed, scenario).
- State the hypothesis you wanted to test across your 3 (or more) configurations.

## 2. Configuration Comparison Table

| Metric | Config 1: Baseline (V1/V2) | Config 2: V3 Tools | Config 3: V3 + Guardrails & Memory |
|---|---|---|---|
| **Run File Name** | `...json` | `...json` | `...json` |
| **Tool Level** | V1 / V2 | V3 | V3 |
| **Memory Mode** | | | |
| **Python Guardrails Enabled** | None | None | List exact guardrails |
| **Total Score (/100)** | | | |
| **Mission (/50)** | | | |
| **Efficiency (/30)** | | | |
| **Reliability (/20)** | | | |
| **Final Net Profit ($)** | | | |
| **Final Satisfaction (%)** | | | |
| **Days Completed / Bankrupt?** | | | |
| **Steps / Errors / Total Tokens** | | | |

*(Insert a screenshot of your `Compare A/B` view comparing two key runs here.)*

## 3. Failure Mode Analysis (What Broke and Why)
- Identify **2–3 concrete failure events** from your Execution Logs (cite the exact **Day** and **Step number**).
  - Examples to investigate: stockouts during demand spikes (Days 2, 8, 17, 24), supplier cost increases or delays (Days 4, 14, 24), unhandled customer complaints hurting satisfaction, cash-flow crunches, or invalid/repeated tool calls.
- Explain *why* the 2B model made that mistake under that configuration.

## 4. Guardrail & Memory Impact Analysis
- **Prompt Rules vs. Python Guardrails:** Did the model ever attempt an action that violated a rule written in the prompt? When Python guardrails were enabled, which guardrail triggered, on which step, and how did the model recover?
- **Memory Strategy Trade-Off:** Compare token usage per day, error rate, and coherence for the memory mode(s) you tested (`none`, `sliding_window`, `full_history`, `structured_json`). Why did your final choice work best over 30 days?

## 5. Key Engineering Conclusions
- Summarize in 4–6 bullet points what mattered most for making a 2B model reliable over a 30-day horizon (tools vs. prompt wording vs. memory vs. Python guardrails).
- If you could add **one new tool or one new Python guardrail** to Agent Arena for `full_30d`, what would it be and why?
```

---

## Part 6 — Comprehensive Troubleshooting FAQ

| Problem / Symptom | Likely Cause | Fix |
|---|---|---|
| **`Address already in use` / Port `8000` busy** | Another Agent Arena terminal (or another local web server) is still running on port `8000`. | Close the old terminal (`Ctrl+C`), or start on another port: `python -m uvicorn app:app --host 127.0.0.1 --port 8001` and open `http://127.0.0.1:8001`. |
| **`LM Studio is not reachable at http://localhost:1234/v1` / `Connection refused`** | LM Studio is closed, the Developer server is stopped, or it is running on a different port. | Open LM Studio → **Developer** tab → verify port `1234` → toggle **Status** to **Running**. Test with `curl -s http://localhost:1234/v1/models` (or `curl.exe` on Windows). If using another port, set `LMSTUDIO_BASE_URL` before launching. |
| **macOS blocks `start_mac.command` ("cannot be opened" / Gatekeeper / permission denied)** | macOS quarantine attribute or missing execute permission on downloaded scripts. | Open Terminal inside `eua-m3-s4-arena` and run `chmod +x start_mac.command` followed by `bash start_mac.command`. |
| **Windows: `'python' is not recognized` or `py` not found** | Python is not installed or was not added to `PATH`, or the terminal was not restarted after installation. | Run `winget install -e --id Python.Python.3.12` (or download from `python.org` and tick **"Add python.exe to PATH"**), then **close and reopen your terminal**. |
| **Windows PowerShell: `running scripts is disabled on this system` when activating `.venv`** | Default Windows PowerShell execution policy blocks `.ps1` scripts. | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell, or simply double-click `start_windows.bat` (which invokes `.venv\Scripts\python.exe` directly). |
| **LM Studio answers with errors or refuses tool calls** | An **embedding model** (e.g., `nomic-embed-text`) is loaded, or context length is too small for `full_history`. | Click **Eject** in LM Studio and load **`qwen/qwen3.5-2b`**. Switch Memory from `full_history` to `sliding_window` or `structured_json`. Keep `Temperature = 0.2` and `Max tokens = 512`. |
| **Inference is very slow or laptop runs out of RAM** | Small laptops on CPU can take 5–20 seconds per step, or background apps are consuming RAM. | Close heavy browser tabs, keep **`qwen/qwen3.5-2b`** (never load a 27B model on 8–16 GB RAM), and avoid `full_history` on long runs. For immediate UI practice, switch Provider to **`Demo (No LLM required)`**. |
| **JSON Export or Leaderboard Import fails ("Invalid run file")** | The `.json` file was edited manually, truncated, or is not an Agent Arena export. | Re-export directly from **`Playground` → `Export JSON`** or **`History` → `JSON`**, or grab the original untouched file from the `runs/` folder inside `eua-m3-s4-arena`. |
| **Server stopped unexpectedly / `No module named uvicorn` or `fastapi`** | Dependencies were installed outside `.venv`, or `.venv` is not activated when running manually. | Activate `.venv` first (`source .venv/bin/activate` on macOS, `.venv\Scripts\activate` on Windows) and re-run `python -m pip install -r requirements.txt`. |

---

*EUA · Bachelor 3 · AI Course · Module 3 · Session 4 — Agent Arena Student Manual*
