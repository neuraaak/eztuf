//! Installation of already verified and extracted updates.
//!
//! This crate does not download, extract archives, or establish trust. The caller
//! must stop the application and keep source/destination private and unchanged
//! during installation. Rollback handles returned I/O errors, not process crashes.

#![forbid(unsafe_code)]

use std::fmt;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, PartialEq, Eq)]
enum Entry {
    Directory(PathBuf),
    File(PathBuf),
}

/// Validated, deterministic overlay of a source tree onto an existing directory.
/// Files absent from the source are retained. Links and special files are rejected.
#[derive(Debug)]
pub struct InstallPlan {
    source: PathBuf,
    destination: PathBuf,
    entries: Vec<Entry>,
}

/// Progress is emitted before each file is installed. Returning an error from
/// the callback cancels the installation and rolls back prior changes.
#[derive(Debug)]
pub struct Progress<'a> {
    pub path: &'a Path,
    pub completed_files: usize,
    pub total_files: usize,
}

#[derive(Debug)]
pub struct InstallReport {
    pub installed_files: usize,
    /// Original files remain here on success, for inspection/manual recovery.
    pub backup_dir: PathBuf,
}

/// An installation error plus any failures encountered while restoring originals.
/// A nonempty rollback_errors list means manual recovery from backup is required.
#[derive(Debug)]
pub struct InstallError {
    pub cause: io::Error,
    pub rollback_errors: Vec<io::Error>,
}

impl fmt::Display for InstallError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "installation failed: {}", self.cause)?;
        if !self.rollback_errors.is_empty() {
            write!(
                f,
                "; {} rollback error(s), keep the backup for recovery",
                self.rollback_errors.len()
            )?;
        }
        Ok(())
    }
}

impl std::error::Error for InstallError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        Some(&self.cause)
    }
}

impl From<io::Error> for InstallError {
    fn from(cause: io::Error) -> Self {
        Self {
            cause,
            rollback_errors: Vec::new(),
        }
    }
}

impl InstallPlan {
    /// Both roots must exist. Creating a plan does not modify either tree.
    pub fn new(source: impl AsRef<Path>, destination: impl AsRef<Path>) -> io::Result<Self> {
        let source = fs::canonicalize(source)?;
        let destination = fs::canonicalize(destination)?;
        require_directory(&source)?;
        require_directory(&destination)?;
        if overlaps(&source, &destination) {
            return Err(invalid("source and destination must not overlap"));
        }
        let mut entries = Vec::new();
        scan(&source, Path::new(""), &mut entries)?;
        for entry in &entries {
            let (relative, directory) = match entry {
                Entry::Directory(path) => (path, true),
                Entry::File(path) => (path, false),
            };
            match fs::symlink_metadata(destination.join(relative)) {
                Ok(metadata) => {
                    if metadata.file_type().is_symlink()
                        || (directory && !metadata.is_dir())
                        || (!directory && !metadata.is_file())
                    {
                        return Err(invalid("destination contains a link or type conflict"));
                    }
                }
                Err(error) if error.kind() == io::ErrorKind::NotFound => {}
                Err(error) => return Err(error),
            }
        }
        Ok(Self {
            source,
            destination,
            entries,
        })
    }

    pub fn files(&self) -> impl Iterator<Item = &Path> {
        self.entries.iter().filter_map(|entry| match entry {
            Entry::File(path) => Some(path.as_path()),
            Entry::Directory(_) => None,
        })
    }

    pub fn file_count(&self) -> usize {
        self.files().count()
    }

