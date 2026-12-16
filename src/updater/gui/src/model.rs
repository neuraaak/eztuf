use std::time::Duration;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Phase {
    #[default]
    Ready,
    Running,
    Success,
    Error,
}

#[derive(Debug, Default)]
pub struct UpdateState {
    pub phase: Phase,
    elapsed: Duration,
    fraction: f32,
    pub waiting: bool,
}

impl UpdateState {
    pub fn start(&mut self) {
        self.phase = Phase::Running;
        self.elapsed = Duration::ZERO;
        self.fraction = 0.0;
        self.waiting = false;
    }

    pub fn advance(&mut self, delta: Duration) {
        if self.phase == Phase::Running {
            self.elapsed = self.elapsed.saturating_add(delta);
            self.fraction = (self.elapsed.as_secs_f32() / 12.0).clamp(0.0, 1.0);
            if self.elapsed >= Duration::from_secs(12) {
                self.phase = Phase::Success;
            }
        }
    }

    pub fn fail(&mut self) {
        if matches!(self.phase, Phase::Ready | Phase::Success) {
            self.elapsed = Duration::from_secs(5);
            self.fraction = 5.0 / 12.0;
        }
        self.phase = Phase::Error;
    }

    pub fn progress(&self) -> f32 {
        self.fraction
    }

    pub fn installed(&mut self, completed: usize, total: usize) {
        self.phase = Phase::Running;
        self.waiting = false;
        self.fraction = if total == 0 {
            0.0
        } else {
            (completed as f32 / total as f32).clamp(0.0, 1.0)
        };
    }

    pub fn succeed(&mut self) {
        self.phase = Phase::Success;
        self.fraction = 1.0;
        self.waiting = false;
    }

    pub fn stage(&self) -> usize {
        if self.progress() < 0.18 {
            0
        } else if self.progress() < 0.85 {
            1
        } else {
            2
        }
    }
}

/// Compatibility name for the standalone simulation state.
pub type Demo = UpdateState;
