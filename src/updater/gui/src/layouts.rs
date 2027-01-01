//! Alternatives to the classic window: centered, split and compact.
//!
//! Each one paints the whole window and returns the clicked action and the
//! height it needs. Texts, steps and actions are shared with the classic window.
use eframe::egui::{
    self, Align, Color32, CornerRadius, FontFamily, FontId, Layout, Rect, RichText, Sense, Shape,
    Stroke, StrokeKind, TextFormat, Ui, UiBuilder, Vec2, WidgetInfo, WidgetType, pos2,
    text::LayoutJob, vec2,
};

use crate::style::{Palette, medium};
use crate::{Action, Icon, Phase, Preview, Stage, WindowLayout, arc, indeterminate, status_icon};

const SPLIT_PANEL: f32 = 210.0;
const COMPACT_RADIUS: f32 = 12.0;

/// How a step is shown in a list or as a dot.
#[derive(Clone, Copy, PartialEq, Eq)]
enum StepState {
    Todo,
    Active,
    Done,
    Warning,
    Error,
}

impl Preview {
    pub(crate) fn centered(&self, ui: &mut Ui) -> (Option<Action>, f32) {
        const MARGIN: f32 = 28.0;
        const FOOT: f32 = 24.0;
        const BUTTON: f32 = 40.0;
        const DOTS: f32 = 20.0;
        const GAP: f32 = 10.0;
        let size = self.layout.size();
        let inner = size.x - 2.0 * MARGIN;
        let backdrop = ui.painter().add(Shape::Noop);
        let bottom = column(ui, pos2(MARGIN, 32.0), inner, Align::Center, |ui| {
            ui.spacing_mut().item_spacing.y = GAP;
            self.ring(ui);
            ui.add_space(6.0);
            ui.label(self.version_line(ui, "", 12.0));
            self.headings(ui, 18.0, 13.0);
            self.details(ui);
        })
        .bottom();

        let (secondary, primary) = self.choices();
        let started = self.state.phase != Phase::Ready;
        let buttons = [primary, secondary].into_iter().flatten().count() as f32;
        let foot = if started { DOTS } else { 0.0 }
            + buttons * BUTTON
            + (buttons + if started { 0.0 } else { -1.0 }).max(0.0) * (GAP - 2.0);
        let mut top = (bottom + 2.0 * GAP).max(size.y - FOOT - foot);
        let height = top + foot + FOOT;
        if started {
            self.step_dots(ui, pos2(size.x / 2.0, top + DOTS / 2.0));
            top += DOTS + GAP - 2.0;
        }
        let mut clicked = None;
        for (action, button) in [
            primary.map(|action| (action, self.primary_button(action))),
            secondary.map(|action| (action, self.secondary_button(action))),
        ]
        .into_iter()
        .flatten()
        {
            let rect = Rect::from_min_size(pos2(MARGIN, top), vec2(inner, BUTTON));
            if ui.put(rect, button).clicked() {
                clicked = Some(action);
            }
            top += BUTTON + GAP - 2.0;
        }
        let area = ui.ctx().screen_rect();
        let pattern = self
            .backdrop
            .shapes(ui, WindowLayout::Centered, area, 0.0, self.accent);
        ui.painter().set(backdrop, pattern);
        (clicked, height)
    }

    pub(crate) fn split(&self, ui: &mut Ui) -> (Option<Action>, f32) {
        const MARGIN: f32 = 24.0;
        const BUTTON: f32 = 36.0;
        let size = self.layout.size();
        self.side_panel(ui, size.y);

        let left = SPLIT_PANEL + MARGIN;
        let inner = size.x - left - MARGIN;
        let bottom = column(ui, pos2(left, MARGIN), inner, Align::Min, |ui| {
            self.headings(ui, 18.0, 13.0);
            ui.add_space(12.0);
            self.step_list(ui);
            self.details(ui);
        })
        .bottom();

        if self.choices().1.is_none() {
            return (None, (bottom + MARGIN).max(size.y));
        }
        let top = (bottom + 16.0).max(size.y - MARGIN - BUTTON);
        // The actions start with a space of 4 points.
        let row = Rect::from_min_size(pos2(left, top - 4.0), vec2(inner, BUTTON + 4.0));
        let clicked = ui
            .scope_builder(UiBuilder::new().max_rect(row), |ui| {
                ui.spacing_mut().item_spacing.y = 0.0;
                self.actions(ui)
            })
            .inner;
        (clicked, top + BUTTON + MARGIN)
    }

