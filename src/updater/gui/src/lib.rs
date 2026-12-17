//! Native installer window, shared by the real installation and the demo.
//!
//! The demo drives the very same window with a [`Simulation`], so what it
//! shows is what users see; it never touches the filesystem.
#![forbid(unsafe_code)]

pub mod installation;

mod config;
mod model;

pub use config::{Accent, Options, ThemeMode};
pub use model::{
    DEMO_FILES, FailureKind, Phase, RESTART_DELAY, Scenario, Simulation, Stage, UpdateState,
};

use installation::{Event, Installation};

use std::time::{Duration, Instant};

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Key, Layout, Pos2, Rect, RichText, Sense,
    Stroke, Vec2,
};

const WIDTH: f32 = 460.0;
const MARGIN: i8 = 24;

pub struct Preview {
    accent: Accent,
    state: UpdateState,
    last_tick: Instant,
    installation: Option<Installation>,
    simulation: Simulation,
    /// Technical message of the last failure, for the details section.
    details: Option<String>,
    restart_error: Option<String>,
}

impl Preview {
    pub fn new(cc: &eframe::CreationContext<'_>, options: Options) -> std::io::Result<Self> {
        let installation = options
            .request
            .as_deref()
            .map(Installation::load)
            .transpose()?;
        cc.egui_ctx.set_theme(options.theme.preference());
        let preview = Self {
            accent: options.accent,
            state: UpdateState::default(),
            last_tick: Instant::now(),
            installation,
            simulation: Simulation::new(options.scenario),
            details: None,
            restart_error: None,
        };
        cc.egui_ctx
            .send_viewport_cmd(egui::ViewportCommand::Title(format!(
                "Mise à jour de {}",
                preview.app_name()
            )));
        if let Some(installation) = &preview.installation {
            installation.ready()?;
        }
        Ok(preview)
    }

    fn app_name(&self) -> &str {
        self.installation
            .as_ref()
            .map_or("Application exemple", |job| job.request.app_name.as_str())
    }

    fn versions(&self) -> (&str, &str) {
        self.installation
            .as_ref()
            .map_or(("1.4.2", "1.5.0"), |job| {
                (
                    job.request.current_version.as_str(),
                    job.request.new_version.as_str(),
                )
            })
    }

    fn can_restart(&self) -> bool {
        match &self.installation {
            Some(job) => !job.request.restart.is_empty(),
            None => self.simulation.scenario != Scenario::NoRestart,
        }
    }

    fn start(&mut self, ctx: &egui::Context) {
        self.details = None;
        self.restart_error = None;
        self.last_tick = Instant::now();
        let Some(installation) = &mut self.installation else {
            self.simulation.start(&mut self.state);
            return;
        };
        self.state.start();
        let repaint = ctx.clone();
        if let Err(error) = installation.start(move || repaint.request_repaint()) {
            self.state.fail(FailureKind::NotStarted);
            self.details = Some(error.to_string());
        }
    }

    fn poll_installation(&mut self, ctx: &egui::Context) {
        let restart = self.can_restart();
        let Some(installation) = &mut self.installation else {
            return;
        };
        if installation.request.auto_start && self.state.phase == Phase::Ready {
            installation.request.auto_start = false;
            self.start(ctx);
            return;
        }
        for event in installation.poll() {
            match event {
                Event::Waiting => self.state.waiting = true,
                Event::Progress { completed, total } => self.state.installed(completed, total),
                Event::Success => self.state.succeed(restart),
                // The files are installed; a missing status report must not block the restart.
                Event::Warning(message) => eprintln!("eztuf-updater-gui: {message}"),
                Event::Failure { kind, message } => {
                    self.state.fail(kind);
                    self.details = Some(message);
                }
            }
        }
    }

    /// Restart once the countdown expires, then close; stay open on failure.
    fn restart(&mut self, ctx: &egui::Context) {
        let result = match &self.installation {
            Some(job) => job.restart(),
            None => Ok(()),
        };
        match result {
            Ok(()) => ctx.send_viewport_cmd(egui::ViewportCommand::Close),
            Err(error) => self.restart_error = Some(error.to_string()),
        }
    }

