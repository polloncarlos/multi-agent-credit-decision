"""Prova da busca: posição da seção do gabarito, acerto@k e sorteio das perguntas.

As 80 perguntas com gabarito ficam em data/perguntas_busca.csv; o notebook 03 usa estas
funções para escolher a busca (40 de ajuste) e para a rodada final (40 finais).
"""

import random

import pandas as pd

from src.norm_chunks import is_inside


# Prova da busca (acerto@k)


def hit_position(
    returned_ids: list[str], target: str, exact: bool = False
) -> int | None:
    """Posição (1 a k) do primeiro trecho do gabarito, ou None.

    Com exact=False vale a seção ou qualquer trecho dentro dela; com exact=True só a
    própria seção (usado quando os trechos de dentro trazem outra regra). O gabarito pode
    ter mais de uma seção separada por ";" quando duas seções dão a mesma resposta;
    acerta se qualquer uma aparecer. Cada trecho devolvido também pode listar várias
    seções separadas por ";" (trecho juntado); acerta se qualquer uma delas bater.
    """
    targets = []
    for one_target in target.split(";"):
        targets.append(one_target.strip())

    for position, returned in enumerate(returned_ids, start=1):
        for section_id in returned.split(";"):
            for one_target in targets:
                if exact:
                    found = section_id == one_target
                else:
                    found = is_inside(section_id, one_target)
                if found:
                    return position
    return None


def hit_rate(positions: list, k: int) -> float:
    """Porcentagem de perguntas com a seção certa até a posição k."""
    hits = 0
    for position in positions:
        if position is not None and position <= k:
            hits += 1
    return 100 * hits / len(positions)


# Sorteio das perguntas


def split_questions(questions: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Sorteia ajuste e final alternando dentro de cada tema (metade para cada lado)."""
    rng = random.Random(seed)
    ordered_ids = []
    for theme in sorted(questions["tema"].unique()):
        theme_ids = list(questions.loc[questions["tema"] == theme, "pergunta_id"])
        rng.shuffle(theme_ids)
        ordered_ids.extend(theme_ids)

    group_of = {}
    for position, question_id in enumerate(ordered_ids):
        if position % 2 == 0:
            group_of[question_id] = "ajuste"
        else:
            group_of[question_id] = "final"

    result = questions.copy()
    result["grupo"] = result["pergunta_id"].map(group_of)
    return result
