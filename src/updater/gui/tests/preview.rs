use std::time::Duration;

use eframe::egui::{Color32, ThemePreference};
use eztuf_updater_gui::{Accent, Demo, Options, Phase, ThemeMode};

fn options(args: &[&str]) -> Result<Options, String> {
    Options::parse(args.iter().map(|arg| (*arg).to_owned()))
}

#[test]
fn theme_defaults_to_system_and_can_be_overridden() {
    assert_eq!(options(&["--demo"]).unwrap().theme, ThemeMode::System);
    for (name, mode, preference) in [
        ("system", ThemeMode::System, ThemePreference::System),
        ("light", ThemeMode::Light, ThemePreference::Light),
        ("dark", ThemeMode::Dark, ThemePreference::Dark),
    ] {
        let parsed = options(&["--demo", "--theme", name]).unwrap();
        assert_eq!(parsed.theme, mode);
        assert_eq!(parsed.theme.preference(), preference);
    }
}

#[test]
fn accents_accept_hex_rgb_and_reject_invalid_or_unicode_input() {
    assert_eq!(Accent::parse("#aBc123").unwrap().hex(), "#ABC123");
    assert_eq!(Accent::parse("00ff00").unwrap(), Accent([0, 255, 0]));
    for invalid in ["", "#fff", "12345678", "GGGGGG", "#été", "#12345g"] {
        assert!(Accent::parse(invalid).is_err(), "{invalid}");
    }
    let parsed = options(&["--demo", "--accent", "#00ff00"]).unwrap();
    assert_eq!(parsed.accent, Accent([0, 255, 0]));
}

#[test]
fn accent_foregrounds_are_readable_for_light_and_dark_colors() {
    assert_eq!(Accent([0, 0, 0]).foreground(), Color32::WHITE);
    assert_eq!(Accent([255, 255, 255]).foreground(), Color32::BLACK);
    assert_eq!(Accent([255, 255, 0]).foreground(), Color32::BLACK);
    assert_eq!(Accent([0, 0, 255]).foreground(), Color32::WHITE);
}

#[test]
fn prototype_requires_explicit_demo_and_rejects_bad_options() {
    for args in [
        vec![],
        vec!["--theme", "dark"],
        vec!["--demo", "--theme", "auto"],
        vec!["--demo", "--accent"],
        vec!["--demo", "--accent", "bad"],
        vec!["--demo", "--apply"],
        vec!["--demo", "--demo"],
        vec!["--demo", "--theme", "dark", "--theme", "light"],
    ] {
        assert!(options(&args).is_err(), "{args:?}");
    }
}

#[test]
fn simulation_is_idle_until_started_and_finishes_at_one_hundred_percent() {
    let mut demo = Demo::default();
    demo.advance(Duration::from_secs(30));
    assert_eq!(demo.phase, Phase::Ready);
    assert_eq!(demo.progress(), 0.0);
    demo.start();
    demo.advance(Duration::from_secs(6));
    assert_eq!(demo.phase, Phase::Running);
    assert_eq!(demo.progress(), 0.5);
    assert_eq!(demo.stage(), 1);
    demo.advance(Duration::from_secs(60));
    assert_eq!(demo.phase, Phase::Success);
    assert_eq!(demo.progress(), 1.0);
    assert_eq!(demo.stage(), 2);
}

#[test]
fn simulated_error_stops_progress_and_retry_resets_it() {
    let mut demo = Demo::default();
    demo.start();
    demo.advance(Duration::from_secs(4));
    demo.fail();
    let progress = demo.progress();
    demo.advance(Duration::from_secs(30));
    assert_eq!(demo.phase, Phase::Error);
    assert_eq!(demo.progress(), progress);
    demo.start();
    assert_eq!(demo.phase, Phase::Running);
    assert_eq!(demo.progress(), 0.0);
}

#[test]
fn system_theme_tracks_backend_changes_and_explicit_theme_overrides_them() {
    use eframe::egui::{Context, RawInput, Theme};
    let context = Context::default();
    context.set_theme(ThemeMode::System.preference());
    for theme in [Theme::Light, Theme::Dark] {
        let _ = context.run(
            RawInput {
                system_theme: Some(theme),
                ..Default::default()
            },
            |ctx| {
                assert_eq!(ctx.style().visuals.dark_mode, theme == Theme::Dark);
            },
        );
    }
    context.set_theme(ThemeMode::Light.preference());
    let _ = context.run(
        RawInput {
            system_theme: Some(Theme::Dark),
            ..Default::default()
        },
        |ctx| {
            assert!(!ctx.style().visuals.dark_mode);
        },
    );
}

#[test]
fn install_mode_is_explicit_and_mutually_exclusive_with_demo() {
    let parsed = options(&["--install", "request.json", "--theme", "dark"]).unwrap();
    assert_eq!(
        parsed.request.unwrap(),
        std::path::PathBuf::from("request.json")
    );
    assert!(options(&["--demo", "--install", "request.json"]).is_err());
    assert!(options(&["--install"]).is_err());
}

#[test]
fn real_progress_does_not_depend_on_the_demo_clock() {
    use eztuf_updater_gui::UpdateState;
    let mut state = UpdateState::default();
    state.installed(1, 4);
    assert_eq!(state.progress(), 0.25);
    assert_eq!(state.phase, Phase::Running);
    state.succeed();
    assert_eq!(state.progress(), 1.0);
    assert_eq!(state.phase, Phase::Success);
}