    fn headline(&self) -> String {
        match self.state.phase {
            Phase::Ready => "Une mise à jour est prête".into(),
            Phase::Running if self.state.stage() == Stage::Closing => {
                "Fermeture de l’application…".into()
            }
            Phase::Running => "Installation en cours…".into(),
            Phase::Success if self.restart_error.is_some() => {
                "Mise à jour installée, redémarrage impossible".into()
            }
            Phase::Success => "Mise à jour installée".into(),
            Phase::Error => "La mise à jour n’a pas pu être installée".into(),
        }
    }

    fn explanation(&self) -> String {
        let (current, _) = self.versions();
        match self.state.phase {
            Phase::Ready if self.can_restart() => {
                "L’application va se fermer, se mettre à jour puis redémarrer automatiquement."
                    .into()
            }
            Phase::Ready => "L’application va se fermer le temps de l’installation.".into(),
            Phase::Running => match self.state.files {
                Some((done, total)) if !self.state.waiting => {
                    let files = if total > 1 { "fichiers" } else { "fichier" };
                    format!("{done} {files} sur {total}. Ne fermez pas cette fenêtre.")
                }
                _ => "L’installation commence dès que l’application est fermée.".into(),
            },
            Phase::Success if self.restart_error.is_some() => {
                "Ouvrez l’application manuellement pour utiliser la nouvelle version.".into()
            }
            Phase::Success => match self.state.restart_in() {
                Some(left) => format!(
                    "Redémarrage dans {} s…",
                    left.as_secs_f32().ceil().max(1.0)
                ),
                None if self.can_restart() => "Redémarrage…".into(),
                None => "Vous pouvez rouvrir l’application.".into(),
            },
            Phase::Error => match self.state.failure {
                Some(FailureKind::NotStarted) => {
                    "Aucun fichier n’a été modifié. Réessayez plus tard.".into()
                }
                Some(FailureKind::NeedsRecovery) => {
                    "Certains fichiers n’ont pas pu être restaurés. Une sauvegarde complète a été conservée : voir les détails.".into()
                }
                _ => format!("Rien n’a changé : l’application reste en version {current}."),
            },
        }
    }

