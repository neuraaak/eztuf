#![forbid(unsafe_code)]

use std::env;
use std::io;
use std::path::PathBuf;
use std::process::ExitCode;

use eztuf_updater::InstallPlan;

const USAGE: &str = "Usage: eztuf-updater SOURCE DESTINATION [--apply --backup NEW_DIRECTORY]\n\nDefaults to a read-only preview. Before --apply, stop the application and\nensure SOURCE contains only an extracted update already verified by TUF.\nThe backup parent must exist on the destination filesystem.\nThis experimental CLI does not wait for, restart or elevate an application.";

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    if args.len() == 1 && args[0] == "--help" {
        println!("{USAGE}");
        return Ok(());
    }
    if args.len() == 1 && args[0] == "--version" {
        println!("eztuf-updater {}", env!("CARGO_PKG_VERSION"));
        return Ok(());
    }
    let apply = args.len() == 5 && args[2] == "--apply" && args[3] == "--backup";
    if args.len() != 2 && !apply {
        return Err(io::Error::new(io::ErrorKind::InvalidInput, USAGE).into());
    }
    let plan = InstallPlan::new(PathBuf::from(&args[0]), PathBuf::from(&args[1]))?;
    if !apply {
        println!(
            "Preview: {} file(s) to install; no files changed.",
            plan.file_count()
        );
        for path in plan.files() {
            println!("  Copy {}", path.display());
        }
        return Ok(());
    }
    let report = plan.apply(PathBuf::from(&args[4]), |progress| {
        println!(
            "[{}/{}] {}",
            progress.completed_files,
            progress.total_files,
            progress.path.display()
        );
        Ok(())
    })?;
    println!(
        "Installed {} file(s). Originals retained in {}",
        report.installed_files,
        report.backup_dir.display()
    );
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("{error}");
            ExitCode::FAILURE
        }
    }
}
