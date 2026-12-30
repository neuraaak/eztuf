//! Window texts, one JSON file per language in `locales/`.
//!
//! Adding a language takes a file, a [`Language`] variant and its entry in
//! [`Language::ALL`]; the tests reject missing keys and placeholders.
use std::sync::LazyLock;

use serde::Deserialize;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Language {
    #[default]
    English,
    French,
}

/// Every text of the window. `{name}` marks a value filled in by [`fill`].
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Messages {
    pub window_title: String,
    pub demo_app: String,
    pub ready: String,
    pub ready_restart: String,
    pub ready_no_restart: String,
    pub closing: String,
    pub closing_hint: String,
    pub installing: String,
    pub progress_one: String,
    pub progress_many: String,
    pub installed: String,
    pub restart_countdown: String,
    pub restarting: String,
    pub reopen_hint: String,
    pub restart_failed: String,
    pub restart_failed_hint: String,
    pub failed: String,
    pub failed_not_started: String,
    pub failed_restored: String,
    pub failed_needs_recovery: String,
    pub step_closing: String,
    pub step_installing: String,
    pub step_restarting: String,
    pub step_done: String,
    pub details: String,
    pub install_restart: String,
    pub install: String,
    pub later: String,
    pub close: String,
    pub reopen: String,
    pub copy_details: String,
    pub error_demo: String,
    pub error_interrupted: String,
    pub error_report: String,
    pub backup: String,
}

static ENGLISH: LazyLock<Messages> = LazyLock::new(|| parse(include_str!("locales/en.json")));
static FRENCH: LazyLock<Messages> = LazyLock::new(|| parse(include_str!("locales/fr.json")));

fn parse(json: &str) -> Messages {
    serde_json::from_str(json).expect("bundled translations are valid")
}

impl Language {
    pub const ALL: [Self; 2] = [Self::English, Self::French];

    pub fn code(self) -> &'static str {
        match self {
            Self::English => "en",
            Self::French => "fr",
        }
    }

    pub fn from_code(code: &str) -> Option<Self> {
        Self::ALL
            .into_iter()
            .find(|language| language.code().eq_ignore_ascii_case(code))
    }

    /// Language of a locale such as `fr-CA` or `fr_FR.UTF-8`, else English.
    pub fn from_locale(locale: &str) -> Self {
        let code = locale.split(['-', '_', '.', '@']).next().unwrap_or("");
        Self::from_code(code).unwrap_or_default()
    }

    /// The user's preferred system language if translated, else English.
    pub fn system() -> Self {
        sys_locale::get_locale().map_or_else(Self::default, |locale| Self::from_locale(&locale))
    }

    pub fn messages(self) -> &'static Messages {
        match self {
            Self::English => &ENGLISH,
            Self::French => &FRENCH,
        }
    }
}

/// Replaces `{name}` in a translated text.
pub fn fill(text: &str, name: &str, value: impl std::fmt::Display) -> String {
    text.replace(&format!("{{{name}}}"), &value.to_string())
}
