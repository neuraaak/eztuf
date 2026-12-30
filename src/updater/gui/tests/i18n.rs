use std::collections::BTreeSet;

use eztuf_updater_gui::i18n::{Language, fill};
use serde_json::{Map, Value};

fn locale(language: Language) -> Map<String, Value> {
    let path = format!(
        "{}/src/locales/{}.json",
        env!("CARGO_MANIFEST_DIR"),
        language.code()
    );
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn placeholders(text: &Value) -> BTreeSet<&str> {
    text.as_str()
        .unwrap()
        .split('{')
        .skip(1)
        .map(|part| part.split('}').next().unwrap())
        .collect()
}

#[test]
fn every_language_loads_with_the_same_texts_and_placeholders() {
    let reference = locale(Language::English);
    for language in Language::ALL {
        // Panics on a missing or unknown key.
        assert!(!language.messages().ready.is_empty());
        for (key, text) in locale(language) {
            assert!(!text.as_str().unwrap().trim().is_empty(), "{key}");
            assert_eq!(
                placeholders(&text),
                placeholders(&reference[&key]),
                "{key} in {language:?}"
            );
        }
    }
}

#[test]
fn system_locales_select_a_translation_or_english() {
    for (locale, language) in [
        ("fr", Language::French),
        ("fr-CA", Language::French),
        ("fr_FR.UTF-8", Language::French),
        ("FR@euro", Language::French),
        ("en-GB", Language::English),
        ("de-DE", Language::English),
        ("frp", Language::English),
        ("C.UTF-8", Language::English),
        ("", Language::English),
    ] {
        assert_eq!(Language::from_locale(locale), language, "{locale}");
    }
}

#[test]
fn values_replace_their_placeholder() {
    let text = &Language::French.messages().progress_many;
    assert_eq!(
        fill(&fill(text, "done", 3), "total", 48),
        "3 fichiers sur 48. Ne fermez pas cette fenêtre."
    );
}
