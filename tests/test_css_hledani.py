"""Akceptační test C-035 — lupa nesmí ležet na textu v políčku hledání.

Zadání (16. 12. 2026). Při kontrole webu na mobilu bylo vidět, že v hledání
(slovník, oba výpisy realizací, hledání v administraci) začíná text pod ikonou
lupy: placeholder „Hledat zkratku nebo pojem" se četl jako „⌕ledat…".

Příčina nebyla v mobilu, ale v kaskádě. `.hledani input` odsazovalo text
doleva o 2.6rem, jenže o sedm řádků níž obecné pravidlo pro vstupní pole
nastavuje `padding` ZKRATKOU (`0.8rem 1rem`). Obě pravidla mají stejnou
specifičnost (0,1,1), takže vyhrálo to pozdější a levé odsazení se vrátilo na
1rem — pod ikonu. Chyba, kterou oko v kódu nevidí: obě pravidla jsou správně,
špatně je jejich pořadí.

Co se tu měří a proč takhle:
  * Počítá se VÝSLEDNÉ odsazení z kaskády (specifičnost, pak pořadí), ne to,
    že někde v souboru stojí `padding-left`. Právě rozdíl mezi „pravidlo tam
    je" a „pravidlo vyhrálo" tuhle vadu způsobil.
  * Geometrie ikony se čte taky z CSS, takže test platí i po změně velikosti
    nebo odsazení lupy.
  * Kontroluje se, že do hry nevstupuje @media — kdyby někdo odsazení nebo
    ikonu přepsal uvnitř media dotazu, zjednodušení níž by přestalo platit
    a test to řekne, místo aby mlčky měřil něco jiného.

Zaznamenaný vzorek (tento stroj, 16. 12. 2026):
  PŘED: výsledné padding-left = 16.0 px, ikona končí na 31.6 px -> text
        začíná 15.6 px POD ikonou (ověřeno i v prohlížeči: překryv 16 px
        při 360 px i při 1009 px šířky).
  PO:   výsledné padding-left = 41.6 px, ikona končí na 31.6 px -> mezera
        10 px.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

KOREN = Path(__file__).resolve().parents[1]
CSS = KOREN / "src" / "assets" / "style.css"

# Značka, o kterou jde: <label class="hledani"> … <svg> … <input type="search">
PRVEK = {"znacka": "input", "typ": "search", "rodic_trida": "hledani"}
REM = 16.0          # kořenová velikost písma, na které stojí rem v tomhle CSS
MEZERA_MIN = 4.0    # text musí začít aspoň takhle daleko za ikonou


def bez_komentaru(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def media_bloky(css: str) -> list[str]:
    """Těla všech @media bloků (kvůli kontrole, že do hry nevstupují)."""
    tela = []
    for m in re.finditer(r"@media[^{]*\{", css):
        i, hloubka = m.end(), 1
        while hloubka and i < len(css):
            if css[i] == "{":
                hloubka += 1
            elif css[i] == "}":
                hloubka -= 1
            i += 1
        tela.append(css[m.end():i - 1])
    return tela


def pravidla_nejvyssi_urovne(css: str) -> list[tuple[str, str]]:
    """Dvojice (selektor, deklarace) mimo @media, v pořadí, v jakém stojí."""
    ven, i = [], 0
    while i < len(css):
        o = css.find("{", i)
        if o < 0:
            break
        selektor = css[i:o].strip()
        j, hloubka = o + 1, 1
        while hloubka and j < len(css):
            if css[j] == "{":
                hloubka += 1
            elif css[j] == "}":
                hloubka -= 1
            j += 1
        if not selektor.startswith("@"):
            ven.append((selektor, css[o + 1:j - 1]))
        i = j
    return ven


def selektor_sedi(cast: str) -> bool:
    """Sedí jeden selektor na náš input? Stačí hrubě: značka, typ, třída rodiče."""
    cast = cast.strip()
    if not cast or "," in cast:
        return False
    kusy = cast.replace(">", " ").split()
    posledni = kusy[-1]
    if not (posledni.startswith("input") or posledni.startswith(".hledani input")):
        return False
    # jiný typ vstupu, než má naše pole
    for typ in re.findall(r'\[type="([^"]+)"\]', posledni):
        if typ != PRVEK["typ"]:
            return False
    if "." in posledni.split("[")[0].lstrip("input"):
        return False  # třída přímo na inputu, tu naše značka nemá
    predkove = kusy[:-1]
    for p in predkove:
        if p.lstrip(".") not in (PRVEK["rodic_trida"],):
            return False
    return True


def specificita(cast: str) -> tuple[int, int, int]:
    id_ = len(re.findall(r"#[\w-]+", cast))
    tridy = len(re.findall(r"\.[\w-]+", cast)) + len(re.findall(r"\[[^\]]+\]", cast))
    znacky = len(re.findall(r"(?:^|[\s>+~])([a-zA-Z][\w-]*)", cast))
    return (id_, tridy, znacky)


def na_px(hodnota: str) -> float | None:
    m = re.fullmatch(r"\s*(-?[\d.]+)(px|rem|em)\s*", hodnota)
    if not m:
        return None
    cislo = float(m.group(1))
    return cislo * REM if m.group(2) in ("rem", "em") else cislo


def vysledne_padding_left(css: str) -> tuple[float, str]:
    """Co z kaskády opravdu vyleze: (hodnota v px, selektor, který vyhrál)."""
    vitez, vitez_spec, vitez_sel = None, (-1, -1, -1), ""
    for poradi, (selektor, deklarace) in enumerate(pravidla_nejvyssi_urovne(css)):
        for cast in selektor.split(","):
            if not selektor_sedi(cast):
                continue
            spec = specificita(cast)
            hodnota = None
            for vlastnost, text in re.findall(r"([\w-]+)\s*:\s*([^;]+)", deklarace):
                if vlastnost == "padding-left":
                    hodnota = na_px(text)
                elif vlastnost == "padding":
                    kusy = text.split()
                    # zkratka: 1 hodnota = všude, 2 = svisle/vodorovně,
                    # 3 = nahoře/vodorovně/dole, 4 = nahoře/vpravo/dole/vlevo
                    levy = {1: 0, 2: 1, 3: 1, 4: 3}.get(len(kusy))
                    if levy is not None:
                        hodnota = na_px(kusy[levy])
            if hodnota is None:
                continue
            if spec >= vitez_spec:  # stejná specifičnost -> rozhoduje pořadí
                vitez, vitez_spec, vitez_sel = hodnota, spec, cast.strip()
    assert vitez is not None, "žádné pravidlo neurčuje levé odsazení pole hledání"
    return vitez, vitez_sel


def ikona_konci_na(css: str) -> float:
    for selektor, deklarace in pravidla_nejvyssi_urovne(css):
        if selektor.strip() != ".hledani svg":
            continue
        vlastnosti = dict(re.findall(r"([\w-]+)\s*:\s*([^;]+)", deklarace))
        left = na_px(vlastnosti.get("left", ""))
        sirka = na_px(vlastnosti.get("width", ""))
        assert left is not None and sirka is not None, "ikona nemá left/width v px ani rem"
        return left + sirka
    pytest.fail("v CSS není pravidlo '.hledani svg'")


@pytest.fixture(scope="module")
def css() -> str:
    return bez_komentaru(CSS.read_text(encoding="utf-8"))


def test_media_dotazy_do_hledani_nemluvi(css):
    """Kdyby mluvily, výpočet níž (jen nejvyšší úroveň) by měřil něco jiného."""
    for telo in media_bloky(css):
        assert ".hledani" not in telo, \
            "@media sahá na .hledani — test je potřeba rozšířit o media dotazy"
        assert not re.search(r"input[^{]*\{[^}]*padding", telo), \
            "@media mění padding vstupních polí — test je potřeba rozšířit"


def test_text_v_hledani_nezacina_pod_lupou(css):
    odsazeni, selektor = vysledne_padding_left(css)
    konec_ikony = ikona_konci_na(css)
    assert odsazeni >= konec_ikony + MEZERA_MIN, (
        f"text začíná na {odsazeni:.1f} px, ikona končí na {konec_ikony:.1f} px "
        f"(vyhrálo pravidlo '{selektor}') — lupa leží na textu"
    )
