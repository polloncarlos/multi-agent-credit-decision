"""Testes da prova da busca (src/norm_eval.py).

Rodar da raiz do projeto: python -m pytest tests
"""

import pandas as pd

from src.norm_eval import hit_position, hit_rate, split_questions

# Prova da busca (acerto@k)


def test_posicao_do_acerto():
    returned = ["II.A.4.c.iii", "II.A.5.d.viii", "II.A.5.d.ix(B)"]
    assert hit_position(returned, "II.A.5.d.ix") == 3
    assert hit_position(returned, "II.A.8") is None


def test_posicao_do_acerto_so_secao_exata():
    returned = ["II.A.2.b.ii(A)(2)", "II.A.2.b.i", "II.A.2.b.ii"]
    assert hit_position(returned, "II.A.2.b.ii") == 1
    assert hit_position(returned, "II.A.2.b.ii", exact=True) == 3
    assert hit_position(returned[:2], "II.A.2.b.ii", exact=True) is None


def test_posicao_do_acerto_com_duas_secoes_no_gabarito():
    target = "Appendix 1.0;II.A.2.e.i(A)"
    assert hit_position(["II.A.2.a.iii", "II.A.2.e.i(A)"], target) == 2
    assert hit_position(["Appendix 1.0", "II.A.2.e.i(A)"], target) == 1
    assert hit_position(["II.A.2.a.iii", "II.A.2.b.ii"], target) is None


def test_posicao_do_acerto_em_trecho_juntado():
    returned = ["II.A.2.b.i", "II.A.2.b.ii(A);II.A.2.b.ii(A)(3);II.A.2.b.ii(A)(3)(c)"]
    assert hit_position(returned, "II.A.2.b.ii(A)(3)(c)") == 2
    assert hit_position(returned, "II.A.2.b.ii(A)(3)", exact=True) == 2
    assert hit_position(returned, "II.A.2.b.ii(B)") is None


def test_taxa_de_acerto_ate_k():
    positions = [1, 4, 2, 5, None]
    assert hit_rate(positions, 1) == 20.0
    assert hit_rate(positions, 3) == 40.0
    assert hit_rate(positions, 5) == 80.0


# Sorteio das perguntas


def test_sorteio_metade_por_tema_e_fixo():
    themes = ["matriz"] * 6 + ["fatores"] * 6 + ["saque"] * 5 + ["seguro"] * 5
    themes = themes + ["compra"] * 6 + ["sem saque"] * 6 + ["segundo"] * 6
    questions = pd.DataFrame({"pergunta_id": range(1, 41), "tema": themes})
    first = split_questions(questions, seed=42)
    second = split_questions(questions, seed=42)

    assert list(first["grupo"]) == list(second["grupo"])
    assert (first["grupo"] == "ajuste").sum() == 20
    for theme in first["tema"].unique():
        groups = first.loc[first["tema"] == theme, "grupo"]
        difference = (groups == "ajuste").sum() - (groups == "final").sum()
        assert abs(difference) <= 1
