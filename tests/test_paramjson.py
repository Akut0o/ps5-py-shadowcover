from shadowcover.paramjson import apply_edits, decode_param, encode_param, title_for, validate


SAMPLE = {
    "titleId": "PPSA01234",
    "contentId": "UP0000-PPSA01234_00-SHADOWCOVERDEMO0",
    "contentVersion": "01.000.000",
    "masterVersion": "01.00",
    "localizedParameters": {
        "defaultLanguage": "en-US",
        "en-US": {"titleName": "Sample Quest"},
        "de-DE": {"titleName": "Beispielquest"},
        "ja-JP": {"titleName": "サンプルクエスト"},
    },
}


def test_utf8_roundtrip():
    raw = encode_param(SAMPLE)
    data = decode_param(raw)
    assert title_for(data, "de-DE") == "Beispielquest"
    assert title_for(data, "ja-JP") == "サンプルクエスト"
    assert "サンプルクエスト".encode("utf-8") in raw


def test_bom_and_invalid():
    raw = b"\xef\xbb\xbf" + encode_param(SAMPLE)
    assert decode_param(raw)["titleId"] == "PPSA01234"
    try:
        decode_param(b"{")
        assert False
    except ValueError:
        pass


def test_set_all_languages():
    new = apply_edits(SAMPLE, {"name_all": "Neuer Name"})
    assert new["localizedParameters"]["en-US"]["titleName"] == "Neuer Name"
    assert new["localizedParameters"]["de-DE"]["titleName"] == "Neuer Name"
    assert new["localizedParameters"]["ja-JP"]["titleName"] == "Neuer Name"


def test_set_one_language():
    new = apply_edits(SAMPLE, {"titles": {"ja-JP": "新しい名前"}})
    assert new["localizedParameters"]["ja-JP"]["titleName"] == "新しい名前"
    assert new["localizedParameters"]["en-US"]["titleName"] == "Sample Quest"


def test_title_too_long():
    new = apply_edits(SAMPLE, {"name_all": "あ" * 50})
    report = validate(new, "PPSA01234")
    assert not report["ok"]
    assert any("UTF-8" in e for e in report["errors"])


def test_missing_default_language_block():
    data = dict(SAMPLE)
    data["localizedParameters"] = {"defaultLanguage": "en-US"}
    report = validate(data, "PPSA01234")
    assert not report["ok"]
