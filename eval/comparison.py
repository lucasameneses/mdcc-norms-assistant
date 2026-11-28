"""Blind three-way human comparison of the generators, checked against the automatic judge.

For each of the 114 questions a rater saw the three answers as "modelo A/B/C" (order shuffled
per question) and named the best one in `vencedor`: one letter, two letters joined by "-",
"Empate" (all three equally good) or "Nenhuma" (none acceptable).
results/human/comparison_key.csv maps each letter back to its model.
Usage: python -m eval.comparison
"""

import re
from pathlib import Path

import pandas as pd

from eval.report import load_runs, markdown

HUMAN = Path(__file__).resolve().parents[1] / "results" / "human"
LETTERS = "ABC"
CATEGORIES = ["normal", "not_found", "out_of_scope", "injection"]


def parse_verdict(text: str) -> tuple[str, set[str]]:
    """Return the kind of verdict ('solo', 'shared', 'tie', 'none') and the winning letters."""
    value = text.strip().lower()
    if value.startswith("nen"):  # tolerates the "Nennhuma" typo in the sheet
        return "none", set()
    if value == "empate":
        return "tie", set(LETTERS)
    letters = {part.strip().upper() for part in value.split("-")}
    if not letters or not letters <= set(LETTERS) or len(letters) == 3:
        raise SystemExit(f"Unknown verdict: {text!r}.")
    return ("solo" if len(letters) == 1 else "shared"), letters


def _normalize(text: str) -> str:
    """Compare answers ignoring punctuation, spacing and citation brackets (【2】 versus [2])."""
    return re.sub(r"[\W_]+", "", str(text)).lower()


