"""
Privacy Policy Readability Analysis (Project 3), version 2

Reads policy .txt files + the metadata Excel file, computes length and readability
metrics, and saves results.csv, summary_by_type.csv, charts, and two sensitivity checks.

Changes from version 1
  * Sentence-count sensitivity: many policies contain headings and list items without
    a full stop, which textstat joins into very long "sentences" and so raises the
    grade level. The script now scores every policy twice: "raw" (text as collected)
    and "prep" (a full stop added to lines that have no end punctuation). Both are saved.
  * Texts flagged as not being full policies can be left out in a second summary.
  * Exact file-to-metadata name matching (a partial match is used only if it is unique,
    and a warning is printed).
  * Works with matplotlib 3.8 and 3.9+, and prints the library versions used.
"""
import re
import sys
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path

import pandas as pd
import textstat
import matplotlib
import matplotlib.pyplot as plt

BASE = Path(__file__).parent
POLICY_DIR = BASE / "policies"
META_FILE = BASE / "Privacy Policy.xlsx"
CHART_DIR = BASE / "charts"
CHART_DIR.mkdir(exist_ok=True)

WORDS_PER_MIN = 238          # average adult silent reading speed for non-fiction (Brysbaert, 2019)
USE_PREPARED = False         # False: headline numbers use the text as collected (raw)
                             # True : headline numbers use the full-stop-prepared text
FLAGGED_IDS = ["S01", "S03", "S08", "S24"]   # texts that are not full policies (edit when replaced)


