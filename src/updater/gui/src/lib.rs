//! Native installer window, shared by the real installation and the demo.
//!
//! The demo drives the very same window with a [`Simulation`], so what it
//! shows is what users see; it never touches the filesystem.
#![forbid(unsafe_code)]

pub mod background;
pub mod i18n;
pub mod icon;
pub mod installation;

mod config;
mod layouts;
mod model;
pub mod style;

pub use config::{Accent, ButtonStyle, Options, ThemeMode, WindowLayout};
pub use model::{
    DEMO_FILES, FailureKind, Phase, RESTART_DELAY, Scenario, Simulation, Stage, UpdateState,
};

use background::Backdrop;
use i18n::{Language, Messages, fill};
use icon::AppIcon;
use installation::{Event, Installation};
use style::{Palette, medium};

use std::time::{Duration, Instant};

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Key, Layout, Pos2, Rect, RichText, Sense,
    Stroke, Vec2,
};

const MARGIN: i8 = 24;
/// Time the notification takes to slide in.
const ENTRANCE: Duration = Duration::from_millis(350);

pub struct Preview {
    accent: Accent,
    language: Language,
    layout: WindowLayout,
    buttons: ButtonStyle,
    icon: Option<egui::TextureHandle>,
    backdrop: Backdrop,
    state: UpdateState,
    last_tick: Instant,
    /// Time since the first frame, until the entrance is over.
    entrance: Duration,
    installation: Option<Installation>,
    simulation: Simulation,
    /// Technical message of the last failure, for the details section.
    details: Option<String>,
    restart_error: Option<String>,
}

impl Preview {
    pub fn new(
        cc: &eframe::CreationContext<'_>,
        options: Options,
        icon: Option<&AppIcon>,
    ) -> std::io::Result<Self> {
        let mut installation = options
            .request
            .as_deref()
            .map(Installation::load)
            .transpose()?;
        if let Some(installation) = &mut installation {
            installation.language = options.language;
        }
        cc.egui_ctx.set_fonts(style::fonts());
        cc.egui_ctx.set_theme(options.theme.preference());
        let preview = Self {
            accent: options.accent,
            language: options.language,
            layout: options.layout,
            buttons: options.buttons,
            icon: icon.map(|icon| icon.texture(&cc.egui_ctx)),
            backdrop: Backdrop::new(options.background),
            state: UpdateState::default(),
            last_tick: Instant::now(),
            entrance: Duration::ZERO,
            installation,
            simulation: Simulation::new(options.scenario),
            details: None,
            restart_error: None,
        };
        cc.egui_ctx
            .send_viewport_cmd(egui::ViewportCommand::Title(fill(
                &preview.messages().window_title,
                "app",
                preview.app_name(),
            )));
        if let Some(installation) = &preview.installation {
            installation.ready()?;
        }
        Ok(preview)
    }

