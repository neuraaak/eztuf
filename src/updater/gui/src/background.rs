//! Decorative window backgrounds, drawn in the accent color.
//!
//! Patterns are strong where the layout has no text, and nearly gone elsewhere.
//! They are painted in opaque colors, mixed from the background and the accent:
//! overlaps never add up, so [`Tint`] alone bounds the contrast lost by a text.
use std::f32::consts::{FRAC_PI_2, FRAC_PI_3, PI, TAU};
use std::time::Duration;

use eframe::egui::{
    self, Color32, CornerRadius, FontId, Pos2, Rect, Shape, Stroke, Vec2, pos2, vec2,
};

use crate::config::{Accent, WindowLayout, luminance};
use crate::style::Palette;

/// WCAG AA for normal text.
const MIN_CONTRAST: f32 = 4.5;
const WAVE_LIFE: f32 = 1.6;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Background {
    #[default]
    Plain,
    /// Nested isometric cubes.
    Cubes,
    /// Network of linked nodes.
    Data,
    /// Falling characters.
    Matrix,
    /// Flow of dashes that swirls and ripples around the pointer.
    Ripple,
    /// Contour lines of a map.
    Contours,
    /// Chip, traces and pulses.
    Circuit,
    /// Bodies orbiting a core.
    Orbits,
}

impl Background {
    pub const ALL: [Self; 8] = [
        Self::Plain,
        Self::Cubes,
        Self::Data,
        Self::Matrix,
        Self::Ripple,
        Self::Contours,
        Self::Circuit,
        Self::Orbits,
    ];

    pub fn name(self) -> &'static str {
        match self {
            Self::Plain => "plain",
            Self::Cubes => "cubes",
            Self::Data => "data",
            Self::Matrix => "matrix",
            Self::Ripple => "ripple",
            Self::Contours => "contours",
            Self::Circuit => "circuit",
            Self::Orbits => "orbits",
        }
    }

    pub fn from_name(name: &str) -> Option<Self> {
        Self::ALL
            .into_iter()
            .find(|background| background.name() == name)
    }
}

/// Mixes the accent into the window background, by position.
#[derive(Clone, Copy, Debug)]
pub struct Tint {
    layout: WindowLayout,
    background: Color32,
    accent: Color32,
    width: f32,
    /// Where the texts beside the pattern end; it grows from there.
    clear: f32,
    /// Strongest mix that keeps secondary texts readable.
    limit: f32,
}

impl Tint {
    pub fn new(layout: WindowLayout, dark: bool, accent: Accent, width: f32, header: f32) -> Self {
        let palette = Palette::of(dark);
        let background = if layout == WindowLayout::Split {
            palette.panel
        } else {
            palette.background
        };
        let accent = accent.color();
        let start = if layout == WindowLayout::Compact {
            0.7
        } else {
            0.32
        };
        let text = luminance(palette.secondary) + 0.05;
        let readable = |step: &u8| {
            let behind = luminance(mix(background, accent, f32::from(*step) / 100.0)) + 0.05;
            text.max(behind) / text.min(behind) >= MIN_CONTRAST
        };
        let limit = (1..=100).take_while(readable).last().unwrap_or(0);
        Self {
            layout,
            background,
            accent,
            width,
            clear: header.max(start * width),
            limit: f32::from(limit) / 100.0,
        }
    }

    /// 1 where the pattern is alone, 0 where texts can be.
    fn free(&self, at: Pos2) -> f32 {
        let beside = || smoothstep(self.clear, self.width.max(self.clear + 1.0), at.x);
        let above = |from, to| 1.0 - smoothstep(from, to, at.y);
        match self.layout {
            WindowLayout::Classic => beside() * above(60.0, 125.0),
            WindowLayout::Centered => above(120.0, 175.0),
            WindowLayout::Split => above(200.0, 265.0),
            WindowLayout::Compact => beside() * above(16.0, 60.0),
        }
    }

    fn power(&self, at: Pos2) -> f32 {
        0.05 + 0.5 * self.free(at)
    }

