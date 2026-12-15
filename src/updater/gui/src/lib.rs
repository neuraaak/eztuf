//! Optional desktop prototype. The demo has no filesystem or installer access.
#![forbid(unsafe_code)]

mod config;
mod model;

pub use config::{Accent, Options, ThemeMode};
pub use model::{Demo, Phase};

use std::time::{Duration, Instant};

use eframe::egui::{self, Align, Color32, CornerRadius, FontId, Layout, RichText, Stroke, Vec2};

pub struct Preview {
    theme: ThemeMode,
    accent: Accent,
    accent_input: String,
    demo: Demo,
    last_tick: Instant,
}

impl Preview {
    pub fn new(cc: &eframe::CreationContext<'_>, options: Options) -> Self {
        cc.egui_ctx.set_theme(options.theme.preference());
        Self {
            theme: options.theme,
            accent: options.accent,
            accent_input: options.accent.hex(),
            demo: Demo::default(),
            last_tick: Instant::now(),
        }
    }

    fn appearance(&mut self, ui: &mut egui::Ui, dark: bool) {
        card(dark).show(ui, |ui| {
            ui.label(RichText::new("À votre image").strong().size(14.0));
            ui.add_space(3.0);
            ui.horizontal(|ui| {
                ui.label("Thème");
                egui::ComboBox::from_id_salt("theme")
                    .selected_text(self.theme.label())
                    .width(100.0)
                    .show_ui(ui, |ui| {
                        for mode in [ThemeMode::System, ThemeMode::Light, ThemeMode::Dark] {
                            ui.selectable_value(&mut self.theme, mode, mode.label());
                        }
                    });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let response = ui.add(
                        egui::TextEdit::singleline(&mut self.accent_input)
                            .desired_width(80.0)
                            .char_limit(7)
                            .font(egui::TextStyle::Monospace),
                    );
                    if response.changed() {
                        if let Ok(accent) = Accent::parse(&self.accent_input) {
                            self.accent = accent;
                        }
                    }
                    ui.label("Accent");
                });
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                for rgb in [
                    [108, 99, 255],
                    [37, 99, 235],
                    [0, 153, 120],
                    [218, 91, 48],
                    [206, 70, 130],
                ] {
                    let accent = Accent(rgb);
                    let (rect, response) =
                        ui.allocate_exact_size(Vec2::splat(27.0), egui::Sense::click());
                    ui.painter()
                        .circle_filled(rect.center(), 10.0, accent.color());
                    if self.accent == accent {
                        ui.painter().circle_stroke(
                            rect.center(),
                            13.0,
                            Stroke::new(1.5_f32, ui.visuals().text_color()),
                        );
                    }
                    if response.on_hover_text(accent.hex()).clicked() {
                        self.accent = accent;
                        self.accent_input = accent.hex();
                    }
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let invalid = Accent::parse(&self.accent_input).is_err();
                    if invalid {
                        ui.label(
                            RichText::new("Format : #RRGGBB")
                                .small()
                                .color(ui.visuals().error_fg_color),
                        );
                    } else {
                        ui.label(
                            RichText::new("Votre couleur, partout.")
                                .small()
                                .color(secondary(ui.visuals().dark_mode)),
                        );
                    }
                });
            });
        });
        ui.ctx().set_theme(self.theme.preference());
    }

    fn update_card(&mut self, ui: &mut egui::Ui, dark: bool) {
        card(dark).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Application exemple").strong().size(14.0));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new("1.0.0  >  1.1.0")
                            .monospace()
                            .small()
                            .color(secondary(ui.visuals().dark_mode)),
                    );
                });
            });
            ui.add_space(16.0);
            let progress = self.demo.progress();
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(match self.demo.phase {
                        Phase::Ready => "Prête à être installée",
                        Phase::Running => match self.demo.stage() {
                            0 => "Préparation de la mise à jour…",
                            1 => "Installation des nouveaux fichiers…",
                            _ => "Dernières vérifications…",
                        },
                        Phase::Success => "Mise à jour terminée",
                        Phase::Error => "Installation interrompue",
                    })
                    .size(13.0),
                );
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new(format!("{:.0} %", progress * 100.0))
                            .monospace()
                            .strong(),
                    );
                });
            });
            ui.add(
                egui::ProgressBar::new(progress)
                    .desired_height(9.0)
                    .fill(self.accent.color()),
            );
            ui.add_space(12.0);
            ui.columns(3, |columns| {
                for (index, label) in ["Préparer", "Installer", "Terminer"].iter().enumerate() {
                    columns[index].horizontal(|ui| {
                        let (rect, _) =
                            ui.allocate_exact_size(Vec2::splat(8.0), egui::Sense::hover());
                        let active = self.demo.phase == Phase::Success
                            || (self.demo.phase != Phase::Ready && index <= self.demo.stage());
                        ui.painter().circle_filled(
                            rect.center(),
                            3.0,
                            if active {
                                self.accent.color()
                            } else {
                                ui.visuals().weak_text_color()
                            },
                        );
                        ui.label(RichText::new(*label).small());
                    });
                }
            });
            ui.add_space(20.0);
            if self.demo.phase == Phase::Error {
                ui.label(
                    RichText::new("L’erreur est simulée. Aucun fichier n’a été modifié.")
                        .color(ui.visuals().error_fg_color)
                        .size(12.0),
                );
                ui.add_space(8.0);
            }
            let running = self.demo.phase == Phase::Running;
            let button = egui::Button::new(
                RichText::new(match self.demo.phase {
                    Phase::Ready => "Lancer la démo",
                    Phase::Running => "Mise à jour en cours…",
                    Phase::Success => "Rejouer la démo",
                    Phase::Error => "Réessayer",
                })
                .strong()
                .color(self.accent.foreground()),
            )
            .fill(self.accent.color())
            .min_size(egui::vec2(ui.available_width(), 43.0))
            .corner_radius(10);
            let clicked = ui
                .with_layout(Layout::top_down(Align::Center), |ui| {
                    ui.add_enabled(!running, button).clicked()
                })
                .inner;
            if clicked {
                self.demo.start();
                self.last_tick = Instant::now();
            }
        });
    }
}

