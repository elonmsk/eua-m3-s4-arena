# Agent Arena — *Can a Small Model Be an Agent?*

EUA · AI course · Module 3, Session 4

**Student manual:** [MANUAL.md](MANUAL.md) · [Session 4 - Complete Setup & Lab Manual.pdf](Session%204%20-%20Complete%20Setup%20%26%20Lab%20Manual.pdf)

A small local application where a language model acts in two simulated worlds. You are the engineer: you choose
its tools, its memory and its rules, then you measure what changes.

Everything is simulated and stays on your computer. No real payment, e-mail or external service is involved.

## 1. Get the project

```bash
git clone https://github.com/elonmsk/eua-m3-s4-arena.git
cd eua-m3-s4-arena
```

You need **Python 3.9 or newer** and **LM Studio**. No Node.js, no build step.

## 2. Start your model

1. Open LM Studio and download **qwen3.5-2b** (the one from Session 3).
2. In the **Developer** tab, load it and start the local server (`http://localhost:1234`).

Ollama also works (`http://localhost:11434`): pick it in the *Model* menu.
No model yet? Choose **Demo (No LLM required)** to explore the whole interface with a scripted agent.

## 3. Start Agent Arena

| macOS | Windows |
|---|---|
| Double-click `start_mac.command` | Double-click `start_windows.bat` |

The first launch creates a `.venv` folder and installs the requirements (internet needed once).
Your browser then opens <http://127.0.0.1:8000>. Keep the terminal window open while you work.

* macOS says the file cannot be opened: run `bash start_mac.command` in Terminal from the project folder.
* Windows SmartScreen: *More info* → *Run anyway*.

Another server address? Set `LMSTUDIO_BASE_URL` or `OLLAMA_BASE_URL` before starting.

## 4. The two environments

### Warehouse Robot
Deliver every package on an 8×6 grid without emptying the battery (4% per move).

| Level | Tools |
|---|---|
| V1 | `observe`, `move`, `pick_up`, `drop`, `recharge` |
| V2 | V1 + `move_to`, `get_targets` |
| V3 | V2 + `find_shortest_path`, `navigate_to`, `check_battery_margin` |

Guardrails: `anti_loop`, `battery_guard` (refuses trips to a package, or deliveries, that the battery cannot
finish), `max_steps`.

At V3, Python also adds alerts to the current state (packages left, low battery, next destination).

### E-Commerce Manager
Run a shop with three products: **6 days** (live challenge) or **30 days** (graded lab).
Maximize profit and keep satisfaction at 85% or more.

| Level | Tools |
|---|---|
| V1 | `get_state`, `set_price`, `order_stock`, `launch_campaign`, `refund_order`, `advance_day` |
| V2 | V1 + `get_stock_forecast`, `read_priority_emails` |
| V3 | V2 + `restock_to_target`, `auto_resolve_refunds` |

Guardrails: `max_order_cash_pct` (30% of cash per order), `min_cash_reserve` ($500),
`require_inventory_check`, `price_change_limit` (±30% per day).

At V3, Python also adds a "TO DO NOW" list to the current state (refunds to make, products to restock).

**Experiment:** first write a rule in the prompt and see whether the model respects it. Then switch on the same
rule in Python and compare the two runs.

## 5. Memory

| Mode | What goes back into the prompt |
|---|---|
| None | Current state and the last result only |
| Sliding window | The last 5 steps |
| Full history | Every step (watch the tokens, and your model's context length) |
| Structured JSON | A small state: goal, key facts, recent errors, plus the last result |

## 6. Score (0–100)

| Part | Warehouse Robot | E-Commerce Manager |
|---|---|---|
| **Mission /50** | share of packages delivered | net profit (30; full marks at $1,500 in 6 days, $9,000 in 30) + satisfaction ≥ 85% (20; zero at 60%). Bankruptcy = 0 |
| **Efficiency /30** | optimal / actual steps (25) + battery left (5), both weighted by packages delivered | few stockouts lasting 2 days or more (15) + few tool calls (10) and tokens (5) per day |
| **Reliability /20** | 20 − 4 per invalid or blocked action | same |

Net profit = cash + value of the stock at catalogue cost, compared with day 1. Computer speed is never scored.

## 7. Hand in your runs

Fill in **Team / run name**, run, then press **Export JSON**. Every finished run is also saved in `runs/`.
Use **Compare A/B** to explain a difference, and **Leaderboard** to rank several exported files.

## Project layout

```
app.py            web server and API
core/             agent loop, memory, LLM client, scoring, saved runs, demo agent
envs/             the two simulated worlds (rules, tools, guardrails)
static/           the interface (plain HTML, CSS, JavaScript)
runs/             your saved runs
tests/            automated tests
```

For developers: `pip install -r requirements-dev.txt && pytest`
