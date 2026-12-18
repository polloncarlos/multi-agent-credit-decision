"""Testes da divisão do Handbook em trechos (src/norm_chunks.py).

Sem PDF e sem modelo. Rodar da raiz do projeto: python -m pytest tests
"""

import pandas as pd

from src.norm_chunks import (
    build_section_id,
    classify_title,
    drop_empty_sections,
    drop_total_sections,
    is_inside,
    is_term_line,
    is_title_continuation,
    iso_date,
    keep_glossary_entry,
    looks_like_title,
    merge_small_sections,
    next_marker,
    paragraphs,
    product_label,
    split_text,
    term_core,
    twin_sections,
)

LEVEL1 = {
    "5. Manual Underwriting of the Borrower",
    "8. Programs and Products - Refinances (11/10/2026)",
}


def word_tokenizer(text, add_special_tokens=True):
    """Tokenizador falso: cada palavra é um token."""
    return {"input_ids": text.split()}


# Títulos


def test_data_de_vigencia():
    assert iso_date("a. Applications and Disclosures (11/10/2026)") == "2026-11-10"
    assert iso_date("RESERVED FOR FUTURE USE") == ""


def test_proximo_marcador():
    assert next_marker("letter", "h") == "i"
    assert next_marker("number", "9") == "10"
    assert next_marker("roman", "iv") == "v"
    assert next_marker("upper", "B") == "C"


def test_item_de_lista_nao_e_titulo():
    assert not looks_like_title("(1) the seller of the Property;")
    assert not looks_like_title("(A) A Construction Rider to the Note.")


def test_titulo_pode_comecar_com_simbolo():
    assert looks_like_title("(D) $100 Down")
    assert looks_like_title("(C) Reserves (Manual)")


def test_nivel_1_pelo_comeco_do_cabecalho():
    line = "8. Programs and Products"
    assert classify_title(line, "", {}, LEVEL1) == (1, "8")


def test_nivel_1_com_nota_de_texto_apagado():
    line = "5. Manual Underwriting of the Borrower [Text was deleted in this section.]"
    assert classify_title(line, "", {}, LEVEL1) == (1, "5")


def test_nivel_2_exige_data():
    state = {1: "5", 2: "b"}
    with_date = "c. Asset Requirements (Manual) (11/10/2026)"
    assert classify_title(with_date, "", state, LEVEL1) == (2, "c")
    assert classify_title("c. Asset Requirements", "", state, LEVEL1) is None


def test_romano_i_depois_de_letra_com_data():
    state = {1: "5", 2: "a"}
    assert classify_title("i. Overview", "", state, LEVEL1) == (3, "i")


def test_letra_i_depois_de_h():
    state = {1: "5", 2: "c", 3: "iii", 4: "B", 5: "4", 6: "h"}
    line = "(i) Interested Party Contributions on the Closing Disclosure"
    assert classify_title(line, "", state, LEVEL1) == (6, "i")


def test_romano_i_logo_depois_da_letra_i():
    state = {1: "8", 2: "d", 3: "v", 4: "C", 5: "4", 6: "i"}
    assert classify_title("(i) Standard", "", state, LEVEL1) == (7, "i")


def test_fora_da_sequencia_vira_texto():
    state = {1: "5", 2: "d", 3: "ix", 4: "C"}
    assert classify_title("(F) Residual Income", "", state, LEVEL1) is None


def test_resto_do_titulo_na_linha_seguinte():
    titulo = "(1) Secondary Financing Provided by Governmental Entities and HOPE"
    assert is_title_continuation(titulo, "Grantees (Manual)")
    assert is_title_continuation("ii. Source Requirements", "(TOTAL)")
    aberto = "i. Limitations Based on Borrower's Credit Score (Applies to All"
    assert is_title_continuation(aberto, "Transactions)")


def test_resto_do_titulo_longo_data_e_nota_apagada():
    longo = "(2) Maximum LTV for Identity-of-Interest and Tenant/Landlord"
    assert is_title_continuation(longo, "Transactions")
    assert is_title_continuation("h. Single Family Mortgage Insurance", "(11/07/2023)")
    nota = "(4) General Information [Text was"
    assert is_title_continuation(nota, "deleted in this section.]")


