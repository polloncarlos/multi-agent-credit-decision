"""Norma em trechos: do PDF do Handbook 4000.1 aos trechos com etiquetas.

Fluxo usado no notebook 03: escolher as páginas (II.A e Apêndice 1.0), cortar em
trechos pelo menor título, montar as etiquetas (secao_id, fonte, vigencia, pagina),
tirar a análise automática (II.A.4), juntar os verbetes do glossário e partir os
trechos longos demais para o modelo de embedding.
"""

import re

import pandas as pd

from src.handbook import _body, pages
from src.norm_search import MAX_TOKENS, MODEL_NAME

VERSION = "update_18"
GLOSSARY_VERSION = "update_18_glossary"
SOURCE_HANDBOOK = "Handbook Update 18"
SOURCE_GLOSSARY = "Glossário Update 18"

ROOT_ID = "II.A"
ROOT_TITLE = "II.A Title II Insured Housing Programs Forward Mortgages"
APPENDIX_ID = "Appendix 1.0"
# Análise automática (II.A.4) e manual (II.A.5), que têm seções gêmeas.
TOTAL_ID = "II.A.4"
MANUAL_ID = "II.A.5"

ROMANS = [
    "i",
    "ii",
    "iii",
    "iv",
    "v",
    "vi",
    "vii",
    "viii",
    "ix",
    "x",
    "xi",
    "xii",
    "xiii",
    "xiv",
    "xv",
    "xvi",
    "xvii",
    "xviii",
    "xix",
    "xx",
    "xxi",
    "xxii",
    "xxiii",
    "xxiv",
    "xxv",
    "xxvi",
    "xxvii",
    "xxviii",
    "xxix",
    "xxx",
]

# Níveis de título abaixo do número (1.): marcador e tipo de sequência.
# O nível 1 ("5. Manual Underwriting of the Borrower") vem do cabeçalho da página.
TITLE_LEVELS = [
    (2, "letter", r"^([a-z])\. "),
    (3, "roman", r"^([ivxl]+)\. "),
    (4, "upper", r"^\(([A-Z])\) "),
    (5, "number", r"^\((\d{1,2})\) "),
    (6, "letter", r"^\(([a-z])\) "),
    (7, "roman", r"^\(([ivxl]+)\) "),
]
FIRST_MARKER = {"letter": "a", "roman": "i", "upper": "A", "number": "1"}
# Nível mais fundo da TITLE_LEVELS, o romano entre parênteses: (i), (ii).
DEEPEST_LEVEL = 7

DATE = r"\((\d{2})/(\d{2})/(\d{4})\)"
DELETED_NOTE = r"\s*\[Text was deleted.*$"
# Etiqueta de produto no fim do nome do verbete, com ou sem "only":
# "(applicable to HECMs only)", "(applicable to Title I)", "(as applies to Chattel...)".
GLOSSARY_LABEL = r"\s*\((?:applicable to|for|as applies to) (.+?)(?: only)?\)$"


# Páginas


def header_lines(page_text: str) -> list[str]:
    """Linhas do cabeçalho de hierarquia da página (antes de 'Handbook 4000.1')."""
    header = []
    for line in page_text.splitlines():
        if line.strip().startswith("Handbook 4000.1"):
            break
        if line.strip():
            header.append(line.strip())
    return header


def ii_a_page_numbers(version: str = VERSION) -> list[int]:
    """Páginas (1-based) da parte II.A, pelo cabeçalho de cada página."""
    numbers = []
    for n, text in enumerate(pages(version), start=1):
        header = header_lines(text)
        is_part_ii = len(header) >= 2 and header[0].startswith("II.")
        if is_part_ii and header[1].startswith("A. Title II"):
            numbers.append(n)
    return numbers


def appendix_page_numbers(version: str = VERSION, name: str = APPENDIX_ID) -> list[int]:
    """Páginas (1-based) de um apêndice, pelo cabeçalho de cada página."""
    numbers = []
    for n, text in enumerate(pages(version), start=1):
        header = header_lines(text)
        if header and header[0].startswith(name):
            numbers.append(n)
    return numbers


def level1_titles(page_numbers: list[int], version: str = VERSION) -> set[str]:
    """Títulos de nível 1 ('5. Manual Underwriting...') lidos do cabeçalho."""
    titles = set()
    all_pages = pages(version)
    for n in page_numbers:
        header = header_lines(all_pages[n - 1])
        if len(header) >= 3:
            titles.add(header[2])
    return titles


