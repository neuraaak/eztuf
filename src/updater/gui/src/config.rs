use std::collections::HashSet;
use std::path::PathBuf;

use eframe::egui::{Color32, CornerRadius, ThemePreference, Vec2, vec2};

use crate::background::Background;
use crate::i18n::Language;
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

/// Shape of the window and arrangement of its content.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum WindowLayout {
    #[default]
    Classic,
    /// Tall window, with the icon inside a progress ring.
    Centered,
    /// Icon and versions on a side panel, steps as a list.
    Split,
    /// Notification in the top right corner of the screen.
    Compact,
}

impl WindowLayout {
    pub const ALL: [Self; 4] = [Self::Classic, Self::Centered, Self::Split, Self::Compact];

    pub fn name(self) -> &'static str {
        match self {
            Self::Classic => "classic",
            Self::Centered => "centered",
            Self::Split => "split",
            Self::Compact => "compact",
        }
    }

    pub fn from_name(name: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|layout| layout.name() == name)
    }

    /// Width, and the height before the window is fitted to its content.
    pub fn size(self) -> Vec2 {
        match self {
            Self::Classic => vec2(460.0, 240.0),
            Self::Centered => vec2(360.0, 456.0),
            Self::Split => vec2(636.0, 340.0),
            Self::Compact => vec2(380.0, 152.0),
        }
    }
}

/// Corner style of the buttons.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ButtonStyle {
    #[default]
    Rounded,
    Pill,
    Square,
}

impl ButtonStyle {
    pub fn corner_radius(self) -> CornerRadius {
        CornerRadius::same(match self {
            Self::Rounded => 8,
            // egui limits the radius to half the button height.
            Self::Pill => u8::MAX,
            Self::Square => 2,
        })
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
        if luminance(self.color()) > 0.179 {
            Color32::BLACK
        } else {
            Color32::WHITE
        }
    }
}

/// WCAG relative luminance.
pub fn luminance(color: Color32) -> f32 {
    let linear = [color.r(), color.g(), color.b()].map(|channel| {
        let value = f32::from(channel) / 255.0;
        if value <= 0.04045 {
            value / 12.92
        } else {
            ((value + 0.055) / 1.055).powf(2.4)
        }
    });
    linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722
}

#[derive(Debug, Default)]
pub struct Options {
    pub theme: ThemeMode,
    pub accent: Accent,
    pub language: Language,
    pub layout: WindowLayout,
    pub buttons: ButtonStyle,
    /// PNG or ICO file replacing the letter badge.
    pub icon: Option<PathBuf>,
    pub background: Background,
    pub request: Option<PathBuf>,
    /// Demo only: which outcome the simulation plays.
    pub scenario: Scenario,
}

impl Options {
    pub fn parse(args: impl IntoIterator<Item = String>) -> Result<Self, String> {
        let mut options = Self::default();
        let mut args = args.into_iter();
        let mut seen = HashSet::new();
        let mut language = None;
        while let Some(arg) = args.next() {
            if !seen.insert(arg.clone()) {
                return Err(format!("Argument répété : {arg}"));
            }
            match arg.as_str() {
                "--demo" => {}
                "--install" => {
                    options.request = Some(PathBuf::from(
                        args.next().ok_or("Demande d’installation manquante.")?,
                    ));
                }
                "--theme" => {
                    options.theme = match args.next().as_deref() {
                        Some("light") => ThemeMode::Light,
                        Some("dark") => ThemeMode::Dark,
                        Some("system") => ThemeMode::System,
                        _ => return Err("--theme attend light, dark ou system.".into()),
                    };
                }
                "--accent" => {
                    options.accent =
                        Accent::parse(&args.next().ok_or("Couleur manquante après --accent.")?)?;
                }
                "--language" => {
                    language = match args.next().as_deref() {
                        Some("system") => None,
                        Some(code) => Some(
                            Language::from_code(code)
                                .ok_or("--language attend system, en ou fr.")?,
                        ),
                        None => return Err("--language attend system, en ou fr.".into()),
                    };
                }
                "--layout" => {
                    options.layout = args
                        .next()
                        .as_deref()
                        .and_then(WindowLayout::from_name)
                        .ok_or("--layout attend classic, centered, split ou compact.")?;
                }
                "--buttons" => {
                    options.buttons = match args.next().as_deref() {
                        Some("rounded") => ButtonStyle::Rounded,
                        Some("pill") => ButtonStyle::Pill,
                        Some("square") => ButtonStyle::Square,
                        _ => return Err("--buttons attend rounded, pill ou square.".into()),
                    };
                }
                "--icon" => {
                    options.icon = Some(PathBuf::from(
                        args.next().ok_or("Fichier manquant après --icon.")?,
                    ));
                }
                "--background" => {
                    options.background = args
                        .next()
                        .as_deref()
                        .and_then(Background::from_name)
                        .ok_or_else(|| {
                            let names = Background::ALL.map(Background::name).join(", ");
                            format!("--background attend l’un de ces noms : {names}.")
                        })?;
                }
                "--scenario" => {
                    options.scenario = match args.next().as_deref() {
                        Some("success") => Scenario::Success,
                        Some("no-restart") => Scenario::NoRestart,
                        Some("error") => Scenario::Error,
                        _ => return Err("--scenario attend success, no-restart ou error.".into()),
                    };
                }
                _ => return Err(format!("Argument inconnu : {arg}")),
            }
        }
        let demo = seen.contains("--demo");
        if demo == options.request.is_some() {
            return Err("Choisir --demo ou --install REQUEST, exclusivement.".into());
        }
        if seen.contains("--scenario") && !demo {
            return Err("--scenario n’est disponible qu’avec --demo.".into());
        }
        options.language = language.unwrap_or_else(Language::system);
        Ok(options)
    }
}