    fn header(&self, ui: &mut egui::Ui) {
        let secondary = secondary(ui.visuals().dark_mode);
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
            ui.painter()
                .rect_filled(rect, CornerRadius::same(10), self.accent.color());
            let initial = self
                .app_name()
                .chars()
                .find(|c| c.is_alphanumeric())
                .map_or_else(|| "?".to_owned(), |c| c.to_uppercase().collect());
            ui.painter().text(
                rect.center(),
                Align2::CENTER_CENTER,
                initial,
                FontId::proportional(20.0),
                self.accent.foreground(),
            );
            ui.vertical(|ui| {
                ui.spacing_mut().item_spacing.y = 2.0;
                ui.add_space(1.0);
                ui.label(RichText::new(self.app_name()).strong().size(15.0));
                let (current, new) = self.versions();
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 6.0;
                    ui.label(RichText::new(current).small().color(secondary));
                    let (arrow, _) = ui.allocate_exact_size(egui::vec2(12.0, 12.0), Sense::hover());
                    arrow_right(ui, arrow.center(), secondary);
                    ui.label(
                        RichText::new(new)
                            .small()
                            .strong()
                            .color(ui.visuals().strong_text_color()),
                    );
                });
            });
        });
    }

    fn status(&self, ui: &mut egui::Ui) {
        let dark = ui.visuals().dark_mode;
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::hover());
            status_icon(ui, rect, self.icon(), self.accent.color(), dark);
            ui.label(RichText::new(self.headline()).strong().size(17.0));
        });
        ui.add_space(-4.0);
        ui.label(
            RichText::new(self.explanation())
                .size(13.0)
                .color(secondary(dark)),
        );
    }

    fn icon(&self) -> Icon {
        match self.state.phase {
            Phase::Ready => Icon::Download,
            Phase::Running => Icon::Busy,
            Phase::Success if self.restart_error.is_some() => Icon::Warning,
            Phase::Success => Icon::Done,
            Phase::Error => Icon::Error,
        }
    }

    /// One bar split in the three real steps; labels under each segment.
    fn steps(&self, ui: &mut egui::Ui) {
        let dark = ui.visuals().dark_mode;
        let track = if dark {
            Color32::from_rgb(48, 54, 68)
        } else {
            Color32::from_rgb(226, 229, 238)
        };
        let accent = self.accent.color();
        let stage = self.state.stage();
        let failed = self.state.phase == Phase::Error;
        let last = if self.can_restart() {
            "Redémarrage"
        } else {
            "Terminé"
        };
        let time = ui.input(|input| input.time) as f32;
        let width = ui.available_width();
        let gap = 6.0;
        let segment = (width - 2.0 * gap) / 3.0;
        let (bar, _) = ui.allocate_exact_size(egui::vec2(width, 6.0), Sense::hover());
        for (index, (step, label)) in [
            (Stage::Closing, "Fermeture"),
            (Stage::Installing, "Installation"),
            (Stage::Finishing, last),
        ]
        .into_iter()
        .enumerate()
        {
            let left = bar.left() + index as f32 * (segment + gap);
            let rect = Rect::from_min_size(Pos2::new(left, bar.top()), egui::vec2(segment, 6.0));
            ui.painter().rect_filled(rect, CornerRadius::same(3), track);
            let fill = if step < stage {
                1.0
            } else if step > stage {
                0.0
            } else {
                match step {
                    // A failed step is marked in full, in the error color.
                    _ if failed => 1.0,
                    Stage::Closing => -1.0,
                    Stage::Installing => self.state.progress(),
                    Stage::Finishing => self.state.restart_progress(),
                }
            };
            let color = if failed && step == stage {
                ui.visuals().error_fg_color
            } else {
                accent
            };
            if fill < 0.0 {
                // Indeterminate: the exit time of the application is unknown.
                let phase = (time * 0.8).fract();
                let start = rect.left() + (phase * 1.4 - 0.4) * segment;
                let span = Rect::from_x_y_ranges(
                    start.max(rect.left())..=(start + 0.4 * segment).min(rect.right()),
                    rect.y_range(),
                );
                if span.width() > 0.0 {
                    ui.painter().rect_filled(span, CornerRadius::same(3), color);
                }
            } else if fill > 0.0 {
                let done = Rect::from_min_size(
                    rect.min,
                    egui::vec2(rect.width() * fill.min(1.0), rect.height()),
                );
                ui.painter().rect_filled(done, CornerRadius::same(3), color);
            }
            let text = if step == stage && !failed {
                ui.visuals().strong_text_color()
            } else {
                ui.visuals().weak_text_color()
            };
            ui.painter().text(
                Pos2::new(rect.left(), rect.bottom() + 8.0),
                Align2::LEFT_TOP,
                label,
                FontId::proportional(11.0),
                text,
            );
        }
        ui.add_space(20.0);
    }

    fn details(&self, ui: &mut egui::Ui) {
        let Some(message) = self.details.as_ref().or(self.restart_error.as_ref()) else {
            return;
        };
        egui::CollapsingHeader::new(RichText::new("Détails techniques").small())
            .id_salt("details")
            .show(ui, |ui| {
                ui.label(RichText::new(message).monospace().size(11.0));
            });
    }

    /// Returns the clicked action, if any. Enter triggers the primary one.
    fn actions(&self, ui: &mut egui::Ui) -> Option<Action> {
        let (secondary, primary) = match self.state.phase {
            Phase::Ready => (Some(Action::Later), Some(Action::Install)),
            Phase::Running => (None, None),
            Phase::Success if self.state.restart_in().is_some() => (None, None),
            Phase::Success => (None, Some(Action::Close)),
            Phase::Error => (
                self.details.as_ref().map(|_| Action::CopyDetails),
                Some(
                    if self.state.failure == Some(FailureKind::Restored) && self.can_restart() {
                        Action::Reopen
                    } else {
                        Action::Close
                    },
                ),
            ),
        };
        let primary_label = primary.map(|action| self.label(action));
        let mut clicked = None;
        if primary.is_none() && secondary.is_none() {
            return None;
        }
        ui.add_space(4.0);
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.spacing_mut().item_spacing.x = 8.0;
            if let (Some(action), Some(label)) = (primary, primary_label) {
                let button = egui::Button::new(
                    RichText::new(label)
                        .strong()
                        .color(self.accent.foreground()),
                )
                .fill(self.accent.color())
                .min_size(egui::vec2(0.0, 36.0))
                .corner_radius(8);
                if ui.add(button).clicked() {
                    clicked = Some(action);
                }
            }
            if let Some(action) = secondary {
                let button = egui::Button::new(self.label(action))
                    .min_size(egui::vec2(0.0, 36.0))
                    .corner_radius(8);
                if ui.add(button).clicked() {
                    clicked = Some(action);
                }
            }
        });
        if clicked.is_none() && ui.input(|input| input.key_pressed(Key::Enter)) {
            clicked = primary;
        }
        if clicked.is_none()
            && self.state.phase == Phase::Ready
            && ui.input(|input| input.key_pressed(Key::Escape))
        {
            clicked = Some(Action::Later);
        }
        clicked
    }

    fn label(&self, action: Action) -> String {
        match action {
            Action::Install if self.can_restart() => "Installer et redémarrer".into(),
            Action::Install => "Installer".into(),
            Action::Later => "Plus tard".into(),
            Action::Close => "Fermer".into(),
            Action::Reopen => "Rouvrir l’application".into(),
            Action::CopyDetails => "Copier les détails".into(),
        }
    }

    fn act(&mut self, ctx: &egui::Context, action: Action) {
        match action {
            Action::Install => self.start(ctx),
            // Before acceptance, closing hands control back to the application.
            Action::Later | Action::Close => ctx.send_viewport_cmd(egui::ViewportCommand::Close),
            Action::Reopen => self.restart(ctx),
            Action::CopyDetails => {
                if let Some(details) = &self.details {
                    ctx.copy_text(details.clone());
                }
            }
        }
    }

    fn content(&mut self, ui: &mut egui::Ui) -> Option<Action> {
        self.header(ui);
        ui.add_space(14.0);
        ui.separator();
        ui.add_space(10.0);
        self.status(ui);
        if self.state.phase != Phase::Ready {
            ui.add_space(8.0);
            self.steps(ui);
        }
        self.details(ui);
        self.actions(ui)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Action {
    Install,
    Later,
    Close,
    Reopen,
    CopyDetails,
}

#[derive(Clone, Copy)]
enum Icon {
    Download,
    Busy,
    Done,
    Warning,
    Error,
}

impl eframe::App for Preview {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        let now = Instant::now();
        let delta = now.saturating_duration_since(self.last_tick);
        self.last_tick = now;
        if self.installation.is_some() {
            self.poll_installation(ctx);
        } else {
            self.simulation.advance(&mut self.state, delta);
            if self.state.phase == Phase::Error && self.details.is_none() {
                self.details = Some("Erreur simulée : aucun fichier n’a été modifié.".into());
            }
        }
        if self.state.tick(delta) {
            self.restart(ctx);
        }
        if ctx.input(|input| input.viewport().close_requested()) {
            if self.state.phase == Phase::Running {
                // Files are being replaced: the window must stay open.
                ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            } else {
                // Closing during the countdown cancels the restart.
                self.state.cancel_restart();
            }
        }
        if matches!(self.state.phase, Phase::Running) || self.state.restart_in().is_some() {
            ctx.request_repaint_after(Duration::from_millis(33));
        }
        let accent = self.accent.color();
        ctx.style_mut(|style| {
            for (text_style, size) in [
                (egui::TextStyle::Small, 12.0),
                (egui::TextStyle::Body, 14.0),
                (egui::TextStyle::Button, 14.0),
                (egui::TextStyle::Monospace, 12.0),
            ] {
                style
                    .text_styles
                    .insert(text_style, FontId::proportional(size));
            }
            style.spacing.item_spacing = egui::vec2(10.0, 8.0);
            style.spacing.button_padding = egui::vec2(16.0, 6.0);
            style.visuals.error_fg_color = if style.visuals.dark_mode {
                Color32::from_rgb(255, 150, 141)
            } else {
                Color32::from_rgb(190, 45, 45)
            };
            style.visuals.selection.bg_fill = accent;
            style.visuals.selection.stroke = Stroke::new(1.0_f32, self.accent.foreground());
            style.visuals.widgets.active.bg_stroke = Stroke::new(1.5_f32, accent);
            style.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, accent);
        });
        let dark = ctx.style().visuals.dark_mode;
        let background = if dark {
            Color32::from_rgb(27, 31, 40)
        } else {
            Color32::WHITE
        };
        let shown = egui::CentralPanel::default()
            .frame(
                egui::Frame::new()
                    .fill(background)
                    .inner_margin(egui::Margin::same(MARGIN)),
            )
            .show(ctx, |ui| {
                let shown = ui.vertical(|ui| self.content(ui));
                (shown.inner, shown.response.rect.height())
            })
            .inner;
        let (action, height) = shown;
        if let Some(action) = action {
            self.act(ctx, action);
        }
        // Non-resizable window, fitted to its content (details grow it).
        let wanted = (height + 2.0 * f32::from(MARGIN)).ceil();
        let size = ctx.screen_rect().size();
        if (size.y - wanted).abs() > 1.0 {
            ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(egui::vec2(WIDTH, wanted)));
        }
    }
}

