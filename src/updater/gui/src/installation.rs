//! Versioned file protocol and installation worker; no egui dependency here.
use std::fs;
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::mpsc::{self, Receiver, Sender};
use std::thread;
use std::time::{Duration, Instant};

use eztuf_updater::{InstallError, InstallPlan};

use crate::i18n::{Language, Messages, fill};
use crate::model::FailureKind;
use serde::Deserialize;
use serde_json::json;
use sysinfo::{Pid, ProcessStatus, ProcessesToUpdate, System};

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub protocol: u32,
    pub source: PathBuf,
    pub destination: PathBuf,
    pub backup: PathBuf,
    pub parent_pid: u32,
    pub app_name: String,
    pub current_version: String,
    pub new_version: String,
    #[serde(default)]
    pub restart: Vec<String>,
    #[serde(default)]
    pub restart_cwd: Option<PathBuf>,
    #[serde(default)]
    pub auto_start: bool,
}

impl Request {
    pub fn validate(&self) -> io::Result<()> {
        if self.protocol != 1 || self.parent_pid == 0 || self.parent_pid == std::process::id() {
            return Err(invalid("unsupported protocol or parent process"));
        }
        if !self.source.is_absolute()
            || !self.destination.is_absolute()
            || !self.backup.is_absolute()
        {
            return Err(invalid("installation paths must be absolute"));
        }
        if self.restart.first().is_some_and(String::is_empty) {
            return Err(invalid("restart executable must not be empty"));
        }
        if self
            .restart_cwd
            .as_ref()
            .is_some_and(|path| !path.is_absolute())
        {
            return Err(invalid("restart working directory must be absolute"));
        }
        InstallPlan::new(&self.source, &self.destination)?;
        let parent = self
            .backup
            .parent()
            .ok_or_else(|| invalid("backup parent missing"))?;
        let backup = fs::canonicalize(parent)?.join(
            self.backup
                .file_name()
                .ok_or_else(|| invalid("backup name missing"))?,
        );
        let source = fs::canonicalize(&self.source)?;
        let destination = fs::canonicalize(&self.destination)?;
        if [&source, &destination]
            .iter()
            .any(|root| backup.starts_with(root) || root.starts_with(&backup))
        {
            return Err(invalid(
                "backup must be separate from source and destination",
            ));
        }
        require_same_volume(&destination, parent)?;
        match fs::symlink_metadata(&backup) {
            Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(()),
            Err(error) => Err(error),
            Ok(_) => Err(invalid("backup directory already exists")),
        }
    }
}

#[derive(Debug)]
pub enum Event {
    Waiting,
    Progress {
        completed: usize,
        total: usize,
    },
    Success,
    Failure {
        kind: FailureKind,
        message: String,
    },
    /// Installation succeeded; a non-blocking problem worth logging only.
    Warning(String),
}

pub struct Installation {
    pub request: Request,
    /// Language of the messages shown in the details section.
    pub language: Language,
    directory: PathBuf,
    events: Option<Receiver<Event>>,
    finished: bool,
}

impl Installation {
    pub fn load(path: &Path) -> io::Result<Self> {
        let bytes = fs::read(path)?;
        if bytes.len() > 64 * 1024 {
            return Err(invalid("installation request exceeds 64 KiB"));
        }
        let request: Request = serde_json::from_slice(&bytes).map_err(invalid)?;
        request.validate()?;
        Ok(Self {
            request,
            language: Language::default(),
            directory: path
                .parent()
                .ok_or_else(|| invalid("request directory missing"))?
                .to_path_buf(),
            events: None,
            finished: false,
        })
    }

    /// Written only after the native window and the request have been initialized.
    pub fn ready(&self) -> io::Result<()> {
        write_status(&self.directory, "ready", "")
    }

    pub fn start(&mut self, repaint: impl Fn() + Send + 'static) -> io::Result<()> {
        if self.events.is_some() {
            return Err(invalid("installation has already been started"));
        }
        let request = self.request.clone();
        let directory = self.directory.clone();
        let messages = self.language.messages();
        let (sender, receiver) = mpsc::channel();
        // Spawn first, but the worker cannot proceed until accepted is recorded.
        let (go, begin) = mpsc::channel();
        thread::Builder::new()
            .name("eztuf-install".into())
            .spawn(move || {
                if begin.recv().is_ok() {
                    run_worker(request, &directory, messages, sender, repaint);
                }
            })?;
        write_status(&self.directory, "accepted", "")?;
        self.events = Some(receiver);
        go.send(()).map_err(invalid)
    }

    pub fn poll(&mut self) -> Vec<Event> {
        let mut pending = Vec::new();
        if let Some(receiver) = &self.events {
            loop {
                match receiver.try_recv() {
                    Ok(event) => {
                        if matches!(event, Event::Success | Event::Failure { .. }) {
                            self.finished = true;
                        }
                        pending.push(event);
                    }
                    Err(mpsc::TryRecvError::Empty) => break,
                    Err(mpsc::TryRecvError::Disconnected) => {
                        if !self.finished {
                            self.finished = true;
                            pending.push(Event::Failure {
                                kind: FailureKind::NeedsRecovery,
                                message: self.language.messages().error_interrupted.clone(),
                            });
                        }
                        break;
                    }
                }
            }
        }
        pending
    }