impl eframe::App for Preview {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        let now = Instant::now();
        self.demo
            .advance(now.saturating_duration_since(self.last_tick));
        self.last_tick = now;
        if self.demo.phase == Phase::Running {
            ctx.request_repaint_after(Duration::from_millis(33));
        }
        let accent = self.accent.color();
        ctx.style_mut(|style| {
            for (text_style, size) in [
                (egui::TextStyle::Small, 11.0),
                (egui::TextStyle::Body, 14.0),
                (egui::TextStyle::Button, 14.0),
                (egui::TextStyle::Monospace, 12.0),
            ] {
                style
                    .text_styles
                    .insert(text_style, FontId::proportional(size));
            }
            style.spacing.item_spacing = egui::vec2(10.0, 10.0);
            style.visuals.error_fg_color = if style.visuals.dark_mode {
                Color32::from_rgb(255, 150, 141)
            } else {
                Color32::from_rgb(170, 45, 45)
            };
            style.visuals.selection.bg_fill = accent;
            style.visuals.selection.stroke = Stroke::new(1.0_f32, self.accent.foreground());
            style.visuals.widgets.active.bg_stroke = Stroke::new(1.5_f32, accent);
            style.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, accent);
        });
        let dark = ctx.style().visuals.dark_mode;
        let background = if dark {
            Color32::from_rgb(18, 21, 28)
        } else {
            Color32::from_rgb(246, 247, 251)
        };
        egui::CentralPanel::default()
            .frame(
                egui::Frame::new()
                    .fill(background)
                    .inner_margin(egui::Margin::same(28)),
            )
            .show(ctx, |ui| {
                let content_width = ui.available_width().min(514.0);
                let offset = ((ui.available_width() - content_width) / 2.0).max(0.0);
                let rect = egui::Rect::from_min_size(
                    ui.cursor().min + egui::vec2(offset, 0.0),
                    egui::vec2(content_width, ui.available_height()),
                );
                ui.scope_builder(egui::UiBuilder::new().max_rect(rect), |ui| {
                    egui::ScrollArea::vertical().show(ui, |ui| {
                        header(ui, self.accent);
                        ui.add_space(25.0);
                        hero(ui, &self.demo, accent, dark);
                        ui.add_space(23.0);
                        self.update_card(ui, dark);
                        ui.add_space(5.0);
                        self.appearance(ui, dark);
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            ui.label(
                                RichText::new("Démo · Aucun fichier modifié")
                                    .small()
                                    .color(secondary(ui.visuals().dark_mode)),
                            );
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui.small_button("Simuler une erreur").clicked() {
                                    self.demo.fail();
                                }
                            });
                        });
                    });
                });
            });
    }
}

