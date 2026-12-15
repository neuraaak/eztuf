use std::fs;
use std::io;
use std::path::{Path, PathBuf};

use eztuf_updater::InstallPlan;
use tempfile::{TempDir, tempdir};

struct Fixture {
    _root: TempDir,
    source: PathBuf,
    destination: PathBuf,
    backup: PathBuf,
}

impl Fixture {
    fn new() -> Self {
        let root = tempdir().unwrap();
        let source = root.path().join("source");
        let destination = root.path().join("destination");
        let backup = root.path().join("backup");
        fs::create_dir(&source).unwrap();
        fs::create_dir(&destination).unwrap();
        Self {
            _root: root,
            source,
            destination,
            backup,
        }
    }

    fn plan(&self) -> InstallPlan {
        InstallPlan::new(&self.source, &self.destination).unwrap()
    }
}

fn put(root: &Path, path: &str, content: &str) {
    let path = root.join(path);
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, content).unwrap();
}

#[test]
fn overlay_preserves_unrelated_files_and_backs_up_originals() {
    let f = Fixture::new();
    put(&f.source, "app", "new");
    put(&f.source, "nested/data", "data");
    fs::create_dir(f.source.join("empty")).unwrap();
    put(&f.destination, "app", "old");
    put(&f.destination, "user-settings", "keep");
    let plan = f.plan();
    assert_eq!(plan.file_count(), 2);
    assert_eq!(
        fs::read_to_string(f.destination.join("app")).unwrap(),
        "old"
    );
    assert!(!f.backup.exists());
    let mut progress = Vec::new();
    let report = plan
        .apply(&f.backup, |p| {
            progress.push((p.completed_files, p.total_files));
            Ok(())
        })
        .unwrap();
    assert_eq!(report.installed_files, 2);
    assert_eq!(progress, [(0, 2), (1, 2)]);
    assert_eq!(
        fs::read_to_string(f.destination.join("app")).unwrap(),
        "new"
    );
    assert_eq!(
        fs::read_to_string(f.backup.join("originals/app")).unwrap(),
        "old"
    );
    assert_eq!(
        fs::read_to_string(f.destination.join("nested/data")).unwrap(),
        "data"
    );
    assert_eq!(
        fs::read_to_string(f.destination.join("user-settings")).unwrap(),
        "keep"
    );
    assert!(f.destination.join("empty").is_dir());
}

#[test]
fn cancellation_restores_replaced_files_and_removes_new_files_and_directories() {
    let f = Fixture::new();
    put(&f.source, "a", "new");
    put(&f.source, "nested/b", "created");
    put(&f.source, "z", "last");
    put(&f.destination, "a", "original");
    put(&f.destination, "settings", "keep");
    let error = f
        .plan()
        .apply(&f.backup, |p| {
            if p.completed_files == 2 {
                Err(io::Error::other("cancelled"))
            } else {
                Ok(())
            }
        })
        .unwrap_err();
    assert!(error.rollback_errors.is_empty());
    assert_eq!(
        fs::read_to_string(f.destination.join("a")).unwrap(),
        "original"
    );
    assert_eq!(
        fs::read_to_string(f.destination.join("settings")).unwrap(),
        "keep"
    );
    assert!(!f.destination.join("nested").exists());
    assert!(!f.destination.join("z").exists());
    assert_eq!(fs::read_to_string(f.source.join("a")).unwrap(), "new");
}

#[test]
fn copy_failure_after_original_is_moved_restores_original() {
    let f = Fixture::new();
    put(&f.source, "app", "new");
    put(&f.destination, "app", "old");
    let error = f
        .plan()
        .apply(&f.backup, |_| {
            // Simulate an I/O failure after preflight by making the source unreadable.
            fs::remove_file(f.source.join("app"))?;
            Ok(())
        })
        .unwrap_err();
    assert!(error.rollback_errors.is_empty());
    assert_eq!(
        fs::read_to_string(f.destination.join("app")).unwrap(),
        "old"
    );
}

#[test]
fn rejects_overlapping_roots_and_backup() {
    let f = Fixture::new();
    fs::create_dir(f.source.join("child")).unwrap();
    assert!(InstallPlan::new(&f.source, &f.source).is_err());
    assert!(InstallPlan::new(&f.source, f.source.join("child")).is_err());
    assert!(InstallPlan::new(f.source.join("child"), &f.source).is_err());
    assert!(
        f.plan()
            .apply(f.destination.join("backup"), |_| Ok(()))
            .is_err()
    );
    assert!(f.plan().apply(f.source.join("backup"), |_| Ok(())).is_err());
}

#[test]
fn refuses_existing_backup_and_destination_type_conflicts_before_writing() {
    let f = Fixture::new();
    put(&f.source, "app", "new");
    put(&f.destination, "app", "old");
    fs::create_dir(&f.backup).unwrap();
    put(&f.backup, "keep", "untouched");
    assert!(f.plan().apply(&f.backup, |_| Ok(())).is_err());
    assert_eq!(
        fs::read_to_string(f.destination.join("app")).unwrap(),
        "old"
    );
    assert_eq!(
        fs::read_to_string(f.backup.join("keep")).unwrap(),
        "untouched"
    );
    put(&f.source, "conflict/data", "new");
    put(&f.destination, "conflict", "file");
    assert!(InstallPlan::new(&f.source, &f.destination).is_err());
}

