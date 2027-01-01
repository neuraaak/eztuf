//! Window state, free of egui and of the filesystem, plus the demo simulation.
use std::time::Duration;

/// Time between a successful installation and the automatic restart.
pub const RESTART_DELAY: Duration = Duration::from_secs(3);

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Phase {
    #[default]
    Ready,
    Running,
    Success,
    Error,
}

/// The three real steps of an installation, shown as one segmented bar.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Stage {
    /// Waiting for the application to exit.
    Closing,
    /// Copying files, with real file-count progress.
    Installing,
    /// Restart countdown, or plain completion without a restart command.
    Finishing,
}

/// What a failure means for the user's files.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FailureKind {
    /// Nothing was copied: the application did not exit, or the plan was refused.
    NotStarted,
    /// Installation failed with every original file in place (restored or untouched).
    Restored,
    /// Copy failed and the rollback was incomplete: the backup is needed.
    NeedsRecovery,
}

#[derive(Debug, Default)]
pub struct UpdateState {
    pub phase: Phase,
    /// True while the application is still shutting down.
    pub waiting: bool,
    pub files: Option<(usize, usize)>,
    pub failure: Option<FailureKind>,
    countdown: Option<Duration>,
}

impl UpdateState {
    pub fn start(&mut self) {
        *self = Self {
            phase: Phase::Running,
            waiting: true,
            ..Self::default()
        };
    }

    pub fn installed(&mut self, completed: usize, total: usize) {
        self.phase = Phase::Running;
        self.waiting = false;
        self.files = Some((completed.min(total), total));
    }

    /// `restart` arms the automatic restart countdown.
    pub fn succeed(&mut self, restart: bool) {
        self.phase = Phase::Success;
        self.waiting = false;
        if let Some((_, total)) = self.files {
            self.files = Some((total, total));
        }
        self.countdown = restart.then_some(RESTART_DELAY);
    }

    pub fn fail(&mut self, kind: FailureKind) {
        self.phase = Phase::Error;
        self.waiting = false;
        self.failure = Some(kind);
        self.countdown = None;
    }

    /// Advances the restart countdown; returns true once, when it expires.
    pub fn tick(&mut self, delta: Duration) -> bool {
        match self.countdown {
            Some(left) if left > delta => {
                self.countdown = Some(left - delta);
                false
            }
            Some(_) => {
                self.countdown = None;
                true
            }
            None => false,
        }
    }

    pub fn cancel_restart(&mut self) {
        self.countdown = None;
    }

    pub fn restart_in(&self) -> Option<Duration> {
        self.countdown
    }

    pub fn stage(&self) -> Stage {
        match self.phase {
            Phase::Success => Stage::Finishing,
            _ if self.waiting || self.files.is_none() => Stage::Closing,
            _ => Stage::Installing,
        }
    }

    /// Installation fraction, from real file counts only.
    pub fn progress(&self) -> f32 {
        match (self.phase, self.files) {
            (Phase::Success, _) => 1.0,
            (_, Some((_, 0)) | None) => 0.0,
            (_, Some((done, total))) => done as f32 / total as f32,
        }
    }

    /// Fraction of the restart countdown already elapsed.
    pub fn restart_progress(&self) -> f32 {
        self.countdown.map_or(1.0, |left| {
            1.0 - left.as_secs_f32() / RESTART_DELAY.as_secs_f32()
        })
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Scenario {
    #[default]
    Success,
    NoRestart,
    Error,
}

/// Drives an [`UpdateState`] like a real installation, without touching files.
#[derive(Debug, Default)]
pub struct Simulation {
    pub scenario: Scenario,
    elapsed: Option<Duration>,
}

pub const DEMO_FILES: usize = 48_000;
const CLOSING: Duration = Duration::from_millis(1500);
const COPYING: Duration = Duration::from_secs(5);

impl Simulation {
    pub fn new(scenario: Scenario) -> Self {
        Self {
            scenario,
            elapsed: None,
        }
    }

    pub fn start(&mut self, state: &mut UpdateState) {
        self.elapsed = Some(Duration::ZERO);
        state.start();
    }

    pub fn advance(&mut self, state: &mut UpdateState, delta: Duration) {
        let Some(elapsed) = &mut self.elapsed else {
            return;
        };
        *elapsed += delta;
        let Some(copying) = elapsed.checked_sub(CLOSING) else {
            return;
        };
        let fraction = (copying.as_secs_f32() / COPYING.as_secs_f32()).min(1.0);
        if self.scenario == Scenario::Error && fraction >= 0.6 {
            self.elapsed = None;
            state.fail(FailureKind::Restored);
        } else if fraction >= 1.0 {
            self.elapsed = None;
            state.installed(DEMO_FILES, DEMO_FILES);
            state.succeed(self.scenario != Scenario::NoRestart);
        } else {
            state.installed((fraction * DEMO_FILES as f32) as usize, DEMO_FILES);
        }
    }
}