    /// Exact mix, reduced where it would make a text hard to read.
    pub fn exact(&self, at: Pos2, amount: f32) -> Color32 {
        let allowed = (self.limit + self.free(at)).min(1.0);
        mix(self.background, self.accent, amount.clamp(0.0, allowed))
    }

    fn at(&self, at: Pos2, strength: f32) -> Color32 {
        self.exact(at, self.power(at) * strength)
    }
}

struct Wave {
    origin: Pos2,
    age: f32,
}

/// A background and its movement.
pub struct Backdrop {
    background: Background,
    clock: f32,
    pointer: Pos2,
    /// Fades the swirl in and out as the pointer enters and leaves.
    presence: f32,
    waves: Vec<Wave>,
    /// Where the last wave started: a still pointer sends no other.
    emitted: Option<Pos2>,
}

impl Backdrop {
    pub fn new(background: Background) -> Self {
        Self {
            background,
            clock: 0.0,
            pointer: Pos2::ZERO,
            presence: 0.0,
            waves: Vec::new(),
            emitted: None,
        }
    }

    pub fn background(&self) -> Background {
        self.background
    }

    /// Moves the pattern while `busy`, and the ripples of the pointer at any
    /// time. Returns true while ripples still need frames.
    pub fn advance(&mut self, delta: Duration, busy: bool, pointer: Option<Pos2>) -> bool {
        // Nothing is drawn while idle: the next frame must not jump ahead.
        let delta = delta.as_secs_f32().min(0.1);
        if busy {
            self.clock += delta;
        }
        if self.background != Background::Ripple {
            return false;
        }
        for wave in &mut self.waves {
            wave.age += delta;
        }
        self.waves.retain(|wave| wave.age < WAVE_LIFE);
        if let Some(pointer) = pointer {
            self.pointer = pointer;
            self.presence = (self.presence + 4.0 * delta).min(1.0);
            if self
                .emitted
                .is_none_or(|origin| origin.distance(pointer) > 34.0)
            {
                self.emitted = Some(pointer);
                if self.waves.len() == 8 {
                    self.waves.remove(0);
                }
                self.waves.push(Wave {
                    origin: pointer,
                    age: 0.0,
                });
            }
        } else {
            self.emitted = None;
            self.presence = (self.presence - 2.0 * delta).max(0.0);
        }
        let settled = if pointer.is_some() { 1.0 } else { 0.0 };
        !self.waves.is_empty() || self.presence != settled
    }

    /// Pattern covering `area`, from the origin of the window. `header` is where
    /// the texts beside it end, in the layouts that have some.
    pub fn shapes(
        &self,
        ui: &egui::Ui,
        layout: WindowLayout,
        area: Rect,
        header: f32,
        accent: Accent,
    ) -> Shape {
        let tint = Tint::new(layout, ui.visuals().dark_mode, accent, area.width(), header);
        let time = self.clock;
        // The icon, or the close button of the notification.
        let focus = match layout {
            WindowLayout::Classic => None,
            WindowLayout::Centered => Some(pos2(area.width() / 2.0, 96.0)),
            WindowLayout::Split => Some(pos2(area.width() / 2.0, 114.0)),
            WindowLayout::Compact => Some(pos2(area.width() - 22.0, 22.0)),
        };
        let focus = |x: f32, y: f32| focus.unwrap_or(pos2(x, y));
        Shape::Vec(match self.background {
            Background::Plain => Vec::new(),
            Background::Cubes => cubes(area, &tint, time),
            Background::Data => data(area, &tint, time),
            Background::Matrix => matrix(ui.painter(), area, &tint, time),
            Background::Ripple => self.ripple(area, &tint),
            Background::Contours => contours(area, &tint, time, focus(area.width() * 0.86, 46.0)),
            Background::Circuit => circuit(area, &tint, time, focus(area.width() - 67.0, 47.0)),
            Background::Orbits => orbits(area, &tint, time, focus(area.width() - 72.0, 46.0)),
        })
    }

