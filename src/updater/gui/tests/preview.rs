use std::time::Duration;

use eframe::egui::{Color32, ThemePreference};
use eztuf_updater_gui::background::Background;
use eztuf_updater_gui::i18n::Language;
use eztuf_updater_gui::{
    Accent, ButtonStyle, DEMO_FILES, FailureKind, Options, Phase, RESTART_DELAY, Scenario,
    Simulation, Stage, ThemeMode, UpdateState, WindowLayout,
};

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
fn simulation_is_idle_until_started_and_walks_the_real_steps() {
    let mut state = UpdateState::default();
    let mut simulation = Simulation::new(Scenario::Success);
    simulation.advance(&mut state, Duration::from_secs(30));
    assert_eq!(state.phase, Phase::Ready);
    simulation.start(&mut state);
    assert_eq!(state.stage(), Stage::Closing);
    simulation.advance(&mut state, Duration::from_millis(4000));
    assert_eq!(state.phase, Phase::Running);
    assert_eq!(state.stage(), Stage::Installing);
    assert_eq!(state.files, Some((DEMO_FILES / 2, DEMO_FILES)));
    simulation.advance(&mut state, Duration::from_secs(60));
    assert_eq!(state.phase, Phase::Success);
    assert_eq!(state.progress(), 1.0);
    assert_eq!(state.restart_in(), Some(RESTART_DELAY));
}

#[test]
fn simulated_error_keeps_files_intact_and_no_restart_skips_the_countdown() {
    let mut state = UpdateState::default();
    let mut simulation = Simulation::new(Scenario::Error);
    simulation.start(&mut state);
    simulation.advance(&mut state, Duration::from_secs(60));
    assert_eq!(state.phase, Phase::Error);
    assert_eq!(state.failure, Some(FailureKind::Restored));
    assert_eq!(state.restart_in(), None);

    let mut state = UpdateState::default();
    let mut simulation = Simulation::new(Scenario::NoRestart);
    simulation.start(&mut state);
    simulation.advance(&mut state, Duration::from_secs(60));
    assert_eq!(state.phase, Phase::Success);
    assert_eq!(state.restart_in(), None);
    assert!(!state.tick(Duration::from_secs(10)));
}

#[test]
fn restart_fires_once_when_the_countdown_expires_unless_cancelled() {
    let mut state = UpdateState::default();
    state.succeed(true);
    assert!(!state.tick(Duration::from_secs(1)));
    assert!(state.restart_progress() > 0.0);
    assert!(state.tick(Duration::from_secs(5)));
    assert!(!state.tick(Duration::from_secs(5)));

    state.succeed(true);
    state.cancel_restart();
    assert!(!state.tick(Duration::from_secs(10)));
}

#[test]
fn scenario_is_demo_only() {
    assert_eq!(
        options(&["--demo", "--scenario", "error"])
            .unwrap()
            .scenario,
        Scenario::Error
    );
    assert!(options(&["--install", "r.json", "--scenario", "error"]).is_err());
    assert!(options(&["--demo", "--scenario", "boom"]).is_err());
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
fn real_progress_comes_from_file_counts() {
    let mut state = UpdateState::default();
    state.start();
    assert!(state.waiting);
    state.installed(1, 4);
    assert_eq!(state.progress(), 0.25);
    assert_eq!(state.phase, Phase::Running);
    assert_eq!(state.stage(), Stage::Installing);
    state.succeed(false);
    assert_eq!(state.progress(), 1.0);
    assert_eq!(state.phase, Phase::Success);
}

#[test]
fn appearance_options_default_to_the_classic_look_and_can_be_combined() {
    let parsed = options(&["--demo"]).unwrap();
    assert_eq!(parsed.layout, WindowLayout::Classic);
    assert_eq!(parsed.buttons, ButtonStyle::Rounded);
    assert_eq!(parsed.background, Background::Plain);
    assert_eq!(parsed.icon, None);
    assert_eq!(parsed.language, Language::system());

    let parsed = options(&[
        "--demo",
        "--language",
        "fr",
        "--layout",
        "split",
        "--buttons",
        "pill",
        "--icon",
        "app.ico",
        "--background",
        "circuit",
    ])
    .unwrap();
    assert_eq!(parsed.language, Language::French);
    assert_eq!(parsed.layout, WindowLayout::Split);
    assert_eq!(parsed.buttons, ButtonStyle::Pill);
    assert_eq!(parsed.icon, Some("app.ico".into()));
    assert_eq!(parsed.background, Background::Circuit);

    for (option, value) in [
        ("--language", "de"),
        ("--layout", "banner"),
        ("--buttons", "round"),
        ("--background", "stars"),
    ] {
        assert!(options(&["--demo", option, value]).is_err(), "{option}");
        assert!(options(&["--demo", option]).is_err(), "{option}");
    }
    assert!(options(&["--demo", "--icon"]).is_err());
}

#[test]
fn every_layout_is_selected_by_its_name() {
    for layout in WindowLayout::ALL {
        let parsed = options(&["--demo", "--layout", layout.name()]).unwrap();
        assert_eq!(parsed.layout, layout);
    }
}

#[test]
fn button_styles_differ_only_by_their_corners() {
    let radius = |style: ButtonStyle| style.corner_radius().nw;
    assert!(radius(ButtonStyle::Square) < radius(ButtonStyle::Rounded));
    assert!(radius(ButtonStyle::Rounded) < radius(ButtonStyle::Pill));
}
