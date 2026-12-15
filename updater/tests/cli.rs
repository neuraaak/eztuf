use std::fs;
use std::process::Command;

use tempfile::tempdir;

#[test]
fn preview_is_read_only_and_apply_is_explicit() {
    let root = tempdir().unwrap();
    let source = root.path().join("source with spaces");
    let destination = root.path().join("destination with spaces");
    let backup = root.path().join("backup");
    fs::create_dir(&source).unwrap();
    fs::create_dir(&destination).unwrap();
    fs::write(source.join("app"), "new").unwrap();
    fs::write(destination.join("app"), "old").unwrap();
    let binary = env!("CARGO_BIN_EXE_eztuf-updater");
    let preview = Command::new(binary)
        .arg(&source)
        .arg(&destination)
        .output()
        .unwrap();
    assert!(preview.status.success());
    assert!(String::from_utf8_lossy(&preview.stdout).contains("Preview: 1"));
    assert_eq!(fs::read_to_string(destination.join("app")).unwrap(), "old");
    assert!(!backup.exists());
    let invalid = Command::new(binary)
        .arg(&source)
        .arg(&destination)
        .arg("--apply")
        .output()
        .unwrap();
    assert!(!invalid.status.success());
    assert_eq!(fs::read_to_string(destination.join("app")).unwrap(), "old");
    let applied = Command::new(binary)
        .arg(&source)
        .arg(&destination)
        .args(["--apply", "--backup"])
        .arg(&backup)
        .output()
        .unwrap();
    assert!(
        applied.status.success(),
        "{}",
        String::from_utf8_lossy(&applied.stderr)
    );
    assert_eq!(fs::read_to_string(destination.join("app")).unwrap(), "new");
    assert_eq!(
        fs::read_to_string(backup.join("originals/app")).unwrap(),
        "old"
    );
}