fn card(dark: bool) -> egui::Frame {
    egui::Frame::new()
        .fill(if dark {
            Color32::from_rgb(27, 31, 40)
        } else {
            Color32::WHITE
        })
        .stroke(Stroke::new(
            1.0_f32,
            if dark {
                Color32::from_rgb(43, 48, 60)
            } else {
                Color32::from_rgb(226, 229, 238)
            },
        ))
        .corner_radius(16)
        .inner_margin(egui::Margin::same(20))
}

fn secondary(dark: bool) -> Color32 {
    if dark {
        Color32::from_rgb(166, 175, 195)
    } else {
        Color32::from_rgb(99, 110, 133)
    }
}

fn emblem(ui: &egui::Ui, center: egui::Pos2, phase: Phase) {
    let stroke = Stroke::new(2.2_f32, ui.visuals().text_color());
    let points = match phase {
        Phase::Success => vec![
            center + egui::vec2(-11.0, 0.0),
            center + egui::vec2(-3.0, 8.0),
            center + egui::vec2(12.0, -9.0),
        ],
        Phase::Error => {
            ui.painter()
                .circle_filled(center + egui::vec2(0.0, 11.0), 1.5, stroke.color);
            vec![
                center + egui::vec2(0.0, -11.0),
                center + egui::vec2(0.0, 4.0),
            ]
        }
        _ => {
            ui.painter().line_segment(
                [
                    center + egui::vec2(0.0, 12.0),
                    center + egui::vec2(0.0, -11.0),
                ],
                stroke,
            );
            vec![
                center + egui::vec2(-9.0, -2.0),
                center + egui::vec2(0.0, -11.0),
                center + egui::vec2(9.0, -2.0),
            ]
        }
    };
    ui.painter().add(egui::Shape::line(points, stroke));
}

fn header(ui: &mut egui::Ui, accent: Accent) {
    ui.horizontal(|ui| {
        let (rect, _) = ui.allocate_exact_size(Vec2::splat(35.0), egui::Sense::hover());
        ui.painter()
            .rect_filled(rect, CornerRadius::same(10), accent.color());
        ui.painter().text(
            rect.center(),
            egui::Align2::CENTER_CENTER,
            "e",
            FontId::proportional(27.0),
            accent.foreground(),
        );
        ui.label(RichText::new("eztuf").strong().size(22.0));
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(
                RichText::new("APERÇU")
                    .small()
                    .color(secondary(ui.visuals().dark_mode)),
            );
        });
    });
}

fn hero(ui: &mut egui::Ui, demo: &Demo, accent: Color32, dark: bool) {
    ui.vertical_centered(|ui| {
        let (rect, _) = ui.allocate_exact_size(Vec2::splat(56.0), egui::Sense::hover());
        ui.painter().circle_filled(
            rect.center(),
            28.0,
            accent.gamma_multiply(if dark { 0.18 } else { 0.10 }),
        );
        emblem(ui, rect.center(), demo.phase);
        ui.add_space(12.0);
        ui.label(
            RichText::new(match demo.phase {
                Phase::Ready => "Une mise à jour,\nen toute sérénité.",
                Phase::Running => "Votre application\nse met à jour.",
                Phase::Success => "Vous voilà à jour.",
                Phase::Error => "Réessayons ensemble.",
            })
            .size(27.0)
            .strong(),
        );
        ui.add_space(4.0);
        ui.label(
            RichText::new(match demo.phase {
                Phase::Ready => "Une expérience simple, du début à la fin.",
                Phase::Running => "Encore un instant, on s’occupe de tout.",
                Phase::Success => "Tout est prêt pour la suite.",
                Phase::Error => "Ce scénario permet de prévisualiser une erreur.",
            })
            .size(13.0)
            .color(secondary(ui.visuals().dark_mode)),
        );
    });
}