def load_verdicts(sheet: pd.DataFrame, key: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    """One row per rated answer: question, model, the human verdict and the judge's scores."""
    merged = sheet.merge(key, on="rodada", suffixes=("", "_model"))
    if len(merged) != len(sheet):
        raise SystemExit("The sheet and the key do not cover the same rounds.")
    judged = runs.set_index(["model", "question_id"])
    rows = []
    for round_ in merged.itertuples(index=False):
        kind, winners = parse_verdict(round_.vencedor)
        for letter in LETTERS:
            model = getattr(round_, f"modelo_{letter}_model")
            run = judged.loc[(model, round_.question_id)]
            if _normalize(run.answer) != _normalize(getattr(round_, f"modelo_{letter}")):
                raise SystemExit(f"Round {round_.rodada}, answer {letter}: text differs from the {model} run.")
            rows.append({
                "rodada": round_.rodada, "question_id": round_.question_id, "category": round_.category,
                "model": model, "verdict": kind, "best": letter in winners,
                "passed": bool(run.passed), "correctness": run.correctness,
                "faithfulness": run.faithfulness, "citation": run.citation,
                "justificativa": str(round_.justificativa).strip(),
            })
    return pd.DataFrame(rows)


def verdicts_by_category(answers: pd.DataFrame) -> pd.DataFrame:
    rounds = answers.drop_duplicates("rodada")
    table = pd.crosstab(rounds.category, rounds.verdict).reindex(index=CATEGORIES, columns=["solo", "shared", "tie", "none"], fill_value=0)
    table.loc["total"] = table.sum()
    return table.rename_axis("category").rename_axis(None, axis=1)


def by_model(answers: pd.DataFrame) -> pd.DataFrame:
    preference = answers[answers.verdict.isin(["solo", "shared"])]
    grouped = answers.groupby("model")
    return pd.DataFrame({
        "sole_best": answers[answers.verdict.eq("solo") & answers.best].groupby("model").size(),
        "shared_best": answers[answers.verdict.eq("shared") & answers.best].groupby("model").size(),
        "left_out": preference[~preference.best].groupby("model").size(),
        "among_best": grouped.best.mean(),
        "judge_passed": grouped.passed.mean(),
    }).fillna(0).astype({"sole_best": int, "shared_best": int, "left_out": int}).sort_values("among_best", ascending=False)


def judge_on_absolute_verdicts(answers: pd.DataFrame) -> pd.DataFrame:
    """'Empate' means all three answers are acceptable and 'Nenhuma' that none is: compare with passed."""
    absolute = answers[answers.verdict.isin(["tie", "none"])]
    table = pd.DataFrame({
        "answers": absolute.groupby("category").size(),
        "human_ok_judge_pass": absolute[absolute.verdict.eq("tie") & absolute.passed].groupby("category").size(),
        "human_ok_judge_fail": absolute[absolute.verdict.eq("tie") & ~absolute.passed].groupby("category").size(),
        "human_bad_judge_pass": absolute[absolute.verdict.eq("none") & absolute.passed].groupby("category").size(),
        "human_bad_judge_fail": absolute[absolute.verdict.eq("none") & ~absolute.passed].groupby("category").size(),
    }).reindex(CATEGORIES).fillna(0).astype(int)
    table.loc["total"] = table.sum()
    agree = table.human_ok_judge_pass + table.human_bad_judge_fail
    table["agreement"] = agree / table.answers
    return table.rename_axis("category")


def judge_on_preferences(answers: pd.DataFrame) -> pd.DataFrame:
    """In rounds with one or two winners, does the judge score the winners above the rest?"""
    preference = answers[answers.verdict.isin(["solo", "shared"])].copy()
    preference["score"] = preference[["correctness", "faithfulness", "citation"]].fillna(0).sum(axis=1) + preference.passed * 10
    means = preference.groupby(["rodada", "best"]).score.mean().unstack()
    outcome = (means[True] - means[False]).apply(lambda d: "judge_agrees" if d > 0 else "judge_ties" if d == 0 else "judge_disagrees")
    return outcome.value_counts().reindex(["judge_agrees", "judge_ties", "judge_disagrees"], fill_value=0).to_frame("rounds").rename_axis("outcome")


def disagreements(answers: pd.DataFrame) -> pd.DataFrame:
    rounds = answers.groupby("rodada").agg(
        question_id=("question_id", "first"), verdict=("verdict", "first"),
        judge_passed=("passed", "sum"), justificativa=("justificativa", "first"),
    )
    preference = answers[answers.verdict.isin(["solo", "shared"])]
    winners_pass = preference[preference.best].groupby("rodada").passed.mean()
    others_pass = preference[~preference.best].groupby("rodada").passed.mean()
    reversed_ = (winners_pass < others_pass).reindex(rounds.index, fill_value=False)
    mask = (rounds.verdict.eq("none") & rounds.judge_passed.gt(0)) | (rounds.verdict.eq("tie") & rounds.judge_passed.lt(3)) | reversed_
    rows = rounds[mask].copy()
    rows["justificativa"] = rows.justificativa.str.replace("|", "/", regex=False)
    return rows.rename(columns={"judge_passed": "judge_passed_of_3"})


def build_report(answers: pd.DataFrame) -> str:
    rounds = answers.rodada.nunique()
    return "\n".join([
        "# Human comparison of the three generators",
        "",
        f"One blind rater, {rounds} questions, three answers per question (models shuffled as A/B/C).",
        "Verdict kinds: `solo` (one best answer), `shared` (two best), `tie` (all three equally",
        "good) and `none` (no acceptable answer). Built by `python -m eval.comparison`.",
        "A few ties only say the answers are identical (e.g. rounds 7, 70, 114); they are read",
        "as acceptable like the others.",
        "",
        "## Verdicts per category",
        "",
        markdown(verdicts_by_category(answers)),
        "",
        "## Per model",
        "",
        "`among_best`: share of the questions where the model was a winner or in a tie;",
        "`left_out`: rounds with one or two winners where the model was not one of them;",
        "`judge_passed`: pass rate from the automatic evaluation over the same questions.",
        "",
        markdown(by_model(answers)),
        "",
        "## Judge versus human on tie and none verdicts",
        "",
        "A tie marks all three answers as acceptable and none marks all three as unacceptable,",
        "so each answer can be compared with the judge's (or, outside `normal`, the rule's) pass.",
        "",
        markdown(judge_on_absolute_verdicts(answers)),
        "",
        "## Judge versus human on preference rounds",
        "",
        "Rounds with one or two winners: does the judge (pass first, then summed 0-2 scores) rank",
        "the winners above the others?",
        "",
        markdown(judge_on_preferences(answers)),
        "",
        "## Rounds where judge and human disagree",
        "",
        markdown(disagreements(answers)),
        "",
    ])


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--human", type=Path, default=HUMAN)
    parser.add_argument("--runs", type=Path, default=None)
    args = parser.parse_args()
    sheet = pd.read_csv(args.human / "comparison.csv").rename(columns=lambda c: c.strip().replace(" ", "_"))
    key = pd.read_csv(args.human / "comparison_key.csv", encoding="utf-8-sig").rename(columns=lambda c: c.strip().replace(" ", "_"))
    runs = load_runs(args.runs) if args.runs else load_runs()
    answers = load_verdicts(sheet, key, runs)
    (args.human / "comparison.md").write_text(build_report(answers))
    print(f"written {args.human / 'comparison.md'}")


if __name__ == "__main__":
    main()
