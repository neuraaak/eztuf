#![forbid(unsafe_code)]
#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]

use eframe::egui;
use eztuf_updater_gui::{Options, Preview};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--help"] {
        println!(
            "Usage: eztuf-updater-gui (--demo | --install REQUEST) [--theme light|dark|system] [--accent \"#RRGGBB\"]"
        );
        return Ok(());
    }
    let options = Options::parse(args)
        .map_err(|message| std::io::Error::new(std::io::ErrorKind::InvalidInput, message))?;
    let native = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([570.0, 680.0])
            .with_min_inner_size([460.0, 620.0]),
        ..Default::default()
    };
    eframe::run_native(
        "eztuf — Mise à jour",
        native,
        Box::new(move |cc| Ok(Box::new(Preview::new(cc, options)?))),
    )?;
    Ok(())
}