#[test]
fn revalidates_before_creating_backup() {
    let f = Fixture::new();
    put(&f.source, "app", "new");
    let plan = f.plan();
    put(&f.source, "added", "new");
    assert!(plan.apply(&f.backup, |_| Ok(())).is_err());
    assert!(!f.backup.exists());
    assert_eq!(fs::read_dir(&f.destination).unwrap().count(), 0);
}

#[cfg(unix)]
#[test]
fn rejects_source_and_destination_symlinks() {
    use std::os::unix::fs::symlink;
    let f = Fixture::new();
    put(&f.source, "app", "new");
    symlink(f.source.join("app"), f.source.join("link")).unwrap();
    assert!(InstallPlan::new(&f.source, &f.destination).is_err());
    fs::remove_file(f.source.join("link")).unwrap();
    symlink(f.source.join("app"), f.destination.join("app")).unwrap();
    assert!(InstallPlan::new(&f.source, &f.destination).is_err());
}

#[cfg(unix)]
#[test]
fn preserves_executable_permissions() {
    use std::os::unix::fs::PermissionsExt;
    let f = Fixture::new();
    put(&f.source, "app", "executable");
    fs::set_permissions(f.source.join("app"), fs::Permissions::from_mode(0o755)).unwrap();
    f.plan().apply(&f.backup, |_| Ok(())).unwrap();
    assert_eq!(
        fs::metadata(f.destination.join("app"))
            .unwrap()
            .permissions()
            .mode()
            & 0o777,
        0o755
    );
}

#[test]
fn rollback_reports_failure_and_still_restores_other_files() {
    let f = Fixture::new();
    for name in ["a", "b", "z"] {
        put(&f.source, name, "new");
    }
    put(&f.destination, "a", "old a");
    put(&f.destination, "b", "old b");
    let error = f
        .plan()
        .apply(&f.backup, |p| {
            if p.completed_files == 2 {
                // Make one restore fail while preserving its backup for recovery.
                fs::remove_file(f.destination.join("b"))?;
                fs::create_dir(f.destination.join("b"))?;
                Err(io::Error::other("cancelled"))
            } else {
                Ok(())
            }
        })
        .unwrap_err();
    assert_eq!(error.rollback_errors.len(), 1);
    assert_eq!(
        fs::read_to_string(f.destination.join("a")).unwrap(),
        "old a"
    );
    assert_eq!(
        fs::read_to_string(f.backup.join("originals/b")).unwrap(),
        "old b"
    );
}

#[test]
fn replacing_hard_link_does_not_change_other_link() {
    let f = Fixture::new();
    put(&f.source, "app", "new");
    put(&f.destination, "app", "old");
    fs::hard_link(f.destination.join("app"), f.destination.join("other-link")).unwrap();
    f.plan().apply(&f.backup, |_| Ok(())).unwrap();
    assert_eq!(
        fs::read_to_string(f.destination.join("app")).unwrap(),
        "new"
    );
    assert_eq!(
        fs::read_to_string(f.destination.join("other-link")).unwrap(),
        "old"
    );
}

#[test]
fn rollback_handles_readonly_new_and_replacement_files() {
    let f = Fixture::new();
    put(&f.source, "a", "new");
    put(&f.source, "b", "created");
    put(&f.source, "z", "last");
    put(&f.destination, "a", "original");
    let mut original_permissions = Vec::new();
    for name in ["a", "b"] {
        let path = f.source.join(name);
        let mut permissions = fs::metadata(&path).unwrap().permissions();
        original_permissions.push((path.clone(), permissions.clone()));
        permissions.set_readonly(true);
        fs::set_permissions(&path, permissions).unwrap();
    }
    let error = f
        .plan()
        .apply(&f.backup, |p| {
            if p.completed_files == 2 {
                assert!(
                    fs::metadata(f.destination.join("a"))
                        .unwrap()
                        .permissions()
                        .readonly()
                );
                assert!(
                    fs::metadata(f.destination.join("b"))
                        .unwrap()
                        .permissions()
                        .readonly()
                );
                Err(io::Error::other("cancelled"))
            } else {
                Ok(())
            }
        })
        .unwrap_err();
    assert!(error.rollback_errors.is_empty());
    assert_eq!(
        fs::read_to_string(f.destination.join("a")).unwrap(),
        "original"
    );
    assert!(!f.destination.join("b").exists());
    assert!(
        !fs::metadata(f.destination.join("a"))
            .unwrap()
            .permissions()
            .readonly()
    );
    for name in ["a", "b"] {
        let path = f.source.join(name);
        assert!(fs::metadata(&path).unwrap().permissions().readonly());
    }
    for name in ["a", "b"] {
        let discarded = f.backup.join("discarded").join(name);
        assert!(fs::metadata(&discarded).unwrap().permissions().readonly());
    }
    // Restore only the original permissions of these test fixtures for cleanup.
    for (path, permissions) in original_permissions {
        fs::set_permissions(&path, permissions.clone()).unwrap();
        fs::set_permissions(
            f.backup.join("discarded").join(path.file_name().unwrap()),
            permissions,
        )
        .unwrap();
    }
}