def body_lines(
    page_numbers: list[int], version: str = VERSION
) -> list[tuple[int, str]]:
    """Linhas do corpo das páginas, sem cabeçalho e sem linha vazia, com a página."""
    all_pages = pages(version)
    result = []
    for n in page_numbers:
        for line in _body(all_pages[n - 1]).splitlines():
            if line.strip():
                result.append((n, line.strip()))
    return result


# Títulos


def iso_date(text: str) -> str:
    """Primeira data '(MM/DD/AAAA)' do texto em formato AAAA-MM-DD, ou ''."""
    match = re.search(DATE, text)
    if match is None:
        return ""
    month, day, year = match.groups()
    return f"{year}-{month}-{day}"


def clean_title(line: str) -> str:
    """Título sem a nota '[Text was deleted in this section.]'."""
    return re.sub(DELETED_NOTE, "", line).strip()


def next_marker(kind: str, marker: str) -> str:
    """Marcador seguinte na sequência (a → b, 3 → 4, iv → v)."""
    if kind in ("letter", "upper"):
        return chr(ord(marker) + 1)
    if kind == "number":
        return str(int(marker) + 1)
    position = ROMANS.index(marker)
    return ROMANS[position + 1]


def looks_like_title(line: str) -> bool:
    """Linha com cara de título: não termina em pontuação e o texto não começa minúsculo.

    Item de lista no meio do texto ('(1) the seller of the Property;') fica de fora.
    Título pode começar com número ou símbolo ('(D) $100 Down').
    """
    if line[-1] in ".;,:":
        return False
    after_marker = line.split(" ", 1)
    if len(after_marker) < 2:
        return False
    first_char = after_marker[1][0]
    return not first_char.islower()


def is_level1_title(line: str, level1: set[str]) -> bool:
    """True se a linha abre um título de nível 1 do cabeçalho.

    O corpo às vezes traz o título mais curto ('8. Programs and Products') ou com a
    nota '[Text was deleted...]', então a comparação é pelo começo do texto limpo.
    """
    title = clean_title(line)
    if re.match(r"^\d{1,2}\. ", title) is None:
        return False
    for header_title in level1:
        if header_title.startswith(title):
            return True
    return False


def classify_title(
    line: str, next_line: str, state: dict, level1: set[str]
) -> tuple[int, str] | None:
    """Nível e marcador do título, ou None se a linha é texto comum.

    `state` guarda o marcador atual de cada nível. Uma linha só é título se o
    marcador é o próximo da sequência no seu nível, ou o primeiro de um nível novo.
    """
    if is_level1_title(line, level1):
        number = line.split(".")[0]
        return 1, number
    if not looks_like_title(line):
        return None

    has_date = re.search(DATE, line + " " + next_line) is not None
    candidates = []
    for level, kind, pattern in TITLE_LEVELS:
        match = re.match(pattern, line)
        if match is None:
            continue
        if kind == "roman" and match.group(1) not in ROMANS:
            continue
        # O nível 2 (a., b.) sempre traz a data de vigência; o romano (i.) nunca.
        if level == 2 and not has_date and "RESERVED" not in line:
            continue
        if level == 3 and has_date:
            continue
        candidates.append((level, kind, match.group(1)))

    # Primeiro: próximo da sequência num nível já aberto (ex: (h) → (i) letra).
    for level, kind, marker in candidates:
        current = state.get(level)
        if current is not None and marker == next_marker(kind, current):
            return level, marker
    # Depois: primeiro marcador de um nível que ainda não foi aberto (ex: (i) romano).
    for level, kind, marker in candidates:
        if state.get(level) is None and marker == FIRST_MARKER[kind]:
            return level, marker
    return None