    pub(crate) fn compact(&self, ui: &mut Ui) -> (Option<Action>, f32) {
        const MARGIN: f32 = 14.0;
        const BADGE: f32 = 40.0;
        const CLOSE: f32 = 32.0;
        let width = self.layout.size().x;
        let palette = Palette::of(ui.visuals().dark_mode);
        let card_index = ui.painter().add(Shape::Noop);
        let strips = [(); CARD_STRIPS].map(|()| ui.painter().add(Shape::Noop));

        self.badge(
            ui,
            Rect::from_min_size(pos2(MARGIN, MARGIN), Vec2::splat(BADGE)),
        );
        let left = MARGIN + BADGE + 12.0;
        let inner = width - left - MARGIN;
        let running = self.state.phase == Phase::Running;
        let first = column(ui, pos2(left, MARGIN), inner - 28.0, Align::Min, |ui| {
            let versions = self.version_line(ui, " · ", 12.0);
            let width = ui.fonts(|fonts| fonts.layout_job(versions.clone()).size().x);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                // A long name is cut, never the versions.
                ui.scope(|ui| {
                    ui.set_max_width(ui.available_width() - width - 1.0);
                    let name = RichText::new(self.app_name())
                        .small()
                        .color(palette.secondary);
                    ui.add(egui::Label::new(name).truncate());
                });
                ui.label(versions);
            });
        });
        let mut clicked = None;
        let mut headline = 0.0;
        let bottom = column(ui, pos2(left, MARGIN + 20.0), inner, Align::Min, |ui| {
            ui.spacing_mut().item_spacing.y = 3.0;
            headline = self.headings(ui, 14.0, 12.5);
            self.details(ui);
            let (secondary, primary) = self.choices();
            if primary.is_none() {
                return;
            }
            ui.add_space(8.0);
            ui.spacing_mut().item_spacing = vec2(8.0, 8.0);
            ui.spacing_mut().button_padding.x = 13.0;
            ui.style_mut()
                .text_styles
                .insert(egui::TextStyle::Button, FontId::proportional(13.0));
            ui.horizontal_wrapped(|ui| {
                for (action, button) in [
                    primary.map(|action| (action, self.primary_button(action))),
                    secondary.map(|action| (action, self.secondary_button(action))),
                ]
                .into_iter()
                .flatten()
                {
                    if ui.add(button.min_size(vec2(0.0, 32.0))).clicked() {
                        clicked = Some(action);
                    }
                }
            });
        })
        .bottom();
        // Reserve two lines while running so a longer count cannot resize the card.
        let minimum = if running { 108.0 } else { 2.0 * MARGIN + BADGE };
        let height = (bottom + 16.0).max(minimum);
        if !running {
            // The window has no title bar, hence no other close button.
            let corner = pos2(width - CLOSE - 6.0, 6.0);
            if self.close_button(ui, Rect::from_min_size(corner, Vec2::splat(CLOSE))) {
                clicked = Some(Action::Close);
            }
        }

        let card = Rect::from_min_size(pos2(0.0, 0.0), vec2(width, height.ceil()));
        let header = first.right().max(headline);
        let pattern = self
            .backdrop
            .shapes(ui, WindowLayout::Compact, card, header, self.accent);
        for (index, clip) in strips.into_iter().zip(card_strips(card)) {
            ui.painter()
                .with_clip_rect(clip)
                .set(index, pattern.clone());
        }
        ui.painter().set(
            card_index,
            Shape::rect_filled(card, COMPACT_RADIUS, palette.background),
        );
        if self.state.phase != Phase::Ready {
            self.card_progress(ui, card);
        }
        ui.painter().rect_stroke(
            card,
            COMPACT_RADIUS,
            Stroke::new(1.0_f32, palette.track),
            StrokeKind::Inside,
        );
        (clicked, height)
    }

    /// Headline and explanation. Returns the right edge of the headline.
    fn headings(&self, ui: &mut Ui, headline: f32, text: f32) -> f32 {
        let secondary = Palette::of(ui.visuals().dark_mode).secondary;
        let right = ui
            .label(
                RichText::new(self.headline())
                    .strong()
                    .family(medium())
                    .size(headline),
            )
            .rect
            .right();
        ui.label(
            RichText::new(self.explanation())
                .size(text)
                .color(secondary),
        );
        right
    }

    /// Versions on one line, after an optional prefix.
    fn version_line(&self, ui: &Ui, prefix: &str, size: f32) -> LayoutJob {
        let palette = Palette::of(ui.visuals().dark_mode);
        let (current, new) = self.versions();
        let mut job = LayoutJob::default();
        let mut add = |text: &str, family: FontFamily, color: Color32| {
            job.append(
                text,
                0.0,
                TextFormat::simple(FontId::new(size, family), color),
            );
        };
        let current = format!("{prefix}{current} → ");
        add(&current, FontFamily::Proportional, palette.secondary);
        add(new, medium(), palette.text);
        job
    }

    /// Color of the current step or result.
    fn progress_color(&self, ui: &Ui) -> Color32 {
        if self.state.phase == Phase::Error {
            ui.visuals().error_fg_color
        } else if self.restart_error.is_some() {
            Palette::of(ui.visuals().dark_mode).warning
        } else {
            self.accent.color()
        }
    }

    /// Installation progress; none while the application is closing.
    fn overall(&self) -> Option<f32> {
        match (self.state.phase, self.state.stage()) {
            (Phase::Running, Stage::Closing) => None,
            (Phase::Running, _) => Some(self.state.progress()),
            // A failure is marked in full, in the error color.
            _ => Some(1.0),
        }
    }

    /// Icon inside the installation progress, with the status as a badge.
    fn ring(&self, ui: &mut Ui) {
        const SIDE: f32 = 128.0;
        const LINE: f32 = 6.0;
        let palette = Palette::of(ui.visuals().dark_mode);
        let (rect, _) = ui.allocate_exact_size(Vec2::splat(SIDE), Sense::hover());
        let center = rect.center();
        let radius = (SIDE - 2.0 * LINE) / 2.0;
        let painter = ui.painter();
        painter.circle(
            center,
            radius,
            palette.background,
            Stroke::new(LINE, palette.track),
        );
        let stroke = Stroke::new(LINE, self.progress_color(ui));
        let quarter = std::f32::consts::FRAC_PI_2;
        match self.overall() {
            _ if self.state.phase == Phase::Ready => {}
            None => {
                let time = ui.input(|input| input.time) as f32;
                arc(painter, center, radius, time * 5.0, quarter, stroke);
            }
            Some(done) if done >= 1.0 => {
                painter.circle_stroke(center, radius, stroke);
            }
            Some(done) if done > 0.0 => {
                arc(
                    painter,
                    center,
                    radius,
                    -quarter,
                    done * 4.0 * quarter,
                    stroke,
                );
            }
            Some(_) => {}
        }
        self.badge(ui, Rect::from_center_size(center, Vec2::splat(64.0)));
        if self.state.phase != Phase::Running {
            let status = Rect::from_center_size(center + Vec2::splat(45.0), Vec2::splat(27.0));
            ui.painter()
                .circle_filled(status.center(), 17.0, palette.background);
            let dark = ui.visuals().dark_mode;
            status_icon(ui, status, self.icon(), self.accent.color(), dark);
        }
    }

    fn step_state(&self, step: Stage) -> StepState {
        let stage = self.state.stage();
        let finished = self.state.phase == Phase::Success
            && (!self.can_restart() || self.restart_error.is_some());
        match self.state.phase {
            Phase::Ready => StepState::Todo,
            _ if step < stage => StepState::Done,
            _ if step > stage => StepState::Todo,
            Phase::Error => StepState::Error,
            _ if finished && self.restart_error.is_some() => StepState::Warning,
            _ if finished => StepState::Done,
            _ => StepState::Active,
        }
    }

    fn step_color(&self, ui: &Ui, state: StepState) -> Color32 {
        let palette = Palette::of(ui.visuals().dark_mode);
        match state {
            // Three shades stronger than the track, to stay visible on a pattern.
            StepState::Todo => palette.track.lerp_to_gamma(palette.secondary, 0.3),
            StepState::Active | StepState::Done => self.accent.color(),
            StepState::Warning => palette.warning,
            StepState::Error => palette.error,
        }
    }

    fn step_dots(&self, ui: &Ui, center: egui::Pos2) {
        let dots = self.step_labels().map(|(step, _)| {
            let state = self.step_state(step);
            let width = if state == StepState::Active {
                22.0
            } else {
                8.0
            };
            (width, self.step_color(ui, state))
        });
        let total: f32 = dots.iter().map(|(width, _)| width).sum::<f32>() + 16.0;
        let mut left = center.x - total / 2.0;
        for (width, color) in dots {
            let dot = Rect::from_min_size(pos2(left, center.y - 4.0), vec2(width, 8.0));
            ui.painter().rect_filled(dot, CornerRadius::same(4), color);
            left += width + 8.0;
        }
    }

    fn step_list(&self, ui: &mut Ui) {
        const ROW: f32 = 36.0;
        let palette = Palette::of(ui.visuals().dark_mode);
        let dark = ui.visuals().dark_mode;
        let accent = self.accent.color();
        let (list, _) =
            ui.allocate_exact_size(vec2(ui.available_width(), 3.0 * ROW), Sense::hover());
        let painter = ui.painter();
        for (index, (step, label)) in self.step_labels().into_iter().enumerate() {
            let state = self.step_state(step);
            let middle = list.top() + (index as f32 + 0.5) * ROW;
            let bullet =
                Rect::from_center_size(pos2(list.left() + 11.0, middle), Vec2::splat(22.0));
            let icon = match state {
                StepState::Todo => None,
                StepState::Active => Some(Icon::Busy),
                StepState::Done => Some(Icon::Done),
                StepState::Warning => Some(Icon::Warning),
                StepState::Error => Some(Icon::Error),
            };
            if let Some(icon) = icon {
                status_icon(ui, bullet.shrink(1.0), icon, accent, dark);
            } else {
                let color = self.step_color(ui, state);
                painter.circle_stroke(bullet.center(), 9.0, Stroke::new(2.0_f32, color));
            }
            if index < 2 {
                let color = if state == StepState::Done {
                    accent
                } else {
                    palette.track
                };
                painter.vline(
                    bullet.center().x,
                    middle + 11.0..=middle + ROW - 11.0,
                    Stroke::new(2.0_f32, color),
                );
            }
            let (family, color) = match state {
                StepState::Active => (medium(), palette.text),
                StepState::Todo => (FontFamily::Proportional, palette.secondary),
                _ => (FontFamily::Proportional, palette.text),
            };
            let text = painter.text(
                pos2(list.left() + 34.0, middle),
                egui::Align2::LEFT_CENTER,
                label,
                FontId::new(14.0, family),
                color,
            );
            if state == StepState::Active && step != Stage::Closing {
                let done = if step == Stage::Installing {
                    self.state.progress()
                } else {
                    self.state.restart_progress()
                };
                let bar = Rect::from_x_y_ranges(
                    text.right() + 16.0..=list.right(),
                    middle - 3.0..=middle + 3.0,
                );
                painter.rect_filled(bar, CornerRadius::same(3), palette.track);
                let filled = Rect::from_min_size(bar.min, vec2(bar.width() * done, bar.height()));
                painter.rect_filled(filled, CornerRadius::same(3), accent);
            }
        }
    }

    /// Icon, name and versions on the pattern, at the left of the split window.
    fn side_panel(&self, ui: &mut Ui, height: f32) {
        const MARGIN: f32 = 16.0;
        let palette = Palette::of(ui.visuals().dark_mode);
        let window = ui.ctx().screen_rect();
        let panel = Rect::from_min_size(window.min, vec2(SPLIT_PANEL, window.height().max(height)));
        ui.painter()
            .rect_filled(panel, CornerRadius::ZERO, palette.panel);
        let pattern = self
            .backdrop
            .shapes(ui, WindowLayout::Split, panel, 0.0, self.accent);
        ui.painter().with_clip_rect(panel).add(pattern);
        ui.painter().vline(
            panel.right() - 0.5,
            panel.y_range(),
            Stroke::new(1.0_f32, palette.track),
        );
        let center = pos2(panel.center().x, 114.0);
        self.badge(ui, Rect::from_center_size(center, Vec2::splat(72.0)));
        let texts = pos2(MARGIN, height - 24.0 - 38.0);
        column(ui, texts, SPLIT_PANEL - 2.0 * MARGIN, Align::Center, |ui| {
            ui.spacing_mut().item_spacing.y = 4.0;
            let name = RichText::new(self.app_name())
                .strong()
                .family(medium())
                .size(15.0);
            ui.add(egui::Label::new(name).truncate());
            ui.add(egui::Label::new(self.version_line(ui, "", 13.0)).truncate());
        });
    }

    /// Progress along the bottom edge of the notification.
    fn card_progress(&self, ui: &Ui, card: Rect) {
        let track = Palette::of(ui.visuals().dark_mode).track;
        let bar = card.with_min_y(card.bottom() - 4.0);
        let filled = match self.overall() {
            None => indeterminate(bar, ui.input(|input| input.time) as f32),
            Some(done) => bar.with_max_x(bar.left() + bar.width() * done),
        };
        // The whole card, clipped: the bar follows its rounded corners.
        for (clip, color) in [(bar, track), (filled, self.progress_color(ui))] {
            if clip.is_positive() {
                ui.painter()
                    .with_clip_rect(clip)
                    .rect_filled(card, COMPACT_RADIUS, color);
            }
        }
    }

    fn close_button(&self, ui: &mut Ui, rect: Rect) -> bool {
        let label = &self.messages().close;
        let response = ui.put(rect, egui::Button::new("").frame(false));
        response.widget_info(|| WidgetInfo::labeled(WidgetType::Button, true, label));
        let stroke = Stroke::new(1.6_f32, ui.visuals().strong_text_color());
        if response.hovered() || response.has_focus() {
            let hover = ui.visuals().strong_text_color().gamma_multiply(0.12);
            ui.painter().rect_filled(rect, CornerRadius::same(8), hover);
        }
        let center = rect.center();
        for arm in [vec2(4.0, 4.0), vec2(4.0, -4.0)] {
            ui.painter()
                .line_segment([center - arm, center + arm], stroke);
        }
        response.clicked()
    }
}

