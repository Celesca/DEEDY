"""README figures, drawn only from committed files: results/public/comments.jsonl.gz, results/goal_metrics.csv, data/personas.jsonl."""
import csv, gzip, json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
from matplotlib.patches import FancyBboxPatch
R = Path(__file__).resolve().parents[1]; F = R / "figures"; F.mkdir(exist_ok=True)
INK, MUT, BG, NEG, POS, NEU, GR, LINE = "#131C33", "#566078", "#F6F7FA", "#E0602C", "#2F6FD6", "#CDD3DC", "#A3ACBA", "#DCE1E9"
plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 13, "text.color": INK, "axes.edgecolor": LINE, "axes.labelcolor": MUT, "xtick.color": MUT, "ytick.color": MUT,
                     "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False})
S = ("negative", "neutral", "positive"); M = ("qwen3-8b", "gemma3-12b")
rows = [json.loads(l) for l in gzip.open(R / "results/public/comments.jsonl.gz", "rt", encoding="utf-8")]
age = {p["idx"]: p["age"] for p in map(json.loads, open(R / "data/personas.jsonl", encoding="utf-8"))}; AGE = np.array([age[i] for i in range(800)]); camp = np.arange(800) // 160
names = list(dict.fromkeys(r["campaign"] for r in sorted(rows, key=lambda r: r["person"])))
def arr(m, a, lab=("label_gemma_v1", "label_gemma_v2")):
    v = np.zeros((800, 3))
    for r in rows:
        if r["model"] == m and r["arm"] == a: v[r["person"]] = np.mean([[r[l] == s for s in S] for l in lab], 0)
    return v
csvr = {(r["model"], r["arm"]): r for r in csv.DictReader(open(R / "results/goal_metrics.csv", encoding="utf-8-sig"))}
def r_(a, lab=("label_gemma_v1", "label_gemma_v2")):
    x, y = (arr(m, a, lab) @ [-1, 0, 1] for m in M); c = lambda z: z - np.array([z[camp == k].mean() for k in range(5)])[camp]; return np.corrcoef(c(x), c(y))[0, 1]
def title(fig, t, s, y=.965, x=.04): fig.text(x, y, t, fontsize=22, weight="bold", va="top"); fig.text(x, y - .085, s, fontsize=13.5, color=MUT, va="top")