    /// Apply the overlay using a NEW backup directory on the destination's
    /// filesystem (originals are moved with rename). The backup parent must exist.
    /// No application shutdown, restart, elevation or fallback is performed here.
    pub fn apply(
        &self,
        backup_dir: impl AsRef<Path>,
        mut progress: impl FnMut(Progress<'_>) -> io::Result<()>,
    ) -> Result<InstallReport, InstallError> {
        let fresh = Self::new(&self.source, &self.destination)?;
        if fresh.entries != self.entries {
            return Err(invalid("source tree changed after planning").into());
        }
        let backup_dir = backup_dir.as_ref();
        let name = backup_dir
            .file_name()
            .ok_or_else(|| invalid("backup needs a directory name"))?;
        let parent = backup_dir
            .parent()
            .filter(|p| !p.as_os_str().is_empty())
            .unwrap_or(Path::new("."));
        let backup_dir = fs::canonicalize(parent)?.join(name);
        if overlaps(&backup_dir, &self.source) || overlaps(&backup_dir, &self.destination) {
            return Err(invalid("backup must not overlap source or destination").into());
        }
        fs::create_dir(&backup_dir)?;
        let total_files = self.file_count();
        let mut journal = Vec::new();
        let result = (|| -> io::Result<usize> {
            let mut completed = 0;
            for entry in &self.entries {
                match entry {
                    Entry::Directory(relative) => {
                        let target = self.destination.join(relative);
                        if !target.exists() {
                            fs::create_dir(&target)?;
                            journal.push(Undo::Directory(relative.clone()));
                        }
                    }
                    Entry::File(relative) => {
                        progress(Progress {
                            path: relative,
                            completed_files: completed,
                            total_files,
                        })?;
                        let target = self.destination.join(relative);
                        if target.exists() {
                            let backup = backup_dir.join("originals").join(relative);
                            if let Some(parent) = backup.parent() {
                                fs::create_dir_all(parent)?;
                            }
                            fs::rename(&target, &backup)?;
                            journal.push(Undo::Restore(relative.clone()));
                        } else {
                            journal.push(Undo::File(relative.clone()));
                        }
                        // create_new avoids overwriting a link/file inserted at this path.
                        let mut output = fs::OpenOptions::new()
                            .write(true)
                            .create_new(true)
                            .open(&target)?;
                        let source = self.source.join(relative);
                        let mut input = fs::File::open(&source)?;
                        io::copy(&mut input, &mut output)?;
                        output.sync_all()?;
                        fs::set_permissions(&target, input.metadata()?.permissions())?;
                        completed += 1;
                    }
                }
            }
            Ok(completed)
        })();
        match result {
            Ok(installed_files) => Ok(InstallReport {
                installed_files,
                backup_dir,
            }),
            Err(cause) => Err(InstallError {
                cause,
                rollback_errors: rollback(journal, &self.destination, &backup_dir),
            }),
        }
    }
}

enum Undo {
    File(PathBuf),
    Directory(PathBuf),
    Restore(PathBuf),
}

fn rollback(journal: Vec<Undo>, destination: &Path, backup_dir: &Path) -> Vec<io::Error> {
    let mut errors = Vec::new();
    for undo in journal.into_iter().rev() {
        let result = match undo {
            Undo::File(relative) => retire_file(
                &destination.join(&relative),
                &backup_dir.join("discarded").join(&relative),
            ),
            Undo::Directory(relative) => fs::remove_dir(destination.join(relative)),
            Undo::Restore(relative) => {
                let target = destination.join(&relative);
                retire_file(&target, &backup_dir.join("discarded").join(&relative))
                    .and_then(|()| fs::rename(backup_dir.join("originals").join(relative), target))
            }
        };
        if let Err(error) = result {
            errors.push(error);
        }
    }
    errors
}

fn retire_file(path: &Path, discarded: &Path) -> io::Result<()> {
    match fs::symlink_metadata(path) {
        Ok(metadata) if metadata.is_file() => {
            if let Some(parent) = discarded.parent() {
                fs::create_dir_all(parent)?;
            }
            // Renaming works for read-only files without relaxing their permissions.
            fs::rename(path, discarded)
        }
        Ok(_) => Err(invalid("rollback target is no longer a regular file")),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(error) => Err(error),
    }
}

fn scan(root: &Path, relative: &Path, entries: &mut Vec<Entry>) -> io::Result<()> {
    let mut children = fs::read_dir(root.join(relative))?.collect::<io::Result<Vec<_>>>()?;
    children.sort_by_key(fs::DirEntry::file_name);
    for child in children {
        let path = relative.join(child.file_name());
        let kind = child.file_type()?;
        if kind.is_dir() {
            entries.push(Entry::Directory(path.clone()));
            scan(root, &path, entries)?;
        } else if kind.is_file() {
            entries.push(Entry::File(path));
        } else {
            return Err(invalid("source contains a link or special file"));
        }
    }
    Ok(())
}

fn require_directory(path: &Path) -> io::Result<()> {
    if fs::metadata(path)?.is_dir() {
        Ok(())
    } else {
        Err(invalid("root must be a directory"))
    }
}

fn overlaps(a: &Path, b: &Path) -> bool {
    a.starts_with(b) || b.starts_with(a)
}

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, message)
}