def test_texto_ou_outro_titulo_nao_e_resto_do_titulo():
    titulo = "(C) Reserves (Manual)"
    assert not is_title_continuation(titulo, "Reserves are the sum of the Borrower's")
    assert not is_title_continuation(titulo, "(A) Required Documentation (Manual)")
    assert not is_title_continuation(titulo, "")
    # Título curto seguido de subtítulo do texto ('Definition') não é emenda.
    assert not is_title_continuation("(vii) Authentication", "Definition")
    fechado = (
        "(B) Inspection Requirements (By Construction Status at Time of Appraisal)"
    )
    assert not is_title_continuation(fechado, "Inspection Requirements")


def test_identificador_da_secao():
    state = {1: "5", 2: "d", 3: "ix", 4: "B"}
    assert build_section_id(state) == "II.A.5.d.ix(B)"


# Trechos da II.A


def test_dentro_da_secao():
    assert is_inside("II.A.5.d.ix(B)", "II.A.5.d.ix")
    assert is_inside("II.A.5.d.ix", "II.A.5.d.ix")
    assert is_inside("II.A.5.d.ix.x", "II.A.5.d.ix")


def test_prefixo_sem_fronteira_nao_conta():
    assert not is_inside("II.A.5.d.ix", "II.A.5.d.i")
    assert not is_inside("II.A.5.d.viii", "II.A.5.d.ix")


def test_titulo_vazio_com_filho_sai():
    sections = [
        {"secao_id": "II.A.5.d", "linhas": []},
        {"secao_id": "II.A.5.d.i", "linhas": ["texto"]},
    ]
    kept, dropped = drop_empty_sections(sections)
    assert [s["secao_id"] for s in kept] == ["II.A.5.d.i"]
    assert len(dropped) == 1


def test_titulo_vazio_sem_filho_fica():
    sections = [
        {"secao_id": "II.A.5.d", "linhas": []},
        {"secao_id": "II.A.5.e", "linhas": ["texto"]},
    ]
    kept, dropped = drop_empty_sections(sections)
    assert len(kept) == 2
    assert dropped == []


def section(secao_id, caminho, linhas, vigencia=""):
    """Seção no formato de cut_sections, para os testes."""
    return {
        "secao_id": secao_id,
        "caminho": caminho,
        "pagina": 1,
        "vigencia": vigencia,
        "linhas": linhas,
    }


def test_secao_e_subsecoes_pequenas_viram_um_trecho():
    sections = [
        section("X", ["x Teto"], []),
        section("X(a)", ["x Teto", "(a) LTV"], ["LTV de 97,75."]),
        section("X(b)", ["x Teto", "(b) CLTV"], ["CLTV de 97,75."]),
        section("Y", ["y Outra"], ["Outra regra."]),
    ]
    merged = merge_small_sections(sections, word_tokenizer, max_tokens=50)
    assert [s["secao_id"] for s in merged] == ["X", "Y"]
    assert merged[0]["secoes"] == ["X", "X(a)", "X(b)"]
    assert merged[0]["linhas"] == [
        "(a) LTV",
        "LTV de 97,75.",
        "(b) CLTV",
        "CLTV de 97,75.",
    ]
    assert merged[1]["secoes"] == ["Y"]


def test_grupo_grande_demais_desce_um_nivel():
    longo = ["palavra " * 30]
    sections = [
        section("X", ["x"], []),
        section("X(a)", ["x", "(a)"], longo),
        section("X(b)", ["x", "(b)"], []),
        section("X(b)(1)", ["x", "(b)", "(1)"], ["um."]),
        section("X(b)(2)", ["x", "(b)", "(2)"], ["dois."]),
    ]
    merged = merge_small_sections(sections, word_tokenizer, max_tokens=20)
    # X inteira não cabe; X(a) fica sozinha, X(b) junta os dois filhos e X (vazia) sai.
    assert [s["secao_id"] for s in merged] == ["X(a)", "X(b)"]
    assert merged[1]["secoes"] == ["X(b)", "X(b)(1)", "X(b)(2)"]


def test_titulo_repetido_em_ramos_diferentes_entra_nos_dois():
    sections = [
        section("X", ["x"], []),
        section("X(1)", ["x", "(1) Um"], []),
        section("X(1)(a)", ["x", "(1) Um", "(a) Definition"], ["def um."]),
        section("X(2)", ["x", "(2) Dois"], []),
        section("X(2)(a)", ["x", "(2) Dois", "(a) Definition"], ["def dois."]),
    ]
    merged = merge_small_sections(sections, word_tokenizer, max_tokens=50)
    assert merged[0]["linhas"].count("(a) Definition") == 2