    pub fn restart(&self) -> io::Result<()> {
        if let Some((executable, args)) = self.request.restart.split_first() {
            Command::new(executable)
                .args(args)
                .current_dir(
                    self.request
                        .restart_cwd
                        .as_ref()
                        .unwrap_or(&self.request.destination),
                )
                .spawn()?;
        }
        Ok(())
    }
}

fn run_worker(
    request: Request,
    directory: &Path,
    messages: &Messages,
    sender: Sender<Event>,
    repaint: impl Fn(),
) {
    let send = |event| {
        let _ = sender.send(event);
        repaint();
    };
    send(Event::Waiting);
    let result = wait_for_parent(request.parent_pid, io::stdin(), Duration::from_secs(60))
        .map_err(|error| (FailureKind::NotStarted, error.to_string()))
        .and_then(|()| {
            execute(&request, send).map_err(|error| {
                let kind = if error.rollback_errors.is_empty() {
                    FailureKind::Restored
                } else {
                    FailureKind::NeedsRecovery
                };
                (kind, error.to_string())
            })
        });
    match result {
        Ok(()) => match write_status(directory, "completed", "") {
            Ok(()) => send(Event::Success),
            Err(error) => {
                send(Event::Success);
                send(Event::Warning(fill(&messages.error_report, "error", error)));
            }
        },
        Err((kind, error)) => {
            let message = format!(
                "{error}\n{}",
                fill(&messages.backup, "path", request.backup.display())
            );
            let _ = write_status(directory, "failed", &message);
            send(Event::Failure { kind, message });
        }
    }
}

/// The private stdin gate must close AND the original process must have exited.
/// No filesystem writes are performed while waiting.
pub fn wait_for_parent(
    pid: u32,
    mut gate: impl Read + Send + 'static,
    timeout: Duration,
) -> io::Result<()> {
    let deadline = Instant::now() + timeout;
    let pid = Pid::from_u32(pid);
    let mut system = System::new();
    system.refresh_processes(ProcessesToUpdate::Some(&[pid]), true);
    let start_time = system.process(pid).map(sysinfo::Process::start_time);
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let mut byte = [0];
        let result = match gate.read(&mut byte) {
            Ok(0) => Ok(()),
            Ok(_) => Err(invalid("unexpected data on parent lifetime gate")),
            Err(error) => Err(error),
        };
        let _ = sender.send(result);
    });
    receiver.recv_timeout(timeout).map_err(|_| {
        io::Error::new(
            io::ErrorKind::TimedOut,
            "application did not release its lifetime gate",
        )
    })??;
    loop {
        system.refresh_processes(ProcessesToUpdate::Some(&[pid]), true);
        let alive = system.process(pid).is_some_and(|process| {
            !matches!(
                process.status(),
                ProcessStatus::Zombie | ProcessStatus::Dead
            ) && start_time.is_none_or(|start| start == process.start_time())
        });
        if !alive {
            return Ok(());
        }
        if Instant::now() >= deadline {
            return Err(io::Error::new(
                io::ErrorKind::TimedOut,
                "application did not exit",
            ));
        }
        thread::sleep(Duration::from_millis(100));
    }
}

/// Apply only after process shutdown. Caller owns the verified staging tree.
/// An error with no `rollback_errors` left every original file in place.
pub fn execute(request: &Request, notify: impl Fn(Event)) -> Result<(), InstallError> {
    let plan = InstallPlan::new(&request.source, &request.destination)?;
    plan.apply(&request.backup, |progress| {
        notify(Event::Progress {
            completed: progress.completed_files,
            total: progress.total_files,
        });
        Ok(())
    })?;
    Ok(())
}

fn write_status(directory: &Path, state: &str, message: &str) -> io::Result<()> {
    let temporary = directory.join("state.tmp");
    let value = json!({"protocol": 1, "state": state, "message": message});
    fs::write(&temporary, serde_json::to_vec(&value).map_err(invalid)?)?;
    fs::rename(temporary, directory.join("state.json"))
}

fn invalid(message: impl std::fmt::Display) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, message.to_string())
}

#[cfg(unix)]
fn require_same_volume(destination: &Path, backup_parent: &Path) -> io::Result<()> {
    use std::os::unix::fs::MetadataExt;
    if fs::metadata(destination)?.dev() != fs::metadata(backup_parent)?.dev() {
        return Err(invalid("backup must be on the destination filesystem"));
    }
    Ok(())
}

#[cfg(windows)]
fn require_same_volume(destination: &Path, backup_parent: &Path) -> io::Result<()> {
    let backup_parent = fs::canonicalize(backup_parent)?;
    if destination.components().next() != backup_parent.components().next() {
        return Err(invalid("backup must be on the destination volume"));
    }
    Ok(())
}
