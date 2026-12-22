# Demo script: MAS Singapore MCP Server (45 seconds)

A word-for-word script for a Loom or screen recording to send to founders and CTOs.
Target pace: about 140–150 words per minute. The spoken lines below total 99 words, about 40–45 seconds.

**GitHub repo:** [`JamesChen0328/MAS-Singapore-MCP`](https://github.com/JamesChen0328/MAS-Singapore-MCP)

---

## Before you hit record

- [ ] The server is added to Cursor (or Claude Desktop) and shows as **enabled**, with its 6 tools listed.
- [ ] Zoom the chat text to about 125–150% so tool calls and numbers are readable on a phone.
- [ ] Close other tabs, notifications and anything personal.
- [ ] Start a **new chat** so no earlier messages appear.
- [ ] Record in landscape, 1080p if possible.
- [ ] Do a dry run first: the first live call can take a few seconds while MAS is queried.

---

## Live prompts to paste on screen

Paste these exactly. Each one makes the MAS tools fire and return live data from the MAS website.

**Prompt 1 (SORA):**

```
What's the latest SORA from MAS? Include the 1-month, 3-month and 6-month compounded SORA and the publication date.
```

Fires `get_latest_sora`. Expect the latest SORA, compounded SORA for 1M/3M/6M, the SORA value date and publication date, and the MAS source link.

**Prompt 2 (SGD/USD and yields):**

```
Using MAS data, what's the latest USD/SGD exchange rate, how did it move over the last 5 trading days, and what are the current 6-month T-bill and 10-year SGS yields?
```

Fires `get_latest_exchange_rates`, `get_exchange_rate_history` and `get_sgs_benchmark_yields`. Expect USD/SGD with its record date, the change over the period, and the T-bill and SGS yields.

> Tip: if you only have time for one prompt in the 20-second demo window, use Prompt 2. It shows three tools in one answer.

---

## The 45-second script

### 0–10s: Hook

**On screen:** Cursor (or Claude Desktop) open on a fresh chat. Briefly open **Settings → MCP** to show `mas-singapore-data` enabled with 6 tools, then return to the chat.

> "Most AI assistants can't see live Singapore market data. This open-source MCP server gives Claude and Cursor official MAS exchange rates, SORA and bond yields. No API key needed."

### 10–30s: Live tool call

**On screen:** Paste **Prompt 1**, send it. Let the tool call expand briefly so the `get_latest_sora` name and JSON result are visible. Then paste **Prompt 2** in the same chat and send it.

> "Watch. I ask for the latest SORA, and the assistant calls the MAS tool and returns the live figure, compounded rates and publication date. Next: USD to SGD, its five-day move, and T-bill and ten-year yields. Every number sourced, with its date."

### 30–45s: Close + call to action

**On screen:** Scroll to the sourced answer (date + MAS source URL), then cut to the GitHub README showing the tools table and quickstart.

> "Six read-only tools, fifty-six automated tests, and a thirty-second install. Founders and CTOs: want an MCP server for your own product or internal data? Let's talk. Link below."

**End card (2s, optional):** GitHub repo link `https://github.com/JamesChen0328/MAS-Singapore-MCP` + your contact: `[your-email / LinkedIn / Contra link]` *(placeholder)*

---

## Optional B-roll / captions

- Caption overlay at 0–3s: **"Live MAS data inside Claude & Cursor"**
- Caption at 30–35s: **"6 tools · 56 tests · No API key · MIT licence"**
- Caption at 40–45s: **"Need a custom MCP server? Get in touch"**
- On-screen disclaimer in small text at the end: *"Independent open-source project; not affiliated with MAS."*

---

## Push the repo to GitHub (PowerShell)

The public repository is [`JamesChen0328/MAS-Singapore-MCP`](https://github.com/JamesChen0328/MAS-Singapore-MCP). Then, in PowerShell, from the project folder:

```powershell
cd path\to\MAS-Singapore-MCP
git remote add origin https://github.com/JamesChen0328/MAS-Singapore-MCP.git
git push -u origin main
```

If Git asks you to sign in, complete the GitHub login in the browser window that opens.

If the folder is not yet a git repo (for example, if you unzipped a copy without `.git`), run this first:

```powershell
git init -b main; git add -A; git commit -m "Initial commit: MAS Singapore MCP server"
```