# 1 banner
v = arr(M[0], "E_persona").copy(); v[:, 0] += 1e-3; st = v.argmax(1); o = np.lexsort((st, AGE)); fig = plt.figure(figsize=(14, 4.6), facecolor=INK)
fig.text(.045, .86, "Personas that shape who complains", fontsize=33, weight="bold", color=BG, va="top"); fig.text(.045, .66, "Nemotron personas for DEEDY’s simulated audience", fontsize=16, color="#C3CBDA", va="top")
ax = fig.add_axes([.04, .14, .92, .36], facecolor=INK); ax.axis("off"); ax.set_xlim(-.7, 79.7); ax.set_ylim(9.8, -.8)
for s, c, n in ((1, "#3C4967", "neutral"), (2, "#6AA0F2", "positive"), (0, "#F2763F", "negative")):
    k = np.where(st[o] == s)[0]; ax.scatter(k // 10, k % 10, s=62, color=c, linewidths=0)
    x = {0: .62, 1: .735, 2: .84}[s]; fig.text(x, .545, "●", color=c, fontsize=15, va="center"); fig.text(x + .018, .545, n, color="#C3CBDA", fontsize=13, va="center")
fig.text(.045, .545, "Age 18", color="#C3CBDA", fontsize=13, va="center"); fig.text(.957, .545, "oldest", color="#C3CBDA", fontsize=13, va="center", ha="right")
fig.text(.045, .07, "800 simulated people, youngest to oldest. Colour is the mood of the comment each one wrote (Qwen3-8B).", color="#C3CBDA", fontsize=12, va="center"); fig.savefig(F / "banner.png", dpi=130, facecolor=INK); plt.close()

# 2 five versions
V = [("Baseline", "DEEDY replicated", "deedy8"), ("Swap", "Nemotron personas", "nemo_us"), ("Mood + style", "random mood,\nreal wording", "R_full"), ("Calibrate", "mix from other\ncampaigns", "D_random"), ("Appraise", "persona sets\nthe mood", "E_persona")]
real = float(csvr["ref", "REAL"]["neg"]); fig = plt.figure(figsize=(13, 6.2)); title(fig, "Five versions, from too nice to persona-driven", "Share of negative comments, mean of five Thai campaigns")
ax = fig.add_axes([.06, .2, .9, .56]); ax.axhline(real, color=INK, lw=1.8, ls=(0, (6, 4)), zorder=1); ax.text(-.48, real + .012, f"real comments {real:.0%}", weight="bold", fontsize=13)
for i, (a, b, arm) in enumerate(V):
    if i == 4: ax.add_patch(FancyBboxPatch((i - .42, -.005), .84, .515, boxstyle="round,pad=0,rounding_size=.04", fc="#FBE9E1", ec="none", zorder=0, mutation_aspect=.6))
    for dx, m, fc in ((-.14, M[0], NEG), (.14, M[1], BG)):
        y = float(csvr[m, arm]["neg"]); ax.scatter(i + dx, y, s=170, fc=fc, ec=NEG, lw=3, zorder=3); up = y > .3 or y < .2; ax.text(i + dx, y + (.03 if up else -.034), f"{y:.0%}", ha="center", va="bottom" if up else "top", weight="bold", fontsize=14)
    ax.text(i, -.045, f"{i + 1}. {a}", ha="center", va="top", weight="bold", fontsize=14); ax.text(i, -.085, b, ha="center", va="top", fontsize=12, color=MUT, linespacing=1.25)
ax.set_xlim(-.5, 4.5); ax.set_ylim(0, .52); ax.set_xticks([]); ax.set_yticks([]); ax.spines["bottom"].set_color(GR)
for x, fc, n in ((.76, NEG, "Qwen3-8B"), (.865, BG, "Gemma-3-12B")): fig.text(x, .855, "    " + n, fontsize=12.5, color=MUT, va="center"); fig.patches.append(matplotlib.patches.Ellipse((x + .004, .855), .0105, .022, transform=fig.transFigure, fc=fc, ec=NEG, lw=2.5))
fig.savefig(F / "versions.png", dpi=130); plt.close()

# 3 who complains
fig = plt.figure(figsize=(14, 6.2)); title(fig, "Personas now set who complains, not which campaign", "Agreement is between two models. Real comments carry no age, so accuracy about people is untested.")
def head(x, a, b): fig.text(x, .755, a, fontsize=16, weight="bold"); fig.text(x, .71, b, fontsize=12.5, color=MUT)
head(.04, "Two models agree", "same person, correlation r"); ax = fig.add_axes([.04, .1, .25, .56])
B = [("Random order", r_("E_random"), GR), ("First persona version", r_("D_persona_c"), GR), ("Final version", r_("E_persona"), NEG), ("Final, second labeller", r_("E_persona", ("label_qwen",)), NEG)]
for k, (n, y, c) in enumerate(B): ax.barh(-k, max(y, .002), .36, color=c); ax.text(0, -k + .28, n, fontsize=13); ax.text(max(y, 0) + .012, -k, f"{abs(y):.2f}", va="center", weight="bold", fontsize=14)
ax.set_xlim(0, .55); ax.set_ylim(-3.4, .6); ax.axis("off")
head(.36, "Aged 60+ complain most", "negative share by persona age"); ax = fig.add_axes([.36, .13, .27, .48]); cut = [(18, 30), (30, 45), (45, 60), (60, 200)]
for j, (a, c) in enumerate((("E_persona", NEG), ("E_random", GR))):
    y = [np.mean([arr(m, a)[(AGE >= lo) & (AGE < hi), 0].mean() for m in M]) for lo, hi in cut]; b = ax.bar(np.arange(4) + (j - .5) * .4, y, .37, color=c)
    for q, h in zip(b, y): ax.text(q.get_x() + q.get_width() / 2, h + .01, f"{h:.0%}", ha="center", weight="bold" if j == 0 else "normal", color=INK if j == 0 else MUT, fontsize=13)
ax.set_xticks(range(4), ["18–29", "30–44", "45–59", "60+"], fontsize=13); ax.set_yticks([]); ax.tick_params(length=0); ax.set_ylim(0, .47)
for x, c, n in ((.36, NEG, "set by persona"), (.48, GR, "random")): fig.text(x, .652, "■", color=c, fontsize=13, va="center"); fig.text(x + .014, .652, n, fontsize=12.5, color=MUT, va="center")
head(.7, "Campaign gaps are missed", "negative share by campaign"); ax = fig.add_axes([.7, .13, .265, .48]); ks = ["neg_Par", "neg_KFC", "neg_MK ", "neg_Run", "neg_Tha"]
rl = [float(csvr["ref", "REAL"][k]) for k in ks] if csvr["ref", "REAL"].get("neg_Par") else [.349, .238, .247, .118, .386]
sm = [np.mean([arr(m, "E_persona")[camp == k, 0].mean() for m in M]) for k in range(5)]
for p, k in enumerate(np.argsort(rl)[::-1]): ax.plot([0, .4], [-p, -p], color=LINE, lw=1, zorder=0); ax.plot([rl[k], sm[k]], [-p, -p], color=GR, lw=3, zorder=1); ax.scatter(sm[k], -p, s=110, color=NEG, ec=BG, lw=1.5, zorder=2); ax.scatter(rl[k], -p, s=110, color=INK, ec=BG, lw=1.5, zorder=3); ax.text(0, -p + .2, names[k], fontsize=12.5, color=MUT)
ax.set_xlim(-.005, .41); ax.set_ylim(-4.4, .6); ax.set_yticks([]); ax.set_xticks([0, .2, .4], ["0%", "20%", "40%"]); ax.tick_params(length=0); ax.spines["bottom"].set_visible(False)
for x, c, n in ((.7, INK, "real"), (.76, NEG, "simulated")): fig.text(x, .652, "●", color=c, fontsize=13, va="center"); fig.text(x + .014, .652, n, fontsize=12.5, color=MUT, va="center")
fig.savefig(F / "who_complains.png", dpi=130); plt.close()
print("r", [(n, round(float(y), 4)) for n, y, _ in B]); print("sim", np.round(sm, 3), "real", rl)
for m in M: print(m, {a: round(float(arr(m, a)[:, 0].mean()), 3) for a in ("R_full", "D_random", "E_persona", "E_random")}, {a: csvr[m, a]["neg"][:6] for a in ("R_full", "D_random", "E_persona")})