    fn ripple(&self, area: Rect, tint: &Tint) -> Vec<Shape> {
        const GRID: f32 = 14.0;
        let time = self.clock;
        let mut shapes = Vec::new();
        for row in 0..steps(area.height(), GRID) {
            for column in 0..steps(area.width(), GRID) {
                let at = pos2(column as f32 + 0.5, row as f32 + 0.5) * GRID;
                let mut angle = 1.1 * (at.x * 0.012 + time * 0.5).sin()
                    + 0.9 * (at.y * 0.022 - at.x * 0.006 + time * 0.4).cos();
                let mut shift = Vec2::ZERO;
                let mut lift = 0.0;
                if self.presence > 0.0 {
                    // Near the pointer, the flow turns around it.
                    let away = at - self.pointer;
                    let near = self.presence * (-away.length_sq() / 3600.0).exp();
                    let turn = away.angle() + FRAC_PI_2 - angle;
                    angle += turn.sin().atan2(turn.cos()) * near;
                    lift += near * 0.7;
                }
                for wave in &self.waves {
                    let away = at - wave.origin;
                    let offset = (away.length() - wave.age * 120.0) / 13.0;
                    if offset.abs() < 3.0 {
                        let crest = (-offset * offset).exp() * (1.0 - wave.age / WAVE_LIFE);
                        shift += away.normalized() * crest * 5.0;
                        lift += crest;
                    }
                }
                let lift = lift.min(1.0);
                let power = tint.power(at);
                let color = tint.exact(at, power * 1.3 + lift * (0.1 + 0.9 * (power - 0.05)));
                let half = Vec2::angled(angle) * (2.6 + 1.6 * lift);
                shapes.push(segment(
                    at + shift - half,
                    at + shift + half,
                    1.4 + 1.2 * lift,
                    color,
                ));
            }
        }
        shapes
    }
}

fn cubes(area: Rect, tint: &Tint, time: f32) -> Vec<Shape> {
    const RADIUS: f32 = 26.0;
    let width = RADIUS * 3.0_f32.sqrt();
    let mut shapes = Vec::new();
    let mut cube = |center: Pos2, radius: f32, nested: bool, strength: f32| {
        let corner =
            |i: usize| center + radius * Vec2::angled(FRAC_PI_3 * (i % 6) as f32 - FRAC_PI_2);
        // A nested cube is seen from inside: its faces are turned by half.
        let first = if nested { 2 } else { 5 };
        for (face, shade) in [1.0, 0.62, 0.3].into_iter().enumerate() {
            let start = first + 2 * face;
            shapes.push(Shape::convex_polygon(
                vec![center, corner(start), corner(start + 1), corner(start + 2)],
                tint.at(center, shade * strength),
                Stroke::NONE,
            ));
        }
    };
    for row in -1..=steps(area.height() + RADIUS, RADIUS * 1.5) as i32 {
        for column in -1..=steps(area.width(), width) as i32 {
            let shift = if row % 2 == 0 { 0.0 } else { width / 2.0 };
            let center = pos2(column as f32 * width + shift, row as f32 * RADIUS * 1.5);
            let glow = 0.8 + 0.2 * (time * 1.4 + center.x * 0.02 - center.y * 0.03).sin();
            cube(center, RADIUS - 0.6, false, glow);
            if noise(column, row) > 0.45 {
                cube(center, RADIUS * 0.52, true, glow);
            }
        }
    }
    shapes
}