/// Lays out widgets from a corner; returns the area they cover.
fn column(
    ui: &mut Ui,
    corner: egui::Pos2,
    width: f32,
    align: Align,
    add: impl FnOnce(&mut Ui),
) -> Rect {
    // The window is fitted afterwards: its current height must not matter.
    let room = Rect::from_min_size(corner, vec2(width, 10_000.0));
    let layout = Layout::top_down(align);
    let mut child = ui.new_child(UiBuilder::new().max_rect(room).layout(layout));
    add(&mut child);
    child.min_rect()
}

/// Heights of the clipped strips along the rounded corners, from the edge.
const CORNER_STRIPS: [f32; 5] = [0.0, 1.0, 3.0, 6.0, COMPACT_RADIUS];
const CARD_STRIPS: usize = 2 * (CORNER_STRIPS.len() - 1) + 1;

/// Rectangles that together stay inside the rounded card: egui only clips to
/// rectangles, and a pattern must not show outside of the corners.
fn card_strips(card: Rect) -> [Rect; CARD_STRIPS] {
    std::array::from_fn(|index| {
        let pair = index / 2;
        if index == CARD_STRIPS - 1 {
            return card.shrink2(vec2(0.0, COMPACT_RADIUS));
        }
        let (near, far) = (CORNER_STRIPS[pair], CORNER_STRIPS[pair + 1]);
        let rise = COMPACT_RADIUS - near;
        let inset = COMPACT_RADIUS - (COMPACT_RADIUS.powi(2) - rise.powi(2)).sqrt();
        let sides = card.shrink2(vec2(inset, 0.0));
        if index % 2 == 0 {
            sides
                .with_min_y(card.top() + near)
                .with_max_y(card.top() + far)
        } else {
            sides
                .with_min_y(card.bottom() - far)
                .with_max_y(card.bottom() - near)
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strips_stay_inside_the_rounded_card() {
        let card = Rect::from_min_size(pos2(0.0, 0.0), vec2(432.0, 108.0));
        let core = card.shrink(COMPACT_RADIUS);
        for strip in card_strips(card) {
            for corner in [
                strip.left_top(),
                strip.right_top(),
                strip.left_bottom(),
                strip.right_bottom(),
            ] {
                assert!(core.distance_to_pos(corner) <= COMPACT_RADIUS + 0.01);
            }
        }
        let area: f32 = card_strips(card).iter().map(Rect::area).sum();
        assert!(area > 0.98 * card.area());
    }
}