def is_title_continuation(raw_title: str, next_line: str) -> bool:
    """True se a linha seguinte é o resto de um título quebrado em duas linhas no PDF.

    Casos do Update 18:
    - nota '[Text was deleted in this' que fecha na linha seguinte ('section.]');
    - etiqueta '(TOTAL)' ou '(Manual)' no fim de uma linha curta ('Grantees (Manual)');
    - data de vigência na linha seguinte ('(11/07/2023)', 'Appraised Value (09/14/2015)');
    - parêntese aberto no título que só fecha na linha seguinte ('Transactions)');
    - título longo que continua numa linha curta sem pontuação ('Transactions').
    """
    if next_line == "":
        return False
    if "[Text was" in raw_title and "]" not in raw_title:
        return True
    if len(next_line.split()) > 8:
        return False
    # A linha seguinte não pode ser outro título ('(A) ...', 'ii. ...').
    if re.match(r"^(\([A-Za-z0-9]{1,5}\)|[a-z]{1,5}\.) ", next_line):
        return False
    if re.search(r"\((TOTAL|Manual)\)$", next_line):
        return True
    if re.search(DATE + r"$", next_line) and len(next_line.split()) <= 6:
        return True
    title = clean_title(raw_title)
    title_has_open_paren = title.count("(") > title.count(")")
    if title_has_open_paren:
        return next_line.endswith(")")
    # Título longo que não fecha em parêntese, seguido de linha curta sem pontuação.
    # 'Definition' é subtítulo dentro do texto, e não resto de título.
    if next_line in ("Definition", "Definitions"):
        return False
    is_long_title = len(title) >= 45 and not title.endswith(")")
    is_short_line = len(next_line.split()) <= 5 and next_line[-1] not in ".;:,"
    return is_long_title and is_short_line and not next_line.startswith("•")


def build_section_id(state: dict) -> str:
    """Identificador da seção a partir dos marcadores abertos (ex: II.A.5.d.ix(B))."""
    section_id = ROOT_ID
    for level in range(1, DEEPEST_LEVEL + 1):
        marker = state.get(level)
        if marker is None:
            continue
        if level <= 3:
            section_id = section_id + "." + marker
        else:
            section_id = section_id + "(" + marker + ")"
    return section_id


# Trechos da II.A


def cut_sections(
    page_numbers: list[int], version: str = VERSION, join_broken_titles: bool = True
) -> list[dict]:
    """Corta as páginas em seções pelo menor título, com caminho, página e vigência.

    Com join_broken_titles=False, o título quebrado em duas linhas não é emendado (o resto
    dele vira texto da seção). Serve só para o notebook mostrar o antes.
    """
    lines = body_lines(page_numbers, version)
    level1 = level1_titles(page_numbers, version)

    state = {}
    titles = {}
    vigencia = ""
    current = {
        "secao_id": ROOT_ID,
        "caminho": [ROOT_TITLE],
        "pagina": page_numbers[0],
        "vigencia": "",
        "linhas": [],
    }
    sections = []
    skip_line = False

    for i, (page_number, line) in enumerate(lines):
        # Linha que já entrou no título anterior (título quebrado em duas linhas).
        if skip_line:
            skip_line = False
            continue
        if i + 1 < len(lines):
            next_line = lines[i + 1][1]
        else:
            next_line = ""
        result = classify_title(line, next_line, state, level1)
        if result is None:
            current["linhas"].append(line)
            continue

        level, marker = result
        title = clean_title(line)
        if join_broken_titles and is_title_continuation(line, next_line):
            title = clean_title(line + " " + next_line)
            skip_line = True
        state[level] = marker
        titles[level] = title
        for deeper in range(level + 1, DEEPEST_LEVEL + 1):
            state.pop(deeper, None)
            titles.pop(deeper, None)
        if level == 1:
            vigencia = ""
        if level == 2:
            vigencia = iso_date(line + " " + next_line)

        sections.append(current)
        caminho = [ROOT_TITLE]
        for open_level in sorted(titles):
            caminho.append(titles[open_level])
        current = {
            "secao_id": build_section_id(state),
            "caminho": caminho,
            "pagina": page_number,
            "vigencia": vigencia,
            "linhas": [],
        }

    sections.append(current)
    return sections


def is_inside(section_id: str, target: str) -> bool:
    """True se a seção é o alvo ou fica dentro dele (II.A.5.d.ix(B) dentro de II.A.5.d.ix)."""
    if section_id == target:
        return True
    return section_id.startswith(target + ".") or section_id.startswith(target + "(")


