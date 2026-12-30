#![forbid(unsafe_code)]
#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]

use eframe::egui;
use eztuf_updater_gui::{Options, Preview, icon};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--help"] {
        println!(
            "Usage: eztuf-updater-gui (--demo [--scenario success|no-restart|error] | --install REQUEST) [--theme light|dark|system] [--accent \"#RRGGBB\"] [--language system|en|fr] [--buttons rounded|pill|square] [--icon FILE] [--background plain|cubes|data|matrix|ripple|contours|circuit|orbits]"
        );
        return Ok(());
    }
    let options = Options::parse(args)
        .map_err(|message| std::io::Error::new(std::io::ErrorKind::InvalidInput, message))?;
    // Demo and real installation share the same window, fitted to its content.
    let icon = options.icon.as_deref().and_then(icon::load);
    let mut viewport = egui::ViewportBuilder::default()
        .with_inner_size([460.0, 240.0])
        .with_resizable(false);
    if let Some(icon) = &icon {
        viewport = viewport.with_icon(icon.window());
    }
    let native = eframe::NativeOptions {
        viewport,
        centered: true,
        ..Default::default()
    };
    eframe::run_native(
        "eztuf",
        native,
        Box::new(move |cc| Ok(Box::new(Preview::new(cc, options, icon.as_ref())?))),
    )?;
    Ok(())
}