    fn messages(&self) -> &'static Messages {
        self.language.messages()
    }

    fn app_name(&self) -> &str {
        self.installation
            .as_ref()
            .map_or(self.messages().demo_app.as_str(), |job| {
                job.request.app_name.as_str()
            })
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

    fn headline(&self) -> &'static str {
        let text = self.messages();
        match self.state.phase {
            Phase::Ready => &text.ready,
            Phase::Running if self.state.stage() == Stage::Closing => &text.closing,
            Phase::Running => &text.installing,
            Phase::Success if self.restart_error.is_some() => &text.restart_failed,
            Phase::Success => &text.installed,
            Phase::Error => &text.failed,
        }
    }

    fn explanation(&self) -> String {
        let text = self.messages();
        let (current, _) = self.versions();
        match self.state.phase {
            Phase::Ready if self.can_restart() => text.ready_restart.clone(),
            Phase::Ready => text.ready_no_restart.clone(),
            Phase::Running => match self.state.files {
                Some((done, total)) if !self.state.waiting => {
                    let progress = if total > 1 {
                        &text.progress_many
                    } else {
                        &text.progress_one
                    };
                    fill(&fill(progress, "done", done), "total", total)
                }
                _ => text.closing_hint.clone(),
            },
            Phase::Success if self.restart_error.is_some() => text.restart_failed_hint.clone(),
            Phase::Success => match self.state.restart_in() {
                Some(left) => fill(
                    &text.restart_countdown,
                    "seconds",
                    left.as_secs_f32().ceil().max(1.0),
                ),
                None if self.can_restart() => text.restarting.clone(),
                None => text.reopen_hint.clone(),
            },
            Phase::Error => match self.state.failure {
                Some(FailureKind::NotStarted) => text.failed_not_started.clone(),
                Some(FailureKind::NeedsRecovery) => text.failed_needs_recovery.clone(),
                _ => fill(&text.failed_restored, "version", current),
            },
        }
    }

    /// Letter on the accent color, unless the application provides an icon.
    fn badge(&self, ui: &egui::Ui, rect: Rect) {
        if let Some(icon) = &self.icon {
            let size = icon.size_vec2();
            let fitted = size * (rect.width() / size.max_elem());
            egui::Image::new((icon.id(), fitted))
                .paint_at(ui, Rect::from_center_size(rect.center(), fitted));
            return;
        }
        ui.painter()
            .rect_filled(rect, rect.width() / 4.0, self.accent.color());
        let initial = self
            .app_name()
            .chars()
            .find(|c| c.is_alphanumeric())
            .map_or_else(|| "?".to_owned(), |c| c.to_uppercase().collect());
        ui.painter().text(
            rect.center(),
            Align2::CENTER_CENTER,
            initial,
            FontId::proportional(rect.width() / 2.0),
            self.accent.foreground(),
        );
    }

    /// Returns the right edge of the texts.
    fn header(&self, ui: &mut egui::Ui) -> f32 {
        let secondary = Palette::of(ui.visuals().dark_mode).secondary;
        ui.horizontal(|ui| {
            let (badge, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
            self.badge(ui, badge);
            ui.vertical(|ui| {
                ui.spacing_mut().item_spacing.y = 2.0;
                ui.add_space(1.0);
                ui.label(
                    RichText::new(self.app_name())
                        .strong()
                        .family(medium())
                        .size(15.0),
                );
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
                            .family(medium())
                            .color(ui.visuals().strong_text_color()),
                    );
                });
            })
            .response
            .rect
            .right()
        })
        .inner
    }

    fn status(&self, ui: &mut egui::Ui) {
        let dark = ui.visuals().dark_mode;
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::hover());
            status_icon(ui, rect, self.icon(), self.accent.color(), dark);
            ui.label(
                RichText::new(self.headline())
                    .strong()
                    .family(medium())
                    .size(17.0),
            );
        });
        ui.add_space(-4.0);
        ui.label(
            RichText::new(self.explanation())
                .size(13.0)
                .color(Palette::of(dark).secondary),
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

    /// The three real steps, with their labels.
    fn step_labels(&self) -> [(Stage, &'static str); 3] {
        let text = self.messages();
        let last = if self.can_restart() {
            &text.step_restarting
        } else {
            &text.step_done
        };
        [
            (Stage::Closing, &text.step_closing),
            (Stage::Installing, &text.step_installing),
            (Stage::Finishing, last),
        ]
    }

    /// One bar split in the three real steps; labels under each segment.
    fn steps(&self, ui: &mut egui::Ui) {
        let dark = ui.visuals().dark_mode;
        let track = Palette::of(dark).track;
        let accent = self.accent.color();
        let stage = self.state.stage();
        let failed = self.state.phase == Phase::Error;
        let time = ui.input(|input| input.time) as f32;
        let width = ui.available_width();
        let gap = 6.0;
        let segment = (width - 2.0 * gap) / 3.0;
        let (bar, _) = ui.allocate_exact_size(egui::vec2(width, 6.0), Sense::hover());
        for (index, (step, label)) in self.step_labels().into_iter().enumerate() {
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
                let span = indeterminate(rect, time);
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
        egui::CollapsingHeader::new(RichText::new(&self.messages().details).small())
            .id_salt("details")
            .show(ui, |ui| {
                ui.label(
                    RichText::new(message)
                        .monospace()
                        .size(11.0)
                        .color(Palette::of(ui.visuals().dark_mode).secondary),
                );
            });
    }

    /// Secondary and primary actions of the current phase.
    fn choices(&self) -> (Option<Action>, Option<Action>) {
        match self.state.phase {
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
        }
    }

    fn primary_button(&self, action: Action) -> egui::Button<'static> {
        egui::Button::new(
            RichText::new(self.label(action))
                .family(medium())
                .color(self.accent.foreground()),
        )
        .fill(self.accent.color())
        .corner_radius(self.buttons.corner_radius())
    }

    fn secondary_button(&self, action: Action) -> egui::Button<'static> {
        egui::Button::new(self.label(action)).corner_radius(self.buttons.corner_radius())
    }

    /// Returns the clicked action, if any.
    fn actions(&self, ui: &mut egui::Ui) -> Option<Action> {
        let (secondary, primary) = self.choices();
        let mut clicked = None;
        if primary.is_none() && secondary.is_none() {
            return None;
        }
        ui.add_space(4.0);
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.spacing_mut().item_spacing.x = 8.0;
            if let Some(action) = primary {
                let button = self.primary_button(action).min_size(egui::vec2(0.0, 36.0));
                if ui.add(button).clicked() {
                    clicked = Some(action);
                }
            }
            if let Some(action) = secondary {
                let button = self
                    .secondary_button(action)
                    .min_size(egui::vec2(0.0, 36.0));
                if ui.add(button).clicked() {
                    clicked = Some(action);
                }
            }
        });
        clicked
    }

    /// Enter triggers the primary action; Escape declines the update.
    fn shortcut(&self, ctx: &egui::Context) -> Option<Action> {
        if ctx.input(|input| input.key_pressed(Key::Enter)) {
            self.choices().1
        } else if self.state.phase == Phase::Ready
            && ctx.input(|input| input.key_pressed(Key::Escape))
        {
            Some(Action::Later)
        } else {
            None
        }
    }

    fn label(&self, action: Action) -> &'static str {
        let text = self.messages();
        match action {
            Action::Install if self.can_restart() => &text.install_restart,
            Action::Install => &text.install,
            Action::Later => &text.later,
            Action::Close => &text.close,
            Action::Reopen => &text.reopen,
            Action::CopyDetails => &text.copy_details,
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

    fn classic(&self, ui: &mut egui::Ui) -> Option<Action> {
        // Filled in last: the pattern fades out where the header texts end.
        let backdrop = ui.painter().add(egui::Shape::Noop);
        let header = self.header(ui);
        ui.add_space(14.0);
        ui.separator();
        ui.add_space(10.0);
        self.status(ui);
        if self.state.phase != Phase::Ready {
            ui.add_space(8.0);
            self.steps(ui);
        }
        self.details(ui);
        let action = self.actions(ui);
        let pattern = self.backdrop.shapes(
            ui,
            WindowLayout::Classic,
            ui.ctx().screen_rect(),
            header,
            self.accent,
        );
        ui.painter().set(backdrop, pattern);
        action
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
                self.details = Some(self.messages().error_demo.clone());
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
        let busy = self.state.phase == Phase::Running || self.state.restart_in().is_some();
        let pointer = ctx.input(|input| input.pointer.hover_pos());
        // The pattern moves with the installation, never while waiting for the user.
        if self.backdrop.advance(delta, busy, pointer) || busy {
            ctx.request_repaint_after(Duration::from_millis(if busy { 33 } else { 16 }));
        }
        style::apply(ctx, self.accent, self.backdrop.background());
        if self.layout == WindowLayout::Compact && self.entrance < ENTRANCE {
            // Creating the window may take a while: do not skip the movement.
            self.entrance += delta.min(Duration::from_millis(33));
            let left = 1.0 - (self.entrance.as_secs_f32() / ENTRANCE.as_secs_f32()).min(1.0);
            let shift = egui::vec2(left.powi(3) * self.layout.size().x, 0.0);
            ctx.set_transform_layer(
                egui::LayerId::background(),
                egui::emath::TSTransform::from_translation(shift),
            );
            ctx.request_repaint();
        }
        let background = Palette::of(ctx.style().visuals.dark_mode).background;
        let frame = egui::Frame::new();
        let frame = match self.layout {
            WindowLayout::Classic => frame
                .fill(background)
                .inner_margin(egui::Margin::same(MARGIN)),
            // The notification paints its own rounded card.
            WindowLayout::Compact => frame,
            _ => frame.fill(background),
        };
        let (clicked, height) = egui::CentralPanel::default()
            .frame(frame)
            .show(ctx, |ui| match self.layout {
                WindowLayout::Classic => {
                    let shown = ui.vertical(|ui| self.classic(ui));
                    let height = shown.response.rect.height() + 2.0 * f32::from(MARGIN);
                    (shown.inner, height)
                }
                WindowLayout::Centered => self.centered(ui),
                WindowLayout::Split => self.split(ui),
                WindowLayout::Compact => self.compact(ui),
            })
            .inner;
        if let Some(action) = clicked.or_else(|| self.shortcut(ctx)) {
            self.act(ctx, action);
        }
        // Non-resizable window, fitted to its content (details grow it).
        let wanted = height.ceil();
        let size = ctx.screen_rect().size();
        if (size.y - wanted).abs() > 1.0 {
            let width = self.layout.size().x;
            ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(egui::vec2(width, wanted)));
        }
    }

    /// Only visible around the rounded corners of the notification.
    fn clear_color(&self, _visuals: &egui::Visuals) -> [f32; 4] {
        [0.0; 4]
    }
}