def drop_empty_sections(sections: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa os títulos sem texto cujo título já aparece no caminho do trecho seguinte."""
    kept = []
    dropped = []
    for i, section in enumerate(sections):
        is_empty = len(section["linhas"]) == 0
        is_last = i + 1 == len(sections)
        if is_empty and not is_last:
            following = sections[i + 1]
            if is_inside(following["secao_id"], section["secao_id"]):
                dropped.append(section)
                continue
        kept.append(section)
    return kept, dropped


def chunk_text(caminho: list[str], linhas: list[str]) -> str:
    """Texto do trecho: caminho de títulos na primeira linha, depois o corpo."""
    path_line = " > ".join(caminho)
    return path_line + "\n" + "\n".join(linhas)


def descendants(sections: list[dict], position: int) -> list[dict]:
    """As subseções que vêm logo depois da seção na posição dada e ficam dentro dela."""
    parent_id = sections[position]["secao_id"]
    found = []
    for section in sections[position + 1 :]:
        if not is_inside(section["secao_id"], parent_id):
            break
        found.append(section)
    return found


def group_lines(parent: dict, children: list[dict]) -> list[str]:
    """Corpo do trecho juntado: texto da seção e, de cada subseção, os títulos e o texto.

    Cada título entra uma vez só, na primeira subseção que passa por ele.
    """
    lines = list(parent["linhas"])
    parent_depth = len(parent["caminho"])
    written_titles = set()
    for child in children:
        for depth in range(parent_depth, len(child["caminho"])):
            title_path = tuple(child["caminho"][: depth + 1])
            if title_path not in written_titles:
                written_titles.add(title_path)
                lines.append(child["caminho"][depth])
        lines.extend(child["linhas"])
    return lines


def merge_small_sections(
    sections: list[dict], tokenizer, max_tokens: int = MAX_TOKENS
) -> list[dict]:
    """Junta cada seção com todas as suas subseções num trecho só, se couber no limite.

    Vai de cima para baixo. Se a seção e tudo o que está dentro dela cabem em max_tokens,
    viram um trecho (a chave "secoes" lista todas as seções dele). Se não cabem, a seção
    fica sozinha e as subseções são avaliadas do mesmo jeito. Recebe as seções de
    cut_sections, com os títulos sem texto, e no fim aplica drop_empty_sections.
    """
    merged = []
    absorbed = set()
    for position, section in enumerate(sections):
        if section["secao_id"] in absorbed:
            continue
        children = descendants(sections, position)
        if children:
            lines = group_lines(section, children)
            text = chunk_text(section["caminho"], lines)
            if count_tokens([text], tokenizer)[0] <= max_tokens:
                ids = [section["secao_id"]]
                dates = [section["vigencia"]]
                for child in children:
                    absorbed.add(child["secao_id"])
                    ids.append(child["secao_id"])
                    dates.append(child["vigencia"])
                group = dict(section)
                group["linhas"] = lines
                group["secoes"] = ids
                group["vigencia"] = max(dates)
                merged.append(group)
                continue
        alone = dict(section)
        alone["secoes"] = [section["secao_id"]]
        merged.append(alone)
    kept, _ = drop_empty_sections(merged)
    return kept


def sections_to_frame(
    sections: list[dict], source: str = SOURCE_HANDBOOK
) -> pd.DataFrame:
    """Tabela de trechos com as etiquetas e o texto.

    A coluna "secoes" lista, separadas por ";", as seções que o trecho contém (mais de uma
    quando ele foi juntado por merge_small_sections).
    """
    rows = []
    for section in sections:
        if "secoes" in section:
            section_list = ";".join(section["secoes"])
        else:
            section_list = section["secao_id"]
        rows.append(
            {
                "secao_id": section["secao_id"],
                "secoes": section_list,
                "fonte": source,
                "vigencia": section["vigencia"],
                "pagina": section["pagina"],
                "texto": chunk_text(section["caminho"], section["linhas"]),
            }
        )
    return pd.DataFrame(rows)


def appendix_section(version: str = VERSION, name: str = APPENDIX_ID) -> dict:
    """O apêndice inteiro como uma seção só (ele não usa os marcadores a., (A))."""
    numbers = appendix_page_numbers(version, name)
    lines = body_lines(numbers, version)
    title = clean_title(lines[0][1])
    body = []
    for _, line in lines[1:]:
        body.append(line)
    return {
        "secao_id": name,
        "caminho": [title],
        "pagina": numbers[0],
        "vigencia": iso_date(title),
        "linhas": body,
    }


# Seções gêmeas: a mesma regra para a análise automática (II.A.4) e a manual (II.A.5)


def twin_key(text: str) -> str:
    """Texto do trecho sem o caminho, sem as etiquetas (TOTAL)/(Manual) e sem espaços."""
    lines = text.split("\n")[1:]
    body = "".join(lines)
    body = re.sub(r"\((?:TOTAL|Manual)\)", "", body)
    return re.sub(r"\s+", "", body)


def twin_sections(chunks: pd.DataFrame) -> dict[str, str]:
    """Seção da II.A.4 com o mesmo texto de uma seção da II.A.5 (gêmea automática: manual).

    Usa os trechos antes do corte por tamanho, um por seção. As quebras de linha mudam
    entre as duas versões, por isso a comparação ignora os espaços.
    """
    manual_by_key = {}
    for _, row in chunks.iterrows():
        if is_inside(row["secao_id"], MANUAL_ID):
            key = twin_key(row["texto"])
            if key != "":
                manual_by_key[key] = row["secao_id"]

    twins = {}
    for _, row in chunks.iterrows():
        if is_inside(row["secao_id"], TOTAL_ID):
            key = twin_key(row["texto"])
            if key in manual_by_key:
                twins[row["secao_id"]] = manual_by_key[key]
    return twins


def drop_total_sections(sections: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa as seções da análise automática (II.A.4), fora do escopo do agente.

    O agente decide pedidos em análise manual, então a II.A.4 sai do índice e o resto da
    II.A fica. Devolve (ficam, saem).
    """
    kept = []
    dropped = []
    for section in sections:
        if is_inside(section["secao_id"], TOTAL_ID):
            dropped.append(section)
        else:
            kept.append(section)
    return kept, dropped


# Glossário


def glossary_page_numbers(version: str = GLOSSARY_VERSION) -> list[int]:
    """Páginas dos verbetes (antes da lista de siglas, que fica fora)."""
    numbers = []
    for n, text in enumerate(pages(version), start=1):
        header = header_lines(text)
        if len(header) >= 2 and header[1] == "Acronyms":
            break
        numbers.append(n)
    return numbers


def plain(text: str) -> str:
    """Texto com apóstrofo reto (o PDF mistura ’ e ')."""
    return text.replace("’", "'")


def term_core(term: str) -> str:
    """Nome do termo até o primeiro parêntese (sem sigla nem etiqueta de produto)."""
    position = term.find(" (")
    if position == -1:
        return plain(term).strip()
    return plain(term[:position]).strip()


def product_label(line: str) -> str:
    """Produto da etiqueta no nome do verbete ('HECMs', 'Title I'), ou '' se não tem."""
    match = re.search(GLOSSARY_LABEL, line)
    if match is None:
        return ""
    return match.group(1)


def is_title_case(line: str) -> bool:
    """True se a maioria das palavras com mais de 3 letras começa maiúscula."""
    long_words = []
    for word in line.split():
        if len(word) > 3:
            long_words.append(word)
    if not long_words:
        return True
    capitalized = 0
    for word in long_words:
        if word[0].isupper():
            capitalized += 1
    return capitalized / len(long_words) >= 0.6


def is_term_line(line: str, previous: str, following: str) -> bool:
    """Linha que abre um verbete: curta, depois de linha vazia, com cara de nome.

    Conta como nome se o termo se repete na definição ou se a linha é Title Case
    (pega plural e remissão, como 'Short Sales' seguido de 'See Pre-Foreclosure Sales').
    """
    if previous != "" or len(line) > 80 or len(line) <= 3:
        return False
    if line[-1] in ".;,:":
        return False
    if not (line[0].isupper() or line[0].isdigit()):
        return False
    core = term_core(line)
    if core == "":
        return False
    return core in plain(following) or is_title_case(line)


def glossary_entries(version: str = GLOSSARY_VERSION) -> list[dict]:
    """Verbetes do glossário: termo, etiqueta de produto, página e linhas da definição."""
    all_pages = pages(version)
    lines = []
    started = False
    for n in glossary_page_numbers(version):
        # Linha vazia no começo da página: o verbete pode abrir logo depois do cabeçalho.
        lines.append((n, ""))
        for line in _body(all_pages[n - 1]).splitlines():
            # Na página 1, os verbetes começam depois do título "GLOSSARY".
            if line.strip() == "GLOSSARY":
                started = True
                continue
            if started:
                lines.append((n, line.strip()))

    entries = []
    current = None
    for i, (page_number, line) in enumerate(lines):
        if i > 0:
            previous = lines[i - 1][1]
        else:
            previous = ""
        following = ""
        for _, text in lines[i + 1 : i + 4]:
            following = following + " " + text
        if is_term_line(line, previous, following):
            if current is not None:
                entries.append(current)
            current = {
                "termo": re.sub(GLOSSARY_LABEL, "", line).strip(),
                "etiqueta": product_label(line),
                "pagina": page_number,
                "linhas": [],
            }
            continue
        is_letter_heading = len(line) <= 3
        if current is not None and line != "" and not is_letter_heading:
            current["linhas"].append(line)
    if current is not None:
        entries.append(current)
    return entries


def keep_glossary_entry(entry: dict, ii_a_text: str) -> bool:
    """Fica o verbete citado na II.A e sem etiqueta de outro produto (Title II fica)."""
    label = entry["etiqueta"]
    other_product = label != "" and "Title II" not in label and "203(k)" not in label
    if other_product:
        return False
    return term_core(entry["termo"]) in plain(ii_a_text)


def glossary_to_frame(entries: list[dict]) -> pd.DataFrame:
    """Tabela de trechos do glossário, um verbete por trecho."""
    rows = []
    for entry in entries:
        rows.append(
            {
                "secao_id": "Glossário: " + entry["termo"],
                "secoes": "Glossário: " + entry["termo"],
                "fonte": SOURCE_GLOSSARY,
                "vigencia": "",
                "pagina": entry["pagina"],
                "texto": entry["termo"] + "\n" + "\n".join(entry["linhas"]),
            }
        )
    return pd.DataFrame(rows)


# Tamanho em tokens e corte dos trechos longos


def load_tokenizer(model_name: str = MODEL_NAME):
    """Tokenizador do modelo (o mesmo que o modelo usa para contar o limite)."""
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_name)