fn data(area: Rect, tint: &Tint, time: f32) -> Vec<Shape> {
    const CELL: f32 = 40.0;
    let mut nodes = Vec::new();
    for row in -1..=steps(area.height(), CELL) as i32 {
        for column in -1..=steps(area.width(), CELL) as i32 {
            let (a, b) = (noise(column, row), noise(row + 9, column + 4));
            let at = pos2(
                (column as f32 + 0.15 + 0.7 * a) * CELL + 3.0 * (time * 0.7 + a * 9.0).sin(),
                (row as f32 + 0.15 + 0.7 * b) * CELL + 3.0 * (time * 0.6 + b * 9.0).cos(),
            );
            nodes.push((at, a, b));
        }
    }
    let mut shapes = Vec::new();
    for (index, &(from, a, _)) in nodes.iter().enumerate() {
        for &(to, _, b) in &nodes[index + 1..] {
            if from.distance(to) > CELL * 1.35 {
                continue;
            }
            let color = tint.at(from.lerp(to, 0.5), 0.75);
            shapes.push(segment(from, to, 1.0, color));
            let seed = noise((a * 5000.0) as i32, (b * 5000.0) as i32);
            if seed > 0.6 {
                let pulse = from.lerp(to, (time * 0.45 + seed * 7.0).fract());
                shapes.push(Shape::circle_filled(pulse, 1.8, tint.at(pulse, 1.7)));
            }
        }
    }
    for (at, a, b) in nodes {
        shapes.push(Shape::circle_filled(at, 1.6 + 2.2 * a, tint.at(at, 1.5)));
        if b > 0.75 {
            shapes.push(Shape::circle_stroke(
                at,
                7.0,
                Stroke::new(1.0_f32, tint.at(at, 0.9)),
            ));
        }
    }
    shapes
}

fn matrix(painter: &egui::Painter, area: Rect, tint: &Tint, time: f32) -> Vec<Shape> {
    const COLUMN: f32 = 12.0;
    const ROW: f32 = 15.0;
    let glyphs: Vec<_> = "01<>/=+*#{}[]7A3F"
        .chars()
        .map(|glyph| {
            let font = FontId::monospace(12.0);
            painter.layout_no_wrap(glyph.into(), font, Color32::PLACEHOLDER)
        })
        .collect();
    let mut shapes = Vec::new();
    for column in 0..steps(area.width(), COLUMN) as i32 {
        let trail = 7 + (noise(column, 1) * 9.0) as i32;
        let cycle = trail + 3 + (noise(column, 5) * 6.0) as i32;
        let speed = 3.0 + 5.0 * noise(column, 2);
        let head = (noise(column, 3) * cycle as f32 + time * speed) as i32;
        for row in 0..steps(area.height(), ROW) as i32 {
            let behind = (head - row).rem_euclid(cycle);
            if behind > trail {
                continue;
            }
            let at = pos2((column as f32 + 0.5) * COLUMN, (row as f32 + 0.5) * ROW);
            let strength = if behind == 0 {
                1.9
            } else {
                1.7 * (1.0 - behind as f32 / (trail + 1) as f32)
            };
            let index = (noise(column, row + 20) * glyphs.len() as f32) as usize;
            let glyph = glyphs[index.min(glyphs.len() - 1)].clone();
            let corner = at - glyph.size() / 2.0;
            shapes.push(Shape::galley(corner, glyph, tint.at(at, strength)));
        }
    }
    shapes
}