/// Moving part of a bar, while the exit time of the application is unknown.
fn indeterminate(bar: Rect, time: f32) -> Rect {
    let phase = (time * 0.8).fract();
    let start = bar.left() + (phase * 1.4 - 0.4) * bar.width();
    Rect::from_x_y_ranges(
        start.max(bar.left())..=(start + 0.4 * bar.width()).min(bar.right()),
        bar.y_range(),
    )
}

/// Arc with round ends, clockwise from `start`.
fn arc(painter: &egui::Painter, center: Pos2, radius: f32, start: f32, sweep: f32, stroke: Stroke) {
    let at = |angle: f32| center + radius * Vec2::angled(angle);
    let pieces = (sweep * radius / 2.0).ceil().max(1.0) as usize;
    let points = (0..=pieces)
        .map(|piece| at(start + sweep * piece as f32 / pieces as f32))
        .collect();
    painter.add(egui::Shape::line(points, stroke));
    for end in [start, start + sweep] {
        painter.circle_filled(at(end), stroke.width / 2.0, stroke.color);
    }
}

fn status_icon(ui: &egui::Ui, rect: Rect, icon: Icon, accent: Color32, dark: bool) {
    let painter = ui.painter();
    let center = rect.center();
    let radius = rect.width() / 2.0;
    let error = ui.visuals().error_fg_color;
    let warning = Palette::of(dark).warning;
    let (fill, mark) = match icon {
        Icon::Busy => {
            let time = ui.input(|input| input.time) as f32;
            painter.circle_stroke(
                center,
                radius - 2.0,
                Stroke::new(2.0_f32, accent.gamma_multiply(0.25)),
            );
            let stroke = Stroke::new(2.0_f32, accent);
            arc(painter, center, radius - 2.0, time * 5.0, 1.6, stroke);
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
    // Marks are drawn for a radius of 11.
    let unit = radius / 11.0;
    let stroke = Stroke::new(2.0 * unit, mark);
    match icon {
        Icon::Download => {
            painter.line_segment(
                [
                    center + unit * egui::vec2(0.0, -6.0),
                    center + unit * egui::vec2(0.0, 5.0),
                ],
                stroke,
            );
            painter.add(egui::Shape::line(
                vec![
                    center + unit * egui::vec2(-4.5, 1.0),
                    center + unit * egui::vec2(0.0, 5.5),
                    center + unit * egui::vec2(4.5, 1.0),
                ],
                stroke,
            ));
        }
        Icon::Done => {
            painter.add(egui::Shape::line(
                vec![
                    center + unit * egui::vec2(-5.0, 0.5),
                    center + unit * egui::vec2(-1.5, 4.0),
                    center + unit * egui::vec2(5.5, -4.0),
                ],
                stroke,
            ));
        }
        _ => {
            painter.line_segment(
                [
                    center + unit * egui::vec2(0.0, -6.0),
                    center + unit * egui::vec2(0.0, 1.5),
                ],
                stroke,
            );
            painter.circle_filled(center + unit * egui::vec2(0.0, 5.5), 1.3 * unit, mark);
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