fn secondary(dark: bool) -> Color32 {
    if dark {
        Color32::from_rgb(166, 175, 195)
    } else {
        Color32::from_rgb(92, 103, 125)
    }
}

fn status_icon(ui: &egui::Ui, rect: Rect, icon: Icon, accent: Color32, dark: bool) {
    let painter = ui.painter();
    let center = rect.center();
    let radius = rect.width() / 2.0;
    let error = ui.visuals().error_fg_color;
    let warning = if dark {
        Color32::from_rgb(240, 180, 80)
    } else {
        Color32::from_rgb(180, 110, 0)
    };
    let (fill, mark) = match icon {
        Icon::Busy => {
            let time = ui.input(|input| input.time) as f32;
            painter.circle_stroke(
                center,
                radius - 2.0,
                Stroke::new(2.0_f32, accent.gamma_multiply(0.25)),
            );
            let start = time * 5.0;
            let points: Vec<Pos2> = (0..=20)
                .map(|i| {
                    let angle = start + i as f32 / 20.0 * 1.6;
                    center + (radius - 2.0) * egui::vec2(angle.cos(), angle.sin())
                })
                .collect();
            painter.add(egui::Shape::line(points, Stroke::new(2.0_f32, accent)));
            return;
        }
        Icon::Download => (
            accent.gamma_multiply(if dark { 0.25 } else { 0.14 }),
            accent,
        ),
        Icon::Done => (accent, Color32::WHITE),
        Icon::Warning => (warning, Color32::WHITE),
        Icon::Error => (error, if dark { Color32::BLACK } else { Color32::WHITE }),
    };
    painter.circle_filled(center, radius, fill);
    let stroke = Stroke::new(2.0_f32, mark);
    match icon {
        Icon::Download => {
            painter.line_segment(
                [
                    center + egui::vec2(0.0, -6.0),
                    center + egui::vec2(0.0, 5.0),
                ],
                stroke,
            );
            painter.add(egui::Shape::line(
                vec![
                    center + egui::vec2(-4.5, 1.0),
                    center + egui::vec2(0.0, 5.5),
                    center + egui::vec2(4.5, 1.0),
                ],
                stroke,
            ));
        }
        Icon::Done => {
            painter.add(egui::Shape::line(
                vec![
                    center + egui::vec2(-5.0, 0.5),
                    center + egui::vec2(-1.5, 4.0),
                    center + egui::vec2(5.5, -4.0),
                ],
                stroke,
            ));
        }
        _ => {
            painter.line_segment(
                [
                    center + egui::vec2(0.0, -6.0),
                    center + egui::vec2(0.0, 1.5),
                ],
                stroke,
            );
            painter.circle_filled(center + egui::vec2(0.0, 5.5), 1.3, mark);
        }
    }
}

fn arrow_right(ui: &egui::Ui, center: Pos2, color: Color32) {
    let stroke = Stroke::new(1.2_f32, color);
    let painter = ui.painter();
    painter.line_segment(
        [
            center + egui::vec2(-5.0, 0.0),
            center + egui::vec2(5.0, 0.0),
        ],
        stroke,
    );
    painter.add(egui::Shape::line(
        vec![
            center + egui::vec2(1.5, -3.5),
            center + egui::vec2(5.0, 0.0),
            center + egui::vec2(1.5, 3.5),
        ],
        stroke,
    ));
}