fn contours(area: Rect, tint: &Tint, time: f32, summit: Pos2) -> Vec<Shape> {
    const CELL: f32 = 6.0;
    const STEP: f32 = 0.16;
    let height = |x: f32, y: f32| {
        1.5 * (-pos2(x, y).distance_sq(summit) / 9000.0).exp()
            + 0.5 * (x * 0.019 + time * 0.25 + 1.2 * (y * 0.016).sin()).sin()
            + 0.45 * (y * 0.03 - time * 0.2 + x * 0.011).sin()
            + 0.25 * ((x - y) * 0.028 + time * 0.15).sin()
    };
    let columns = steps(area.width(), CELL) + 1;
    let rows = steps(area.height(), CELL) + 1;
    let heights: Vec<f32> = (0..columns * rows)
        .map(|i| height((i % columns) as f32 * CELL, (i / columns) as f32 * CELL))
        .collect();
    let mut shapes = Vec::new();
    // Marching squares: join the points where a level crosses the cell edges.
    for row in 0..rows - 1 {
        for column in 0..columns - 1 {
            let at = pos2(column as f32, row as f32) * CELL;
            let corner = |x: usize, y: usize| {
                (
                    at + vec2(x as f32, y as f32) * CELL,
                    heights[(row + y) * columns + column + x],
                )
            };
            let corners = [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1)];
            let low = corners.iter().fold(f32::MAX, |low, c| low.min(c.1));
            let high = corners.iter().fold(f32::MIN, |high, c| high.max(c.1));
            for index in (low / STEP).ceil() as i32..=(high / STEP).floor() as i32 {
                let level = index as f32 * STEP;
                let crossings: Vec<Pos2> = [(0, 1), (1, 2), (3, 2), (0, 3)]
                    .into_iter()
                    .map(|(a, b)| (corners[a], corners[b]))
                    .filter(|(a, b)| (a.1 < level) != (b.1 < level))
                    .map(|(a, b)| a.0.lerp(b.0, (level - a.1) / (b.1 - a.1)))
                    .collect();
                let (width, strength) = if index % 4 == 0 {
                    (1.8, 1.5)
                } else {
                    (1.0, 1.0)
                };
                for ends in crossings.chunks_exact(2) {
                    let color = tint.at(at, strength);
                    shapes.push(segment(ends[0], ends[1], width, color));
                }
            }
        }
    }
    shapes
}

fn circuit(area: Rect, tint: &Tint, time: f32, center: Pos2) -> Vec<Shape> {
    const SIDE: f32 = 50.0;
    let chip = Rect::from_center_size(center, Vec2::splat(SIDE));
    let mut routes: Vec<Vec<Pos2>> = Vec::new();
    for pin in 0..5 {
        let i = pin as f32;
        let (x, y) = (chip.left() + 7.0 + i * 9.0, chip.top() + 7.0 + i * 9.0);
        let bend = (2.0 - i) * 9.0;
        let turn = chip.left() - 26.0 - i * 4.0 - bend.abs();
        let end = turn - bend.abs();
        routes.push(vec![
            pos2(chip.left(), y),
            pos2(turn, y),
            pos2(end, y - bend),
            pos2(end - 90.0 - noise(pin, 3) * 150.0, y - bend),
        ]);
        let turn = chip.bottom() + 22.0 + (4.0 - i) * 4.0;
        let bend = 30.0 + i * 26.0;
        routes.push(vec![
            pos2(x, chip.bottom()),
            pos2(x, turn),
            pos2(x - bend, turn + bend),
            pos2(x - bend, turn + bend + 40.0 + noise(pin, 8) * 90.0),
        ]);
        routes.push(vec![pos2(chip.right(), y), pos2(area.width() + 6.0, y)]);
        routes.push(vec![pos2(x, chip.top()), pos2(x, -6.0)]);
    }
    for index in 0..9 {
        let y = 96.0 + index as f32 * 19.0 + noise(index, 1) * 6.0;
        let turn = 24.0 + noise(index, 2) * 90.0;
        let bend = if noise(index, 4) > 0.5 { 12.0 } else { -12.0 };
        routes.push(vec![
            pos2(-6.0, y),
            pos2(turn, y),
            pos2(turn + 12.0, y + bend),
            pos2(turn + 40.0 + noise(index, 6) * 90.0, y + bend),
        ]);
    }
    let mut shapes = Vec::new();
    let disc = |shapes: &mut Vec<Shape>, at: Pos2, radius: f32, strength: f32| {
        shapes.push(Shape::circle_filled(at, radius, tint.at(at, strength)));
    };
    for (index, route) in routes.iter().enumerate() {
        for ends in route.windows(2) {
            // Short pieces, so that a trace fades along its way.
            let pieces = steps(ends[0].distance(ends[1]), 12.0).max(1);
            for piece in 0..pieces {
                let from = ends[0].lerp(ends[1], piece as f32 / pieces as f32);
                let to = ends[0].lerp(ends[1], (piece + 1) as f32 / pieces as f32);
                shapes.push(segment(from, to, 1.3, tint.at(from.lerp(to, 0.5), 1.0)));
            }
        }
        let end = route[route.len() - 1];
        if end.x > 0.0 && end.x < area.width() && end.y > 0.0 {
            disc(&mut shapes, end, 3.4, 1.3);
            shapes.push(Shape::circle_filled(end, 1.4, tint.background));
        }
        let length: f32 = route.windows(2).map(|ends| ends[0].distance(ends[1])).sum();
        // The extra distance is a pause between two pulses.
        let mut left = (time * 70.0 + noise(index as i32, 12) * 260.0) % (length + 120.0);
        for ends in route.windows(2) {
            let distance = ends[0].distance(ends[1]);
            if left <= distance {
                disc(
                    &mut shapes,
                    ends[0].lerp(ends[1], left / distance),
                    2.4,
                    1.9,
                );
                break;
            }
            left -= distance;
        }
    }
    for (inset, radius, strength) in [
        (0.0, 6, 1.5),
        (3.0, 4, 0.55),
        (15.0, 3, 1.5 + 0.3 * (time * 3.0).sin()),
    ] {
        shapes.push(Shape::rect_filled(
            chip.shrink(inset),
            CornerRadius::same(radius),
            tint.at(chip.center(), strength),
        ));
    }
    shapes
}

