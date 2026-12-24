"""
plot_timeline.py
Timeline figure for the final: the 13 dated events from data/timeline.csv on one
UTC axis, one lane per database, flagged records drawn as hollow markers with
their flag written next to them. The 3 records with no time are not plotted
(they have nothing to put on a time axis); the caption says so.

Run:  python3 plot_timeline.py     (after parse_dbs.py)
Output: data/timeline_figure.png
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

TIMELINE = "data/timeline.csv"
OUT = "data/timeline_figure.png"

# lane order top to bottom, with a colour AND a marker shape per database
LANES = [
    ("android_chat.db", "Android chat\n(Unix ms)", "#257de0", "o"),
    ("ios_notes.db", "iOS notes\n(Cocoa s)", "#f47230", "s"),
    ("browser_history.db", "Browser history\n(WebKit µs)", "#00b894", "^"),
]
INK = "#191919"
MUTED = "#666666"
GRID = "#e3e3e3"

df = pd.read_csv(TIMELINE, dtype=str, keep_default_na=False)
no_time = int((df["utc_time"] == "").sum())
df = df[df["utc_time"] != ""].copy()
df["t"] = pd.to_datetime(df["utc_time"])

fig, ax = plt.subplots(figsize=(10, 4.2), dpi=160)
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

for row, (db, label, colour, marker) in enumerate(LANES):
    y = len(LANES) - 1 - row
    sub = df[df["source_db"] == db]
    plain = sub[sub["flags"] == ""]
    flagged = sub[sub["flags"] != ""]
    ax.scatter(plain["t"], [y] * len(plain), s=70, marker=marker, color=colour,
               edgecolor="white", linewidth=1.2, zorder=3)
    # flagged records: hollow marker (shape carries the flag, not colour alone)
    ax.scatter(flagged["t"], [y] * len(flagged), s=90, marker=marker,
               facecolor="white", edgecolor=colour, linewidth=2, zorder=4)
    for _, r in flagged.iterrows():
        ax.annotate(r["flags"].replace(";", " + "), (r["t"], y),
                    xytext=(0, 13), textcoords="offset points", ha="center",
                    fontsize=8, color=INK)

ax.set_yticks(range(len(LANES)))
ax.set_yticklabels([l[1] for l in reversed(LANES)], fontsize=9, color=INK)
ax.set_ylim(-0.7, len(LANES) - 0.3)
ax.xaxis.set_major_locator(mdates.MonthLocator())
ax.xaxis.set_minor_locator(mdates.WeekdayLocator(byweekday=0))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b %Y"))
ax.tick_params(axis="x", labelsize=9, colors=MUTED)
ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
ax.set_axisbelow(True)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color(GRID)
ax.tick_params(axis="y", length=0)
ax.set_xlabel("UTC time", fontsize=9, color=MUTED)
ax.set_title("Three apps, three time formats, one UTC timeline", loc="left",
             fontsize=12, fontweight="bold", color=INK)

# legend for the one encoding that is not self-explanatory
ax.scatter([], [], s=70, marker="o", color=MUTED, label="record, no flag")
ax.scatter([], [], s=90, marker="o", facecolor="white", edgecolor=MUTED,
           linewidth=2, label="flagged record (flag named above it)")
ax.legend(loc="lower right", fontsize=8, frameon=False, labelcolor=INK)

fig.text(0.01, 0.01,
         f"13 dated records plotted. {no_time} records with no time (NULL_TIMESTAMP) "
         "are not plotted. Events minutes apart overlap at this scale. "
         "All data invented.",
         fontsize=7.5, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(OUT)
print(f"Wrote {OUT}")
