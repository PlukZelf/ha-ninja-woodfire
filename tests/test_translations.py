"""Every text of the setup screens exists, in every language."""

import json
from pathlib import Path

import pytest

PKG = Path(__file__).parent.parent / "custom_components" / "ninja_woodfire"
STRINGS = json.loads((PKG / "strings.json").read_text())
LANGUAGES = sorted((PKG / "translations").glob("*.json"))


def flat(texts: dict, prefix: str = "") -> dict[str, str]:
    result = {}
    for key, value in texts.items():
        path = f"{prefix}{key}"
        result.update(flat(value, f"{path}.") if isinstance(value, dict) else {path: value})
    return result


@pytest.mark.parametrize("file", LANGUAGES, ids=lambda file: file.stem)
def test_languages_are_complete(file: Path) -> None:
    texts = flat(json.loads(file.read_text()))
    assert texts.keys() == flat(STRINGS).keys()
    assert all(text.strip() for text in texts.values())


def test_english_matches_strings() -> None:
    assert json.loads((PKG / "translations" / "en.json").read_text()) == STRINGS


def test_setup_form_is_explained() -> None:
    step = STRINGS["config"]["step"]["user"]
    assert step["data"].keys() == step["data_description"].keys() == {"address", "add_anyway", "name"}
    assert STRINGS["config"]["error"].keys() == {"invalid_address", "not_found", "not_recognized"}


def test_options_form_is_explained() -> None:
    step = STRINGS["options"]["step"]["init"]
    assert step["data"].keys() == {"name", "dashboard", "use_anyway"} == step["data_description"].keys()
    assert STRINGS["options"]["error"].keys() == {"invalid_dashboard", "unknown_dashboard"}