fn orbits(area: Rect, tint: &Tint, time: f32, core: Pos2) -> Vec<Shape> {
    let visible = area.expand(9.0);
    let mut shapes = Vec::new();
    for index in 0..12 {
        let i = index as f32;
        let radius = 20.0 + i * 17.0 + i * i * 1.6;
        let main = index % 3 == 1;
        let pieces = steps(radius, 2.2) * 2;
        for piece in 0..pieces {
            if index % 3 == 2 && piece % 2 == 1 {
                continue;
            }
            let point =
                |piece: usize| core + radius * Vec2::angled(TAU * piece as f32 / pieces as f32);
            let (from, to) = (point(piece), point(piece + 1));
            if visible.contains(from) {
                let (width, strength) = if main { (1.8, 0.9) } else { (1.0, 0.75) };
                shapes.push(segment(from, to, width, tint.at(from, strength)));
            }
        }
        for body in 0..=index % 3 {
            let direction = if index % 2 == 0 { 14.0 } else { -14.0 };
            let angle =
                2.2 + body as f32 * 2.3 + noise(index, 1) * 2.0 * PI + time * direction / radius;
            let at = core + radius * Vec2::angled(angle);
            let size = 2.2 + 3.2 * noise(index, body + 7);
            shapes.push(Shape::circle_filled(at, size, tint.at(at, 1.6)));
        }
    }
    for (size, strength) in [(11.0, 0.8), (7.0, 1.7)] {
        shapes.push(Shape::circle_filled(core, size, tint.at(core, strength)));
    }
    shapes
}

fn segment(from: Pos2, to: Pos2, width: f32, color: Color32) -> Shape {
    Shape::line_segment([from, to], Stroke::new(width, color))
}

/// Number of steps needed to cover a length.
fn steps(length: f32, step: f32) -> usize {
    (length / step).ceil().max(0.0) as usize
}

/// Repeatable pseudo-random value in 0..1.
fn noise(a: i32, b: i32) -> f32 {
    let value = (f64::from(a) * 127.1 + f64::from(b) * 311.7).sin() * 43758.5453;
    (value - value.floor()) as f32
}

fn smoothstep(from: f32, to: f32, value: f32) -> f32 {
    let k = ((value - from) / (to - from)).clamp(0.0, 1.0);
    k * k * (3.0 - 2.0 * k)
}

fn mix(from: Color32, to: Color32, amount: f32) -> Color32 {
    let channel = |a: u8, b: u8| egui::lerp(f32::from(a)..=f32::from(b), amount).round() as u8;
    Color32::from_rgb(
        channel(from.r(), to.r()),
        channel(from.g(), to.g()),
        channel(from.b(), to.b()),
    )
}
