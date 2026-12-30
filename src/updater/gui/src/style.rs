//! Fonts and colors of the installer window.
use std::sync::Arc;

use eframe::egui::{
    self, Color32, Context, FontData, FontDefinitions, FontFamily, FontId, Stroke, TextStyle,
};

use crate::background::Background;
use crate::config::Accent;

const REGULAR: &str = "Inter";
const MEDIUM: &str = "Inter Medium";

/// Neutral colors of one theme; the accent stays the caller's choice.
#[derive(Clone, Copy, Debug)]
pub struct Palette {
    pub background: Color32,
    /// Side panel of the split layout.
    pub panel: Color32,
    pub text: Color32,
    pub secondary: Color32,
    /// Labels of the steps that are not current.
    pub muted: Color32,
    /// Empty bar segments and the separator.
    pub track: Color32,
    /// Secondary button.
    pub button: Color32,
    pub error: Color32,
    pub warning: Color32,
}

const LIGHT: Palette = Palette {
    background: Color32::WHITE,
    panel: Color32::from_rgb(242, 243, 247),
    text: Color32::from_rgb(29, 34, 48),
    secondary: Color32::from_rgb(92, 103, 125),
    muted: Color32::from_rgb(107, 116, 137),
    track: Color32::from_rgb(226, 229, 238),
    button: Color32::from_rgb(230, 232, 238),
    error: Color32::from_rgb(190, 45, 45),
    warning: Color32::from_rgb(180, 110, 0),
};

const DARK: Palette = Palette {
    background: Color32::from_rgb(27, 31, 40),
    panel: Color32::from_rgb(20, 23, 30),
    text: Color32::from_rgb(230, 233, 240),
    secondary: Color32::from_rgb(166, 175, 195),
    muted: Color32::from_rgb(125, 135, 156),
    track: Color32::from_rgb(48, 54, 68),
    button: Color32::from_rgb(54, 60, 74),
    error: Color32::from_rgb(255, 150, 141),
    warning: Color32::from_rgb(240, 180, 80),
};

impl Palette {
    pub fn of(dark: bool) -> &'static Self {
        if dark { &DARK } else { &LIGHT }
    }
}

/// Family of the headline, the names and the primary button.
pub fn medium() -> FontFamily {
    FontFamily::Name(MEDIUM.into())
}

/// Inter first; egui's own fonts still cover the glyphs it lacks.
pub fn fonts() -> FontDefinitions {
    let mut fonts = FontDefinitions::default();
    for (name, bytes) in [
        (REGULAR, &include_bytes!("../fonts/Inter-Regular.ttf")[..]),
        (MEDIUM, &include_bytes!("../fonts/Inter-Medium.ttf")[..]),
    ] {
        fonts
            .font_data
            .insert(name.into(), Arc::new(FontData::from_static(bytes)));
    }
    let proportional = fonts.families.entry(FontFamily::Proportional).or_default();
    let mut bolder = proportional.clone();
    proportional.insert(0, REGULAR.into());
    bolder.insert(0, MEDIUM.into());
    fonts.families.insert(medium(), bolder);
    fonts
}

/// Applies sizes and colors to the style of the current theme.
pub fn apply(ctx: &Context, accent: Accent, background: Background) {
    ctx.style_mut(|style| {
        for (text_style, font) in [
            (TextStyle::Small, FontId::proportional(12.0)),
            (TextStyle::Body, FontId::proportional(14.0)),
            (TextStyle::Button, FontId::proportional(14.0)),
            (TextStyle::Monospace, FontId::monospace(12.0)),
        ] {
            style.text_styles.insert(text_style, font);
        }
        style.spacing.item_spacing = egui::vec2(10.0, 8.0);
        style.spacing.button_padding = egui::vec2(16.0, 6.0);
        let visuals = &mut style.visuals;
        let palette = Palette::of(visuals.dark_mode);
        visuals.error_fg_color = palette.error;
        // The muted color has no contrast to spare over a pattern.
        visuals.weak_text_color = Some(if background == Background::Plain {
            palette.muted
        } else {
            palette.secondary
        });
        visuals.selection.bg_fill = accent.color();
        visuals.selection.stroke = Stroke::new(1.0_f32, accent.foreground());
        let widgets = &mut visuals.widgets;
        widgets.noninteractive.bg_stroke.color = palette.track;
        for widget in [
            &mut widgets.noninteractive,
            &mut widgets.inactive,
            &mut widgets.hovered,
            &mut widgets.active,
            &mut widgets.open,
        ] {
            widget.fg_stroke.color = palette.text;
            widget.weak_bg_fill = palette.button;
        }
        widgets.active.bg_stroke = Stroke::new(1.5_f32, accent.color());
        widgets.hovered.bg_stroke = Stroke::new(1.0_f32, accent.color());
    });
}
