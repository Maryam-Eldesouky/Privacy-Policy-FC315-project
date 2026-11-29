"""
Privacy Policy Readability Analysis (Project 3)
Reads policy .txt files + metadata Excel, computes readability metrics,
saves results.csv, summary_by_type.csv and charts.
"""
import re
from pathlib import Path

import pandas as pd
import textstat
import matplotlib.pyplot as plt

BASE = Path(__file__).parent
POLICY_DIR = BASE / "policies"
META_FILE = BASE / "Privacy Policy.xlsx"
CHART_DIR = BASE / "charts"
CHART_DIR.mkdir(exist_ok=True)

WORDS_PER_MIN = 238  # average adult silent reading speed


def norm(s):
    """Lowercase and keep only letters/digits, for matching names."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


# 1) Load metadata
meta = pd.read_excel(META_FILE)
meta.columns = [str(c).strip() for c in meta.columns]
meta["_name"] = meta["Service Name"].map(norm)
meta["_id"] = (meta["ID"].astype(str)
               .str.replace(r"\.0$", "", regex=True)
               .str.lstrip("0"))

# 2) Match each .txt file to a row in the metadata
rows = []
unmatched = []
for f in sorted(POLICY_DIR.glob("*.txt")):
    stem = f.stem
    row = None

    if stem.isdigit():                        # file named 1.txt / 001.txt
        m = meta[meta["_id"] == stem.lstrip("0")]
        if len(m):
            row = m.iloc[0]

    if row is None:                           # file named after the service
        n = norm(stem).replace("privacypolicy", "")
        exact = meta[meta["_name"] == n]      # exact match first
        if len(exact):
            row = exact.iloc[0]
        else:                                 # then partial match
            m = meta[meta["_name"].map(
                lambda x: bool(x) and (x in n or n in x))]
            if len(m):
                row = m.iloc[0]

    if row is None:
        unmatched.append(f.name)
        continue

    text = f.read_text(encoding="utf-8", errors="ignore")
    words = textstat.lexicon_count(text)
    rows.append({
        "id": row["ID"],
        "service": row["Service Name"],
        "service_type": row["Service Type"],
        "language": row.get("Language", ""),
        "file": f.name,
        "words": words,
        "sentences": textstat.sentence_count(text),
        "fk_grade": round(textstat.flesch_kincaid_grade(text), 1),
        "reading_ease": round(textstat.flesch_reading_ease(text), 1),
        "reading_time_min": round(words / WORDS_PER_MIN, 1),
    })

df = pd.DataFrame(rows)
df.to_csv(BASE / "results.csv", index=False)
print(f"Analyzed {len(df)} policies -> results.csv")
if unmatched:
    print("WARNING - files not matched to the Excel sheet:", unmatched)

print("\nExcel rows with NO matching file:")
print(meta[~meta["Service Name"].isin(df["service"])][["ID", "Service Name"]])

# Warn if some policies are not English (textstat is English-only)
lang = df["language"].fillna("").astype(str).str.lower()
non_en = df[(lang != "") & ~lang.str.startswith("en")]
if len(non_en):
    print("WARNING - non-English policies (scores unreliable):",
          list(non_en["service"]))

# 3) Summary statistics
cols = ["words", "fk_grade", "reading_ease", "reading_time_min"]
print("\nOVERALL (mean / median):")
print(df[cols].agg(["mean", "median"]).round(1))

by_type = df.groupby("service_type")[cols].mean().round(1)
by_type["count"] = df.groupby("service_type").size()
by_type.to_csv(BASE / "summary_by_type.csv")
print("\nBY SERVICE TYPE (mean):")
print(by_type)

# 4) Charts
counts = df["service_type"].value_counts()

# Chart 1: reading grade level by service type (n = number of policies)
types = sorted(df["service_type"].unique())
data = [df.loc[df["service_type"] == t, "fk_grade"] for t in types]
labels = [f"{t}\n(n={counts[t]})" for t in types]
plt.figure(figsize=(10, 5.5))
plt.boxplot(data, tick_labels=labels)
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
print("\nTOP 5 LONGEST POLICIES:")
print(df.nlargest(5, "words")[["service", "words", "reading_time_min"]])

print("\nTOP 5 HARDEST TO READ (highest grade level):")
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