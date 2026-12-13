from readly.text import chunker, markup, numbers, stress


def test_numbers_units_and_plural():
    assert numbers.normalize("21 км") == "двадцять один кілометр"
    assert numbers.normalize("3 км") == "три кілометри"
    assert numbers.normalize("5 км") == "п'ять кілометрів"
    assert numbers.normalize("1 грн, 2 грн") == "одна гривня, дві гривні"
    assert numbers.normalize("45%") == "сорок п'ять відсотків"
    assert numbers.normalize("90 км/год") == "дев'яносто кілометрів на годину"


def test_dates_and_time():
    assert numbers.normalize("13.12.2026") == "тринадцятого грудня дві тисячі двадцять шостого року"
    assert numbers.normalize("о 14:30") == "о чотирнадцятій тридцять"
    assert numbers.normalize("У 2026 році") == "У дві тисячі двадцять шостому році"
    assert numbers.normalize("1 травня 1991 р.") == "першого травня тисяча дев'ятсот дев'яносто першого року."


def test_abbreviations_and_decimals():
    assert numbers.normalize("ЗСУ") == "Зе-Ес-У"
    assert numbers.normalize("3,5") == "три кома п'ять"
    assert numbers.normalize("10 000") == "десять тисяч"


def test_markup():
    r = markup.parse("Привіт. [пауза 1,5] [шепіт]тихо[/шепіт] [емоція радісно]ура[/емоція] [голос demo-m1]я[/голос]")
    texts = [(s.text.strip(), s.pause, s.whisper, s.emotion, s.voice_id) for s in r.segments]
    assert ("", 1.5, False, None, None) in texts
    assert ("тихо", 0.0, True, None, None) in texts
    assert ("ура", 0.0, False, "радісно", None) in texts
    assert ("я", 0.0, False, None, "demo-m1") in texts
    assert not r.warnings


def test_markup_warnings():
    r = markup.parse("[емоція космічно]текст")
    assert len(r.warnings) == 2  # невідома емоція + не закрито


def test_stress_dictionary(tmp_path):
    d = stress.StressDictionary(tmp_path / "d.json")
    d.add("зам+ок")
    assert d.apply("Старий замок і новий Замок.") == "Старий зам+ок і новий Зам+ок."
    assert stress.StressDictionary(tmp_path / "d.json").apply("замок") == "зам+ок"  # збережено
    assert stress.to_style("зам+ок", "acute") == "замо́к"
    assert stress.to_style("зам+ок", "strip") == "замок"
    try:
        d.add("замок")
        assert False
    except ValueError:
        pass


def test_chunker_splits_by_sentences():
    text = " ".join(f"Речення номер {i} тут." for i in range(100))
    chunks = chunker.chunk(text, 200)
    assert all(len(c) <= 200 for c in chunks)
    assert all(c.endswith(".") for c in chunks)
    assert " ".join(chunks) == text
