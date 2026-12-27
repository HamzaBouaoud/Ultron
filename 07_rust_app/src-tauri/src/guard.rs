//! Decides what may run, and keeps the record. Every action on this PC passes here.
//!
//! - The user's own plain command runs at once, unless it could lose work (closing a window).
//! - What the language model suggests always waits for Allow, because it may have read
//!   a web page or a file that tried to give it orders.
//! - A permission is for exactly one action, works once and ends after two minutes.
//! - The emergency stop refuses everything until the user says "resume".
use crate::pc::Action;
use serde::Serialize;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::PathBuf;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const LIFE: Duration = Duration::from_secs(120);
const SHOWN: usize = 100;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Who {
    You,
    Model,
}

#[derive(Serialize, Clone, Debug)]
pub struct Step {
    pub id: u64,
    pub title: String,
    pub detail: String,
    pub ask: bool,
}

pub struct Guard {
    file: PathBuf,
    next: u64,
    waiting: HashMap<u64, (Action, Who, bool, Instant)>,
    pub stopped: bool,
}

pub const STOPPED: &str = "I am stopped. Say or type resume, and I will act again.";

impl Guard {
    pub fn new(file: PathBuf) -> Self {
        Self { file, next: 0, waiting: HashMap::new(), stopped: false }
    }

    /// Prepare an action. Nothing happens yet.
    pub fn plan(&mut self, action: Action, who: Who) -> Result<Step, String> {
        if self.stopped {
            return Err(STOPPED.into());
        }
        self.waiting.retain(|_, (.., since)| since.elapsed() < LIFE);
        self.next += 1;
        let ask = who == Who::Model || action.can_lose_work();
        let step = Step { id: self.next, title: action.title(), detail: action.detail(), ask };
        self.waiting.insert(self.next, (action, who, ask, Instant::now()));
        Ok(step)
    }

    /// Take a planned action out, so it can run once. `allowed` is the user's answer.
    pub fn take(&mut self, id: u64, allowed: bool) -> Result<(Action, Who), String> {
        let (action, who, ask, since) = self.waiting.remove(&id).ok_or("That permission has already been used. Ask me again.")?;
        if self.stopped {
            return Err(STOPPED.into());
        }
        if since.elapsed() >= LIFE {
            return Err("That permission is too old. Ask me again.".into());
        }
        if ask && !allowed {
            let _ = self.record(&action.title(), who, "denied");
            return Err("Understood. I did nothing.".into());
        }
        // Written before it happens, so a crash cannot hide an action.
        self.record(&action.title(), who, "started")?;
        Ok((action, who))
    }

    pub fn finish(&self, title: &str, who: Who, result: &Result<String, String>) {
        let _ = self.record(title, who, if result.is_ok() { "done" } else { "failed" });
    }

    pub fn stop(&mut self) {
        self.stopped = true;
        self.waiting.clear();
        let _ = self.record("Emergency stop", Who::You, "done");
    }

    pub fn resume(&mut self) {
        self.stopped = false;
        let _ = self.record("Resume", Who::You, "done");
    }

    pub fn record(&self, action: &str, who: Who, result: &str) -> Result<(), String> {
        let time = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |t| t.as_millis() as u64);
        let who = if who == Who::You { "you" } else { "Ultron" };
        let line = json!({ "time": time, "action": action, "who": who, "result": result });
        let write = || {
            if let Some(folder) = self.file.parent() {
                fs::create_dir_all(folder)?;
            }
            writeln!(OpenOptions::new().create(true).append(true).open(&self.file)?, "{line}")
        };
        write().map_err(|_| "I cannot write to my action record, so I did nothing.".into())
    }

    /// The last actions, newest first. "started" is only shown if nothing came after it.
    pub fn list(&self) -> Vec<Value> {
        let text = fs::read_to_string(&self.file).unwrap_or_default();
        let mut rows: Vec<Value> = Vec::new();
        for line in text.lines().filter_map(|l| serde_json::from_str::<Value>(l).ok()) {
            if rows.last().is_some_and(|last| last["result"] == "started" && last["action"] == line["action"]) {
                rows.pop();
            }
            rows.push(line);
        }
        rows.into_iter().rev().take(SHOWN).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn guard(name: &str) -> Guard {
        let file = std::env::temp_dir().join(format!("ultron-guard-{name}-{}.jsonl", std::process::id()));
        let _ = fs::remove_file(&file);
        Guard::new(file)
    }

    #[test]
    fn your_words_run_but_closing_asks() {
        let mut g = guard("own");
        assert!(!g.plan(Action::Volume(30), Who::You).unwrap().ask);
        assert!(g.plan(Action::Close { name: "notepad".into(), windows: vec![] }, Who::You).unwrap().ask);
    }

    #[test]
    fn the_model_always_asks_and_no_means_no() {
        let mut g = guard("model");
        let step = g.plan(Action::Volume(30), Who::Model).unwrap();
        assert!(step.ask);
        assert!(g.take(step.id, false).is_err());
        assert!(g.take(step.id, true).is_err(), "a refused action must not run later");
        assert_eq!(g.list()[0]["result"], "denied");
    }

    #[test]
    fn a_permission_works_once() {
        let mut g = guard("once");
        let step = g.plan(Action::Volume(30), Who::Model).unwrap();
        assert!(g.take(step.id, true).is_ok());
        assert!(g.take(step.id, true).is_err());
    }

    #[test]
    fn the_stop_cancels_what_was_waiting() {
        let mut g = guard("stop");
        let step = g.plan(Action::Volume(30), Who::You).unwrap();
        g.stop();
        assert!(g.take(step.id, true).is_err());
        assert!(g.plan(Action::Volume(30), Who::You).is_err());
        g.resume();
        assert!(g.take(step.id, true).is_err(), "an old action must not come back");
        assert!(g.plan(Action::Volume(30), Who::You).is_ok());
    }
}