# Seções gêmeas: a mesma regra para a análise automática (II.A.4) e a manual (II.A.5)


def test_secoes_gemeas_total_e_manual():
    chunks = pd.DataFrame(
        {
            "secao_id": [
                "II.A.4.d.iii(J)",
                "II.A.5.c.iii(J)",
                "II.A.4.b.ii",
                "II.A.5.a.i",
            ],
            "texto": [
                "caminho TOTAL\nSecondary Financing (TOTAL) refers to the FHA-\ninsured loan.",
                "caminho Manual\nSecondary Financing (Manual) refers to the FHA-insured\nloan.",
                "caminho\nRegra só da análise automática.",
                "caminho\nOutra regra da análise manual.",
            ],
        }
    )
    assert twin_sections(chunks) == {"II.A.4.d.iii(J)": "II.A.5.c.iii(J)"}


def test_tira_so_as_secoes_da_analise_automatica():
    ids = ["II.A.3.b", "II.A.4", "II.A.4.b.ii(A)", "II.A.40", "II.A.5.a.i"]
    sections = []
    for secao_id in ids:
        sections.append({"secao_id": secao_id})
    kept, dropped = drop_total_sections(sections)
    assert [s["secao_id"] for s in kept] == ["II.A.3.b", "II.A.40", "II.A.5.a.i"]
    assert [s["secao_id"] for s in dropped] == ["II.A.4", "II.A.4.b.ii(A)"]


# Glossário


def test_nome_do_termo_sem_sigla_e_etiqueta():
    assert term_core("Accessory Dwelling Unit (ADU)") == "Accessory Dwelling Unit"
    assert term_core("Adjusted Value (not for 203(k) Mortgages)") == "Adjusted Value"


def test_etiqueta_de_produto_com_e_sem_only():
    assert product_label("Compensating Factors (applicable to HECMs only)") == "HECMs"
    assert product_label("Borrower (applicable to Title I)") == "Title I"
    assert product_label("Borrower (applicable to Title II)") == "Title II"
    long_name = (
        "Manufactured Home Improvement Loan (as applies to Real Estate for Title I)"
    )
    assert product_label(long_name) == "Real Estate for Title I"
    assert product_label("Adjusted Value (not for 203(k) Mortgages)") == ""
    assert product_label("Minimum Required Investment (MRI)") == ""


def test_linha_de_termo():
    following = "An Accessory Dwelling Unit (ADU) refers to a single habitable"
    assert is_term_line("Accessory Dwelling Unit (ADU)", "", following)
    assert not is_term_line("Accessory Dwelling Unit (ADU)", "texto", following)
    assert not is_term_line("• not the spouse of a Borrower; and", "", "x")


def test_verbete_fica_se_citado_na_ii_a_e_sem_outro_produto():
    texto_ii_a = (
        "The Borrower must show Compensating Factors and the Accessory Dwelling Unit."
    )
    citado = {"termo": "Accessory Dwelling Unit (ADU)", "etiqueta": ""}
    nao_citado = {"termo": "Minimum Required Investment (MRI)", "etiqueta": ""}
    hecm = {
        "termo": "Compensating Factors (applicable to HECMs only)",
        "etiqueta": "HECMs",
    }
    title_ii = {"termo": "Borrower (applicable to Title II)", "etiqueta": "Title II"}
    title_i = {"termo": "Borrower (applicable to Title I)", "etiqueta": "Title I"}
    assert keep_glossary_entry(citado, texto_ii_a)
    assert not keep_glossary_entry(nao_citado, texto_ii_a)
    assert not keep_glossary_entry(hecm, texto_ii_a)
    assert keep_glossary_entry(title_ii, texto_ii_a)
    assert not keep_glossary_entry(title_i, texto_ii_a)


# Tamanho em tokens e corte dos trechos longos


def test_paragrafos_quebram_no_ponto():
    lines = ["Primeira frase que", "continua aqui.", "Segunda frase."]
    assert paragraphs(lines) == [
        ["Primeira frase que", "continua aqui."],
        ["Segunda frase."],
    ]


def test_pedacos_respeitam_limite_e_repetem_caminho():
    text = "II.A > x\n" + "\n".join(["um dois tres quatro."] * 10)
    pieces = split_text(text, word_tokenizer, max_tokens=12)
    assert len(pieces) > 1
    for piece in pieces:
        assert piece.startswith("II.A > x\n")
        assert len(piece.split()) <= 12