def norm(s):
    """Lowercase and keep only letters/digits, for matching names."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def prepare_text(text):
    """Add a full stop to every non-empty line that does not end in . ! ? : or ;
    so that headings and list items count as separate sentences."""
    out = []
    for line in text.splitlines():
        s = line.rstrip()
        if s.strip() and not re.search(r"[.!?:;]\s*$", s):
            s += "."
        out.append(s)
    return "\n".join(out)


def metrics(text):
    words = textstat.lexicon_count(text)
    return {
        "words": words,
        "sentences": textstat.sentence_count(text),
        "fk_grade": round(textstat.flesch_kincaid_grade(text), 1),
        "reading_ease": round(textstat.flesch_reading_ease(text), 1),
    }


def lib_versions():
    names = ["textstat", "pandas", "matplotlib", "openpyxl"]
    out = {}
    for n in names:
        try:
            out[n] = version(n)
        except PackageNotFoundError:
            out[n] = "unknown"
    out["python"] = sys.version.split()[0]
    return out


# 1) Load metadata
meta = pd.read_excel(META_FILE)
meta.columns = [str(c).strip() for c in meta.columns]
meta["_name"] = meta["Service Name"].map(norm)

# 2) Match each .txt file to a row in the metadata, and score it
rows = []
unmatched = []
for f in sorted(POLICY_DIR.glob("*.txt")):
    n = norm(f.stem).replace("privacypolicy", "")
    exact = meta[meta["_name"] == n]
    if len(exact) == 1:
        row = exact.iloc[0]
    else:
        part = meta[meta["_name"].map(lambda x: bool(x) and (x in n or n in x))]
        if len(part) == 1:
            row = part.iloc[0]
            print(f"WARNING - {f.name} matched by partial name to {row['Service Name']}")
        else:
            unmatched.append(f.name)
            continue

    text = f.read_text(encoding="utf-8", errors="ignore")
    raw = metrics(text)
    prep = metrics(prepare_text(text))
    use = prep if USE_PREPARED else raw
    rows.append({
        "id": row["ID"],
        "service": row["Service Name"],
        "service_type": row["Service Type"],
        "language": row.get("Language", ""),
        "file": f.name,
        "words": use["words"],
        "sentences": use["sentences"],
        "fk_grade": use["fk_grade"],
        "reading_ease": use["reading_ease"],
        "reading_time_min": round(use["words"] / WORDS_PER_MIN, 1),
        "fk_grade_raw": raw["fk_grade"],
        "fk_grade_prep": prep["fk_grade"],
        "reading_ease_raw": raw["reading_ease"],
        "reading_ease_prep": prep["reading_ease"],
        "sentences_raw": raw["sentences"],
        "sentences_prep": prep["sentences"],
        "flagged_text": row["ID"] in FLAGGED_IDS,
    })

df = pd.DataFrame(rows)
df.to_csv(BASE / "results.csv", index=False)
print(f"Analyzed {len(df)} policies -> results.csv  (headline numbers use "
      f"{'prepared' if USE_PREPARED else 'raw'} text)")
if unmatched:
    print("WARNING - files not matched to the Excel sheet:", unmatched)

print("\nExcel rows with NO matching file:")
print(meta[~meta["ID"].isin(df["id"])][["ID", "Service Name"]])

# Warn if some policies are not English (textstat is English-only)
lang = df["language"].fillna("").astype(str).str.lower()
non_en = df[(lang != "") & ~lang.str.startswith("en")]
if len(non_en):
    print("WARNING - non-English policies (scores unreliable):", list(non_en["service"]))

# 3) Summary statistics
cols = ["words", "fk_grade", "reading_ease", "reading_time_min"]
print("\nOVERALL (mean / median):")
print(df[cols].agg(["mean", "median"]).round(1))

by_type = df.groupby("service_type")[cols].mean().round(1)
by_type["count"] = df.groupby("service_type").size()
by_type.to_csv(BASE / "summary_by_type.csv")
print("\nBY SERVICE TYPE (mean):")
print(by_type)

# 3b) Sensitivity check 1: raw text versus full-stop-prepared text
sens = df.groupby("service_type").agg(
    n=("id", "count"),
    fk_raw=("fk_grade_raw", "mean"), fk_prep=("fk_grade_prep", "mean"),
    fre_raw=("reading_ease_raw", "mean"), fre_prep=("reading_ease_prep", "mean")).round(1)
sens["fk_change"] = (sens["fk_prep"] - sens["fk_raw"]).round(1)
sens.to_csv(BASE / "sensitivity_sentence_rule.csv")
print("\nSENSITIVITY - grade level, raw vs prepared text (mean):")
print(f"  overall FK raw {df['fk_grade_raw'].mean():.1f}  prepared {df['fk_grade_prep'].mean():.1f}  "
      f"(median raw {df['fk_grade_raw'].median():.1f}, prepared {df['fk_grade_prep'].median():.1f})")
print(f"  policies still above grade 8 with prepared text: "
      f"{int((df['fk_grade_prep'] > 8).sum())} of {len(df)}")
print(sens)

# 3c) Sensitivity check 2: leave out texts that are not full policies
core = df[~df["flagged_text"]]
if len(core) < len(df):
    by_type_core = core.groupby("service_type")[cols].mean().round(1)
    by_type_core["count"] = core.groupby("service_type").size()
    by_type_core.to_csv(BASE / "summary_by_type_excl_flagged.csv")
    print(f"\nSENSITIVITY - without the {len(df) - len(core)} flagged texts "
          f"(overall mean): words {core['words'].mean():.0f}, FK {core['fk_grade'].mean():.1f}, "
          f"time {core['reading_time_min'].mean():.1f} min")

# 4) Charts
counts = df["service_type"].value_counts()

# Chart 1: reading grade level by service type (n = number of policies)
types = sorted(df["service_type"].unique())
data = [df.loc[df["service_type"] == t, "fk_grade"] for t in types]
labels = [f"{t}\n(n={counts[t]})" for t in types]
plt.figure(figsize=(10, 5.5))
try:
    plt.boxplot(data, tick_labels=labels)      # matplotlib 3.9 and newer
except TypeError:
    plt.boxplot(data, labels=labels)           # matplotlib 3.8 and older
plt.axhline(8, color="red", linestyle="--",
            label="Common recommendation for public text (grade 8)")
plt.ylim(6, 22)
plt.ylabel("Flesch-Kincaid grade level")
plt.title("Privacy policy reading level by service type")
plt.legend(loc="upper right")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.savefig(CHART_DIR / "reading_level_by_type.png", dpi=200)
plt.close()

# Chart 2: average reading time by service type (sorted)
rt = by_type["reading_time_min"].sort_values(ascending=False)
plt.figure(figsize=(10, 5.5))
bars = plt.bar([f"{t}\n(n={counts[t]})" for t in rt.index], rt.values)
plt.bar_label(bars, fmt="%.1f")
plt.ylabel("Average reading time (minutes)")
plt.title("Average time to read a privacy policy")
plt.xticks(rotation=30, ha="right")
plt.tight_layout()
plt.savefig(CHART_DIR / "reading_time_by_type.png", dpi=200)
plt.close()

print("\nCharts saved in charts/")

# 5) Extra: longest / hardest policies, and a histogram of all reading levels
print("\nTOP 5 LONGEST POLICIES (internal use only, do not name in the paper):")
print(df.nlargest(5, "words")[["service", "words", "reading_time_min"]])
print("\nTOP 5 HARDEST TO READ (internal use only, do not name in the paper):")
print(df.nlargest(5, "fk_grade")[["service", "fk_grade", "reading_ease"]])

# Chart 3: distribution of reading levels across all policies
plt.figure(figsize=(8, 5))
plt.hist(df["fk_grade"], bins=10, edgecolor="black")
plt.axvline(8, color="red", linestyle="--",
            label="Common recommendation for public text (grade 8)")
plt.xlabel("Flesch-Kincaid grade level")
plt.ylabel("Number of policies")
plt.title("Distribution of privacy policy reading levels")
plt.ylim(0, 15)
plt.legend()
plt.tight_layout()
plt.savefig(CHART_DIR / "reading_level_histogram.png", dpi=200)
plt.close()
print("Extra chart saved: charts/reading_level_histogram.png")

# 6) Record the versions used, so the run can be reproduced
info = lib_versions()
(BASE / "run_info.txt").write_text(
    "\n".join(f"{k} {v}" for k, v in info.items()) +
    f"\nwords_per_minute {WORDS_PER_MIN}\nheadline_text {'prepared' if USE_PREPARED else 'raw'}\n")
print("\nVersions used:", info)