# Short terminal commands. Install once:
#   cp ainara_cmds.sh ~/.ainara_cmds && echo '[ -f ~/.ainara_cmds ] && . ~/.ainara_cmds' >> ~/.bashrc && . ~/.ainara_cmds
# Ainara's virtual environment is '.venv' in some installs and 'venv' in others.
AINARA_PY="$HOME/ainara/.venv/bin/python"
[ -x "$AINARA_PY" ] || AINARA_PY="$HOME/ainara/venv/bin/python"
alias ainara-start='systemctl --user start ainara-scheduler'
alias ainara-stop='systemctl --user stop ainara-scheduler'
alias ainara-restart='systemctl --user restart ainara-scheduler'
alias ainara-status='systemctl --user status ainara-scheduler --no-pager | head -5; ss -ltnp | grep -E ":8100|:8010"'
alias ainara-full='$AINARA_PY ~/ainara/ainara/my_skills/crypto/tradinglab.py --status | head -40'
alias ainara-guard='curl -X POST http://127.0.0.1:8010/v1/conductor/plans/guardian_only/run; echo'
alias ainara-logs='journalctl --user -u ainara-scheduler -n 50 --no-pager'
alias ainara-reports='ls -t ~/.local/share/ainara/logs/bureau/reports/ | head -5'
alias ainara-lab='xdg-open ~/ainara/ainara/my_skills/_components/CryptoTradinglab/index.html'
alias ainara-schedule='nano ~/.config/ainara/scheduler.yaml'
ainara-last() {
  local R=$(ls -t ~/.local/share/ainara/logs/bureau/reports/plan_sentinel_trading_template-* 2>/dev/null | head -1)
  [ -z "$R" ] && { echo "no trading reports yet"; return; }
  echo "== $(basename "$R")"; grep -m1 "Status" "$R"
  grep -E "^\| \`[a-z_]+\` \|" "$R" | awk -F'|' '{print "  " $2 "->" $4}'
  grep -o '"summary": "Environment[^"]*"' "$R" | sed 's/"summary": /  /'
  grep -E "ASSET:|Setup Direction|Entry Timing|Filter Score|R:R target" "$R" | head -20
}
ainara-watch() {
  local R=$(ls -t ~/.local/share/ainara/logs/bureau/reports/plan_sentinel_trading_template-* 2>/dev/null | head -1)
  [ -z "$R" ] && { echo "no trading reports yet"; return; }
  "$AINARA_PY" - "$R" <<'PY'
import sys, re, json
t = open(sys.argv[1]).read()
m = re.search(r"### Step: `workbook_curator`\n.*?```text\n(.*?)\n```", t, re.S)
if not m:
    print("curator didn't run this scan (AI ran instead) - see ainara-last"); sys.exit()
o = json.JSONDecoder().raw_decode(m.group(1)[m.group(1).find("{"):])[0]
r = o.get("result", o)
acts = {a.get("coin"): a.get("action") for a in r.get("actions_taken") or []}
print("watch list as of", re.search(r"-(\d{8}_\d{4})-", sys.argv[1]).group(1).replace("_", " "))
for e in r.get("final_workbook") or []:
    c = e.get("coin_id", "?")
    print(f"  {c.upper():6} {e.get('direction','').lower():5}  {acts.get(c, '')}")
for c, a in acts.items():
    if str(a).lower().startswith(("rem", "del", "drop", "unwatch", "trim")): print(f"  {c.upper():6} -      removed")
print(" ", r.get("summary", ""))
PY
}