def count_tokens(texts: list[str], tokenizer) -> list[int]:
    """Quantidade de tokens de cada texto, contando os tokens especiais do modelo."""
    counts = []
    for text in texts:
        ids = tokenizer(text, add_special_tokens=True)["input_ids"]
        counts.append(len(ids))
    return counts


def paragraphs(lines: list[str]) -> list[list[str]]:
    """Agrupa as linhas em parágrafos: quebra depois de linha que termina em . ou :."""
    groups = []
    current = []
    for line in lines:
        current.append(line)
        if line.endswith(".") or line.endswith(":"):
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def split_text(text: str, tokenizer, max_tokens: int = MAX_TOKENS) -> list[str]:
    """Parte um trecho longo por parágrafo; cada pedaço repete o caminho de títulos."""
    lines = text.split("\n")
    path_line = lines[0]

    # Parágrafo que sozinho passa do limite (tabela sem ponto final) vira linha a linha.
    units = []
    for paragraph in paragraphs(lines[1:]):
        paragraph_text = path_line + "\n" + "\n".join(paragraph)
        if count_tokens([paragraph_text], tokenizer)[0] > max_tokens:
            for line in paragraph:
                units.append([line])
        else:
            units.append(paragraph)

    pieces = []
    current = []
    for paragraph in units:
        candidate = current + paragraph
        candidate_text = path_line + "\n" + "\n".join(candidate)
        if current and count_tokens([candidate_text], tokenizer)[0] > max_tokens:
            pieces.append(path_line + "\n" + "\n".join(current))
            current = list(paragraph)
        else:
            current = candidate
    if current:
        pieces.append(path_line + "\n" + "\n".join(current))
    return pieces


def split_long_chunks(
    chunks: pd.DataFrame, tokenizer, max_tokens: int = MAX_TOKENS
) -> pd.DataFrame:
    """Troca cada trecho acima do limite pelos seus pedaços, que herdam as etiquetas."""
    rows = []
    for _, row in chunks.iterrows():
        size = count_tokens([row["texto"]], tokenizer)[0]
        if size <= max_tokens:
            rows.append(row.to_dict())
            continue
        for piece in split_text(row["texto"], tokenizer, max_tokens):
            new_row = row.to_dict()
            new_row["texto"] = piece
            rows.append(new_row)
    return pd.DataFrame(rows).reset_index(drop=True)


def add_chunk_ids(chunks: pd.DataFrame) -> pd.DataFrame:
    """Coluna trecho_id única (t0001, t0002...), usada como id no Chroma."""
    result = chunks.reset_index(drop=True).copy()
    ids = []
    for position in range(len(result)):
        ids.append(f"t{position + 1:04d}")
    result.insert(0, "trecho_id", ids)
    return result
