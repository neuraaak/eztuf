use std::path::PathBuf;

use eframe::egui::{Color32, ThemePreference};

use crate::model::Scenario;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ThemeMode {
    Light,
    Dark,
    #[default]
    System,
}

impl ThemeMode {
    pub fn label(self) -> &'static str {
        match self {
            Self::Light => "Clair",
            Self::Dark => "Sombre",
            Self::System => "Système",
        }
    }

    pub fn preference(self) -> ThemePreference {
        match self {
            Self::Light => ThemePreference::Light,
            Self::Dark => ThemePreference::Dark,
            Self::System => ThemePreference::System,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Accent(pub [u8; 3]);

impl Default for Accent {
    fn default() -> Self {
        Self([108, 99, 255])
    }
}

impl Accent {
    pub fn parse(value: &str) -> Result<Self, String> {
        let digits = value.strip_prefix('#').unwrap_or(value);
        if digits.len() != 6 || !digits.bytes().all(|byte| byte.is_ascii_hexdigit()) {
            return Err("La couleur doit être au format #RRGGBB.".into());
        }
        let mut rgb = [0; 3];
        for (index, channel) in rgb.iter_mut().enumerate() {
            *channel = u8::from_str_radix(&digits[index * 2..index * 2 + 2], 16)
                .map_err(|error| error.to_string())?;
        }
        Ok(Self(rgb))
    }

    pub fn hex(self) -> String {
        format!("#{:02X}{:02X}{:02X}", self.0[0], self.0[1], self.0[2])
    }

    pub fn color(self) -> Color32 {
        Color32::from_rgb(self.0[0], self.0[1], self.0[2])
    }

    /// Select black or white using WCAG relative luminance for button contrast.
    pub fn foreground(self) -> Color32 {
        let linear = self.0.map(|channel| {
            let value = f32::from(channel) / 255.0;
            if value <= 0.04045 {
                value / 12.92
            } else {
                ((value + 0.055) / 1.055).powf(2.4)
            }
        });
        let luminance = linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
        if luminance > 0.179 {
            Color32::BLACK
        } else {
            Color32::WHITE
        }
    }
}

#[derive(Debug, Default)]
pub struct Options {
    pub theme: ThemeMode,
    pub accent: Accent,
    pub request: Option<PathBuf>,
    /// Demo only: which outcome the simulation plays.
    pub scenario: Scenario,
}

impl Options {
    pub fn parse(args: impl IntoIterator<Item = String>) -> Result<Self, String> {
        let mut options = Self::default();
        let mut args = args.into_iter();
        let mut demo = false;
        let mut theme_set = false;
        let mut accent_set = false;
        let mut scenario_set = false;
        while let Some(arg) = args.next() {
            match arg.as_str() {
                "--demo" if !demo => demo = true,
                "--install" if options.request.is_none() => {
                    options.request = Some(PathBuf::from(
                        args.next().ok_or("Demande d’installation manquante.")?,
                    ));
                }
                "--theme" if !theme_set => {
                    options.theme = match args.next().as_deref() {
                        Some("light") => ThemeMode::Light,
                        Some("dark") => ThemeMode::Dark,
                        Some("system") => ThemeMode::System,
                        _ => return Err("--theme attend light, dark ou system.".into()),
                    };
                    theme_set = true;
                }
                "--accent" if !accent_set => {
                    options.accent =
                        Accent::parse(&args.next().ok_or("Couleur manquante après --accent.")?)?;
                    accent_set = true;
                }
                "--scenario" if !scenario_set => {
                    options.scenario = match args.next().as_deref() {
                        Some("success") => Scenario::Success,
                        Some("no-restart") => Scenario::NoRestart,
                        Some("error") => Scenario::Error,
                        _ => return Err("--scenario attend success, no-restart ou error.".into()),
                    };
                    scenario_set = true;
                }
                _ => return Err(format!("Argument inconnu ou répété : {arg}")),
            }
        }
        if demo == options.request.is_some() {
            return Err("Choisir --demo ou --install REQUEST, exclusivement.".into());
        }
        if scenario_set && !demo {
            return Err("--scenario n’est disponible qu’avec --demo.".into());
        }
        Ok(options)
    }
}
