#![forbid(unsafe_code)]
#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]

use eframe::egui::{self, pos2};
use eztuf_updater_gui::{Options, Preview, WindowLayout, icon};

/// Between the notification and the edges of the screen.
const SCREEN_MARGIN: f32 = 20.0;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--help"] {
        println!(
            "Usage: eztuf-updater-gui (--demo [--scenario success|no-restart|error] | --install REQUEST) [--theme light|dark|system] [--accent \"#RRGGBB\"] [--language system|en|fr] [--layout classic|centered|split|compact] [--buttons rounded|pill|square] [--icon FILE] [--background plain|cubes|data|matrix|ripple|contours|circuit|orbits]"
        );
        return Ok(());
    }
    let options = Options::parse(args)
        .map_err(|message| std::io::Error::new(std::io::ErrorKind::InvalidInput, message))?;
    // Demo and real installation share the same window, fitted to its content.
    let icon = options.icon.as_deref().and_then(icon::load);
    let mut viewport = egui::ViewportBuilder::default()
        .with_inner_size(options.layout.size())
        .with_resizable(false);
    if let Some(icon) = &icon {
        viewport = viewport.with_icon(icon.window());
    }
    let mut native = eframe::NativeOptions {
        viewport,
        centered: true,
        ..Default::default()
    };
    if options.layout == WindowLayout::Compact {
        native.viewport = native
            .viewport
            .with_decorations(false)
            .with_transparent(true)
            .with_always_on_top();
        // eframe has just centered the window: its left margin gives the width
        // of the monitor, and the window opens directly in the corner.
        native.window_builder = Some(Box::new(|viewport| match viewport.position {
            Some(centered) => {
                viewport.with_position(pos2(2.0 * centered.x - SCREEN_MARGIN, SCREEN_MARGIN))
            }
            None => viewport,
        }));
    }
    eframe::run_native(
        "eztuf",
        native,
        Box::new(move |cc| Ok(Box::new(Preview::new(cc, options, icon.as_ref())?))),
    )?;
    Ok(())
}
