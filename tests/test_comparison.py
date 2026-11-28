import pandas as pd
import pytest

from eval.comparison import by_model, judge_on_absolute_verdicts, load_verdicts, parse_verdict

MODELS = ["m1", "m2", "m3"]


def test_parse_verdict_kinds():
    assert parse_verdict("B") == ("solo", {"B"})
    assert parse_verdict("A-C") == ("shared", {"A", "C"})
    assert parse_verdict("Empate") == ("tie", {"A", "B", "C"})
    assert parse_verdict("Nenhuma") == ("none", set())
    assert parse_verdict("Nennhuma ") == ("none", set())


def test_parse_verdict_rejects_unknown_values():
    with pytest.raises(SystemExit, match="Unknown"):
        parse_verdict("D")


def make_inputs(verdicts, passed):
    sheet = pd.DataFrame({
        "rodada": range(1, len(verdicts) + 1),
        "modelo_A": [f"answer {r} m1" for r in range(1, len(verdicts) + 1)],
        "modelo_B": [f"answer {r} m2" for r in range(1, len(verdicts) + 1)],
        "modelo_C": [f"answer {r} m3" for r in range(1, len(verdicts) + 1)],
        "vencedor": verdicts, "justificativa": ["ok"] * len(verdicts),
    })
    key = pd.DataFrame({
        "rodada": sheet.rodada, "question_id": [f"q{r}" for r in sheet.rodada], "category": "normal",
        "modelo_A": "m1", "modelo_B": "m2", "modelo_C": "m3",
    })
    runs = pd.DataFrame([
        {"model": m, "question_id": f"q{r}", "answer": f"answer {r} {m}", "passed": passed[r - 1][i],
         "correctness": 2, "faithfulness": 2, "citation": 2}
        for r in sheet.rodada for i, m in enumerate(MODELS)
    ])
    return sheet, key, runs


def test_letters_follow_the_key_and_judge_is_compared():
    sheet, key, runs = make_inputs(["A", "Empate", "Nenhuma"], [(True, True, True), (True, False, True), (False, False, True)])
    answers = load_verdicts(sheet, key, runs)
    table = by_model(answers)
    assert table.loc["m1", "sole_best"] == 1
    assert table.loc["m2", "left_out"] == 1
    absolute = judge_on_absolute_verdicts(answers)
    assert absolute.loc["normal", "human_ok_judge_fail"] == 1
    assert absolute.loc["normal", "human_bad_judge_pass"] == 1
    assert absolute.loc["normal", "agreement"] == pytest.approx(4 / 6)


def test_answer_text_must_match_the_run():
    sheet, key, runs = make_inputs(["A"], [(True, True, True)])
    sheet.loc[0, "modelo_B"] = "something else"
    with pytest.raises(SystemExit, match="differs"):
        load_verdicts(sheet, key, runs)
