from tamil_word.extract import equivalents, extract


def terms(text, limit=5):
    return equivalents(extract(text), limit)


def test_numbered_meanings_links_and_references():
    text = "==ஆங்கிலம்==\n===பெயர்ச்சொல்===\n'''{{PAGENAME}}'''\n# [[மென்பொருள்]]; சொவ்வறை<ref>நூல்</ref>\n"
    assert terms(text) == ["மென்பொருள்", "சொவ்வறை"]


def test_one_term_per_sense_comes_first():
    assert terms("# [[பொத்தான்]], [[பித்தான்]]\n# விசை") == ["பொத்தான்", "விசை", "பித்தான்"]


def test_subject_label_is_removed():
    assert terms("* ''மருத்துவம்.'' சில்லு\n* பொறியியல். சீவல்") == ["சில்லு", "சீவல்"]


def test_example_sentences_and_explanations_are_skipped():
    text = (
        "===வினைச்சொல்===\n# சரிப்படுத்தல்\n'''எடுத்துக்காட்டுகள்'''\n"
        "#you are right.(நீங்கள் சொல்வது சரி)\n==விளக்கம்==\n# நீளமான விளக்கம்\n"
    )
    assert terms(text) == ["சரிப்படுத்தல்"]


def test_reference_links_are_skipped():
    assert terms("==உசாத்துணை==\n* அகரமுதலியில் [http://x.org/?a=1 frank]") == []


def test_placeholders_plurals_and_unverified_pages_are_rejected():
    assert terms("{{பொருள்}}'''{{PAGENAME}}'''\n#...<!---விளக்கம்--->") == []
    assert terms("# மணிகள்\n[[பகுப்பு:ஆங்கிலம்-பன்மைச்சொற்கள்]]") == []
    assert terms("# சொல்\n[[பகுப்பு:ஆங்கிலம்-சரிபார்க்கப்படவேண்டியவை]]") == []


def test_other_languages_are_ignored():
    assert terms("==ஆங்கிலம்==\n# கை\n==பிரெஞ்சு==\n===பெயர்ச்சொல்===\n# முதன்மை") == ["கை"]


def test_transliteration_is_dropped_only_when_a_tamil_term_exists():
    assert terms("# பஸ்; பேருந்து") == ["பேருந்து"]
    assert terms("# பஸ்") == ["பஸ்"]


def test_tamil_text_is_kept_exactly():
    assert terms("# [[கடவுச்சொல்]]") == ["கடவுச்சொல்"]
