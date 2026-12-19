use std::cell::RefCell;
use std::fs;
use std::io::{self, Cursor};
use std::process::{Command, Stdio};
use std::time::Duration;

use eztuf_updater_gui::installation::{Event, Installation, Request, execute, wait_for_parent};
use tempfile::tempdir;

fn request(root: &std::path::Path) -> Request {
    let source = root.join("source");
    let destination = root.join("destination");
    fs::create_dir(&source).unwrap();
    fs::create_dir(&destination).unwrap();
    Request {
        protocol: 1,
        source,
        destination,
        backup: root.join("backup"),
        parent_pid: 1,
        app_name: "Example".into(),
        current_version: "1".into(),
        new_version: "2".into(),
        restart: vec![],
        restart_cwd: None,
        auto_start: true,
    }
}

#[test]
fn real_installation_uses_engine_backup_and_real_progress() {
    let root = tempdir().unwrap();
    let request = request(root.path());
    fs::write(request.source.join("app"), "new").unwrap();
    fs::write(request.source.join("data"), "new data").unwrap();
    fs::write(request.destination.join("app"), "old").unwrap();
    fs::write(request.destination.join("settings"), "keep").unwrap();
    request.validate().unwrap();
    let progress = RefCell::new(Vec::new());
    execute(&request, |event| {
        if let Event::Progress { completed, total } = event {
            progress.borrow_mut().push((completed, total));
        }
    })
    .unwrap();
    assert_eq!(*progress.borrow(), [(0, 2), (1, 2)]);
    assert_eq!(
        fs::read_to_string(request.destination.join("app")).unwrap(),
        "new"
    );
    assert_eq!(
        fs::read_to_string(request.backup.join("originals/app")).unwrap(),
        "old"
    );
    assert_eq!(
        fs::read_to_string(request.destination.join("settings")).unwrap(),
        "keep"
    );
}

#[test]
fn readiness_does_not_change_application_files() {
    let root = tempdir().unwrap();
    let request = request(root.path());
    fs::write(request.source.join("app"), "new").unwrap();
    fs::write(request.destination.join("app"), "old").unwrap();
    let manifest = root.path().join("request.json");
    fs::write(
        &manifest,
        serde_json::json!({
            "protocol":1, "source":request.source, "destination":request.destination,
            "backup":request.backup,"parent_pid":1,"app_name":"Example",
            "current_version":"1","new_version":"2"
        })
        .to_string(),
    )
    .unwrap();
    let job = Installation::load(&manifest).unwrap();
    job.ready().unwrap();
    let state: serde_json::Value =
        serde_json::from_slice(&fs::read(root.path().join("state.json")).unwrap()).unwrap();
    assert_eq!(state["state"], "ready");
    assert_eq!(
        fs::read_to_string(request.destination.join("app")).unwrap(),
        "old"
    );
    assert!(!request.backup.exists());
}

#[test]
fn rejects_unknown_protocol_overlaps_and_existing_backup() {
    let root = tempdir().unwrap();
    let mut request = request(root.path());
    request.protocol = 2;
    assert!(request.validate().is_err());
    request.protocol = 1;
    request.backup = request.destination.join("backup");
    assert!(request.validate().is_err());
    request.backup = root.path().join("backup");
    fs::create_dir(&request.backup).unwrap();
    assert!(request.validate().is_err());
}

#[test]
fn closed_gate_does_not_allow_install_while_parent_is_alive() {
    let error = wait_for_parent(
        std::process::id(),
        Cursor::new(Vec::<u8>::new()),
        Duration::from_millis(200),
    )
    .unwrap_err();
    assert_eq!(error.kind(), io::ErrorKind::TimedOut);
}

#[test]
fn exited_parent_and_closed_gate_release_worker() {
    let mut child = Command::new(std::env::current_exe().unwrap())
        .arg("--list")
        .stdout(Stdio::null())
        .spawn()
        .unwrap();
    let pid = child.id();
    child.wait().unwrap();
    wait_for_parent(pid, Cursor::new(Vec::<u8>::new()), Duration::from_secs(2)).unwrap();
}

#[test]
fn unexpected_gate_data_is_rejected() {
    let error = wait_for_parent(
        std::process::id(),
        Cursor::new(vec![1]),
        Duration::from_secs(2),
    )
    .unwrap_err();
    assert_eq!(error.kind(), io::ErrorKind::InvalidInput);
}

#[test]
#[ignore = "spawned by restart_preserves_arguments_and_working_directory"]
fn restart_probe() {
    let report = serde_json::json!({
        "args": std::env::args().skip(1).collect::<Vec<_>>(),
        "cwd": std::env::current_dir().unwrap(),
    });
    fs::write("restart-probe.json.tmp", report.to_string()).unwrap();
    fs::rename("restart-probe.json.tmp", "restart-probe.json").unwrap();
}

#[test]
fn restart_preserves_arguments_and_working_directory() {
    for use_original_directory in [false, true] {
        let root = tempdir().unwrap();
        let request = request(root.path());
        let original = root.path().join("original working directory");
        fs::create_dir(&original).unwrap();
        let cwd = if use_original_directory {
            &original
        } else {
            &request.destination
        };
        let args = [
            "--exact",
            "restart_probe",
            "--ignored",
            "--nocapture",
            "--skip",
            "space & \"quotes\" ; $(no-shell)",
        ];
        let mut command = vec![
            std::env::current_exe()
                .unwrap()
                .to_str()
                .unwrap()
                .to_owned(),
        ];
        command.extend(args.iter().map(|value| (*value).to_owned()));
        let manifest = root.path().join("request.json");
        fs::write(
            &manifest,
            serde_json::json!({
                "protocol":1, "source":request.source, "destination":request.destination,
                "backup":request.backup,"parent_pid":1,"app_name":"Example",
                "current_version":"1","new_version":"2", "restart":command,
                "restart_cwd":use_original_directory.then_some(&original)
            })
            .to_string(),
        )
        .unwrap();
        Installation::load(&manifest).unwrap().restart().unwrap();
        let report = cwd.join("restart-probe.json");
        let deadline = std::time::Instant::now() + Duration::from_secs(10);
        while !report.is_file() && std::time::Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(10));
        }
        let actual: serde_json::Value = serde_json::from_slice(&fs::read(report).unwrap()).unwrap();
        assert_eq!(actual["args"], serde_json::json!(args));
        assert_eq!(
            fs::canonicalize(actual["cwd"].as_str().unwrap()).unwrap(),
            fs::canonicalize(cwd).unwrap()
        );
    }
}

#[test]
fn rejects_relative_restart_working_directory() {
    let root = tempdir().unwrap();
    let mut request = request(root.path());
    request.restart_cwd = Some("relative".into());
    assert!(request.validate().is_err());
}
