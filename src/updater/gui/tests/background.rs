use std::time::Duration;

use eframe::egui::{CentralPanel, Color32, Context, Pos2, RawInput, Rect, Shape, Theme, pos2};
use eztuf_updater_gui::background::{Backdrop, Background, Tint};
use eztuf_updater_gui::style::Palette;
use eztuf_updater_gui::{Accent, WindowLayout};

const FRAME: Duration = Duration::from_millis(16);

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

fn count(shape: &Shape) -> usize {
    match shape {
        Shape::Vec(shapes) => shapes.len(),
        _ => 1,
    }
}

fn draw(backdrop: &Backdrop) -> Shape {
    draw_in(backdrop, WindowLayout::Classic)
}

fn draw_in(backdrop: &Backdrop, layout: WindowLayout) -> Shape {
    let context = Context::default();
    let mut shape = Shape::Noop;
    let window = RawInput {
        screen_rect: Some(Rect::from_min_size(Pos2::ZERO, layout.size())),
        ..Default::default()
    };
    let _ = context.run(window, |ctx| {
        CentralPanel::default().show(ctx, |ui| {
            let area = ctx.screen_rect();
            shape = backdrop.shapes(ui, layout, area, 160.0, Accent::default());
        });
    });
    shape
}

#[test]
fn every_pattern_draws_except_the_plain_one() {
    for background in Background::ALL {
        let mut backdrop = Backdrop::new(background);
        backdrop.advance(FRAME, true, Some(pos2(200.0, 100.0)));
        let drawn = count(&draw(&backdrop));
        assert_eq!(drawn > 0, background != Background::Plain, "{background:?}");
        assert_eq!(Background::from_name(background.name()), Some(background));
    }
    assert_eq!(Background::from_name("stars"), None);
}

#[test]
fn every_layout_places_the_patterns_differently() {
    for background in [
        Background::Contours,
        Background::Circuit,
        Background::Orbits,
    ] {
        let backdrop = Backdrop::new(background);
        let drawn = WindowLayout::ALL.map(|layout| draw_in(&backdrop, layout));
        for (index, shape) in drawn.iter().enumerate() {
            assert!(count(shape) > 0);
            assert!(!drawn[..index].contains(shape), "{background:?}");
        }
    }
}

#[test]
fn texts_stay_readable_over_any_accent_even_at_full_strength() {
    for theme in [Theme::Light, Theme::Dark] {
        let dark = theme == Theme::Dark;
        let palette = Palette::of(dark);
        for accent in [
            [108, 99, 255],
            [0, 0, 0],
            [255, 255, 255],
            [255, 255, 0],
            [0, 0, 255],
            [255, 0, 0],
        ] {
            let text = luminance(palette.secondary) + 0.05;
            for (layout, width, texts) in [
                // Header texts, then the whole width below the separator.
                (
                    WindowLayout::Classic,
                    460.0,
                    [pos2(150.0, 40.0), pos2(30.0, 60.0), pos2(440.0, 130.0)],
                ),
                // Versions, explanation and details, all below the ring.
                (
                    WindowLayout::Centered,
                    360.0,
                    [pos2(180.0, 176.0), pos2(30.0, 230.0), pos2(330.0, 300.0)],
                ),
                // Application name, then versions.
                (
                    WindowLayout::Split,
                    210.0,
                    [pos2(105.0, 278.0), pos2(20.0, 285.0), pos2(190.0, 310.0)],
                ),
                // Name and versions, then the whole width of the explanation.
                (
                    WindowLayout::Compact,
                    WindowLayout::Compact.size().x,
                    [pos2(160.0, 20.0), pos2(66.0, 62.0), pos2(418.0, 62.0)],
                ),
            ] {
                let tint = Tint::new(layout, dark, Accent(accent), width, 160.0);
                for at in texts {
                    let behind = luminance(tint.exact(at, 1.0)) + 0.05;
                    let contrast = text.max(behind) / text.min(behind);
                    assert!(
                        contrast >= 4.5,
                        "{layout:?}, {accent:?}, dark: {dark}, {contrast:.2}"
                    );
                }
            }
        }
    }
}

#[test]
fn a_long_application_name_pushes_the_pattern_away() {
    let at = pos2(400.0, 40.0);
    let short = Tint::new(
        WindowLayout::Classic,
        false,
        Accent::default(),
        460.0,
        160.0,
    );
    let long = Tint::new(
        WindowLayout::Classic,
        false,
        Accent::default(),
        460.0,
        430.0,
    );
    assert!(luminance(short.exact(at, 1.0)) < luminance(long.exact(at, 1.0)));
}

#[test]
fn ripples_follow_the_pointer_then_stop_asking_for_frames() {
    let mut backdrop = Backdrop::new(Background::Ripple);
    assert!(!backdrop.advance(FRAME, false, None));
    for step in 0..40 {
        let pointer = Pos2::new(100.0 + 5.0 * step as f32, 100.0);
        assert!(backdrop.advance(FRAME, false, Some(pointer)));
    }
    let still = Some(pos2(295.0, 100.0));
    let settle = |backdrop: &mut Backdrop, pointer| {
        (0..200)
            .position(|_| !backdrop.advance(FRAME, false, pointer))
            .expect("animation never stops")
    };
    assert!(settle(&mut backdrop, still) > 0);
    // Leaving fades the swirl out, then stops too.
    assert!(settle(&mut backdrop, None) > 0);
}

#[test]
fn other_patterns_ignore_the_pointer_and_move_only_with_the_installation() {
    let pointer = Some(pos2(200.0, 100.0));
    for background in Background::ALL {
        if background == Background::Ripple {
            continue;
        }
        let mut backdrop = Backdrop::new(background);
        let still = draw(&backdrop);
        assert!(!backdrop.advance(FRAME, false, pointer));
        assert!(draw(&backdrop) == still, "{background:?}");
        for _ in 0..60 {
            backdrop.advance(FRAME, true, pointer);
        }
        assert_eq!(
            draw(&backdrop) != still,
            background != Background::Plain,
            "{background:?}"
        );
    }
}
