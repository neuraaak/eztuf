use eframe::egui::{Color32, Context, FontFamily, FontId, RawInput, TextStyle, Theme};
use eztuf_updater_gui::Accent;
use eztuf_updater_gui::background::Background;
use eztuf_updater_gui::style::{Palette, apply, fonts, medium};

fn luminance(color: Color32) -> f32 {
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

fn contrast(a: Color32, b: Color32) -> f32 {
    let (a, b) = (luminance(a), luminance(b));
    (a.max(b) + 0.05) / (a.min(b) + 0.05)
}

#[test]
fn every_text_color_meets_wcag_aa_in_both_themes() {
    for dark in [false, true] {
        let palette = Palette::of(dark);
        for (name, text, background) in [
            ("text", palette.text, palette.background),
            ("secondary", palette.secondary, palette.background),
            ("muted", palette.muted, palette.background),
            ("button", palette.text, palette.button),
            ("panel text", palette.text, palette.panel),
            ("panel secondary", palette.secondary, palette.panel),
        ] {
            let ratio = contrast(text, background);
            assert!(ratio >= 4.5, "{name}, dark: {dark}, {ratio:.2}");
        }
    }
}

#[test]
fn style_follows_the_palette_and_keeps_details_monospaced() {
    for theme in [Theme::Light, Theme::Dark] {
        let context = Context::default();
        context.set_theme(theme);
        apply(&context, Accent::default(), Background::Plain);
        let style = context.style();
        let palette = Palette::of(theme == Theme::Dark);
        assert_eq!(style.visuals.strong_text_color(), palette.text);
        assert_eq!(style.visuals.weak_text_color(), palette.muted);
        assert_eq!(
            style.text_styles[&TextStyle::Monospace].family,
            FontFamily::Monospace
        );
    }
}

#[test]
fn bundled_fonts_load_and_medium_differs_from_regular() {
    let context = Context::default();
    context.set_fonts(fonts());
    let _ = context.run(RawInput::default(), |ctx| {
        ctx.fonts(|fonts| {
            let width = |family| {
                fonts
                    .layout_no_wrap(
                        "Installer et redémarrer".into(),
                        FontId::new(14.0, family),
                        Color32::BLACK,
                    )
                    .size()
                    .x
            };
            assert!(width(medium()) > width(FontFamily::Proportional));
        });
    });
}

#[test]
fn compact_progress_fits_on_one_line_in_every_language() {
    use eztuf_updater_gui::i18n::{Language, fill};
    use eztuf_updater_gui::{DEMO_FILES, WindowLayout};

    let context = Context::default();
    context.set_fonts(fonts());
    // The compact card starts its text at x=66 and leaves 14 points on the right.
    let available = WindowLayout::Compact.size().x - 66.0 - 14.0;
    let _ = context.run(RawInput::default(), |ctx| {
        for language in Language::ALL {
            let text = &language.messages().progress_many;
            for done in [1, 999, 9_999, DEMO_FILES - 1, DEMO_FILES] {
                let line = fill(&fill(text, "done", done), "total", DEMO_FILES);
                let width = ctx.fonts(|fonts| {
                    fonts
                        .layout_no_wrap(line.clone(), FontId::proportional(12.5), Color32::BLACK)
                        .size()
                        .x
                });
                assert!(width <= available, "{line} needs {width} points");
            }
        }
    });
}
