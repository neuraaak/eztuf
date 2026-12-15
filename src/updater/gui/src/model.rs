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
pub struct Demo {
    pub phase: Phase,
    elapsed: Duration,
}

impl Demo {
    pub fn start(&mut self) {
        self.phase = Phase::Running;
        self.elapsed = Duration::ZERO;
    }

    pub fn advance(&mut self, delta: Duration) {
        if self.phase == Phase::Running {
            self.elapsed = self.elapsed.saturating_add(delta);
            if self.elapsed >= Duration::from_secs(12) {
                self.phase = Phase::Success;
            }
        }
    }

    pub fn fail(&mut self) {
        if matches!(self.phase, Phase::Ready | Phase::Success) {
            self.elapsed = Duration::from_secs(5);
        }
        self.phase = Phase::Error;
    }

    pub fn progress(&self) -> f32 {
        (self.elapsed.as_secs_f32() / 12.0).clamp(0.0, 1.0)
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
