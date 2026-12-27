//! File permissions. The window never sends a path: it only holds an id for
//! something the user picked. Rust reads it only after the user allowed it.

use serde::Serialize;
use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};

pub const MAX_BYTES: u64 = 10 * 1024 * 1024;
const MAX_SEARCHED: usize = 20_000;

#[derive(Clone, Copy, PartialEq, Debug, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    File,
    Image,
    Folder,
}

#[derive(Clone, Serialize, Debug)]
pub struct Item {
    pub id: u64,
    pub name: String,
    pub path: String,
    pub kind: Kind,
    /// True if an earlier permission already covers it.
    pub allowed: bool,
}

#[derive(Default)]
pub struct Permissions {
    next_id: u64,
    picked: HashMap<u64, (PathBuf, Kind)>,
    once: HashSet<u64>,
    files: HashSet<PathBuf>,
    folders: HashSet<PathBuf>,
}

/// Files Ultron never reads, even with permission.
pub fn is_blocked(path: &Path) -> bool {
    const NAMES: [&str; 9] = [
        "login data", "login data for account", "cookies", "web data", "local state",
        "logins.json", "key3.db", "key4.db", "cookies.sqlite",
    ];
    const ENDINGS: [&str; 7] = [".env", ".pem", ".key", ".ppk", ".pfx", ".p12", ".kdbx"];
    const FOLDERS: [&str; 3] = [".ssh", ".gnupg", ".aws"];
    let name = file_name(path).to_lowercase();
    // "file.txt:hidden" would open a hidden part of a Windows file.
    name.contains(':')
        || name.starts_with(".env")
        || name.starts_with("id_rsa")
        || name.starts_with("id_ed25519")
        || name.starts_with("id_ecdsa")
        || NAMES.contains(&name.as_str())
        || ENDINGS.iter().any(|e| name.ends_with(e))
        || path.components().any(|c| {
            FOLDERS.contains(&c.as_os_str().to_string_lossy().to_lowercase().as_str())
        })
}

pub fn file_name(path: &Path) -> String {
    path.file_name().map_or_else(|| show(path), |n| n.to_string_lossy().into_owned())
}

/// Windows adds \\?\ to full paths. Hide it on screen.
fn show(path: &Path) -> String {
    let text = path.to_string_lossy();
    text.strip_prefix(r"\\?\").unwrap_or(&text).to_string()
}

fn is_image(path: &Path) -> bool {
    path.extension().is_some_and(|e| {
        ["png", "jpg", "jpeg"].contains(&e.to_string_lossy().to_lowercase().as_str())
    })
}

impl Permissions {
    fn covers(&self, path: &Path) -> bool {
        self.files.contains(path) || self.folders.iter().any(|f| path.starts_with(f))
    }

    /// Remember what the user picked. This does not allow reading it.
    pub fn pick(&mut self, path: &Path, folder: bool) -> Result<Item, String> {
        // The real location, so a shortcut cannot lead out of an allowed folder.
        let real = fs::canonicalize(path).map_err(|_| "I cannot find that file.".to_string())?;
        if is_blocked(path) || is_blocked(&real) {
            return Err("This file can hold passwords or keys, so I never read it.".into());
        }
        let kind = if folder {
            Kind::Folder
        } else if is_image(&real) {
            Kind::Image
        } else {
            Kind::File
        };
        self.next_id += 1;
        let item = Item {
            id: self.next_id,
            name: file_name(&real),
            path: show(&real),
            kind,
            allowed: self.covers(&real),
        };
        self.picked.insert(item.id, (real, kind));
        Ok(item)
    }

    pub fn decide(&mut self, id: u64, decision: &str) -> Result<(), String> {
        let (path, kind) = self.picked.get(&id).cloned().ok_or("Please choose it again.")?;
        match (decision, kind) {
            ("once", Kind::File | Kind::Image) => {
                self.once.insert(id);
            }
            ("session", Kind::Folder) => {
                self.folders.insert(path);
            }
            ("session", _) => {
                self.files.insert(path);
            }
            _ => {
                self.picked.remove(&id);
                self.once.remove(&id);
            }
        }
        Ok(())
    }

    /// Read an allowed file. "Allow once" is used up by this.
    pub fn read(&mut self, id: u64) -> Result<(String, Kind, Vec<u8>), String> {
        let (path, kind) = self.picked.get(&id).cloned().ok_or("Please choose the file again.")?;
        // Look again: the file may have been replaced by a link since it was picked.
        let real = fs::canonicalize(&path).map_err(|_| "That file is no longer there.")?;
        if real != path || is_blocked(&real) || kind == Kind::Folder {
            return Err("I am not allowed to read that.".into());
        }
        if !self.once.remove(&id) && !self.covers(&real) {
            return Err("I do not have permission to read that file.".into());
        }
        let size = fs::metadata(&real).map_err(|_| "I cannot open that file.")?.len();
        if size > MAX_BYTES {
            return Err("The file is larger than 10 MB.".into());
        }
        let data = fs::read(&real).map_err(|_| "Windows did not let me open that file.")?;
        Ok((file_name(&real), kind, data))
    }

    /// Look for a file by name, only inside folders the user allowed.
    pub fn find(&mut self, wanted: &str) -> Vec<Item> {
        let words: Vec<String> = wanted
            .to_lowercase()
            .split(|c: char| !c.is_alphanumeric())
            .filter(|w| !w.is_empty() && !["the", "my", "file", "a"].contains(w))
            .map(String::from)
            .collect();
        if words.is_empty() {
            return vec![];
        }
        let mut waiting: Vec<PathBuf> = self.folders.iter().cloned().collect();
        let (mut found, mut seen) = (Vec::new(), 0);
        while let Some(folder) = waiting.pop() {
            for entry in fs::read_dir(folder).into_iter().flatten().flatten() {
                seen += 1;
                if seen > MAX_SEARCHED || found.len() >= 5 {
                    waiting.clear();
                    break;
                }
                let Ok(kind) = entry.file_type() else { continue };
                let path = entry.path();
                if kind.is_dir() {
                    waiting.push(path);
                } else if kind.is_file() && !is_blocked(&path) {
                    let name = file_name(&path).to_lowercase();
                    if words.iter().all(|w| name.contains(w.as_str())) {
                        found.push(path);
                    }
                }
            }
        }
        found.iter().filter_map(|p| self.pick(p, false).ok()).filter(|i| i.allowed).collect()
    }

    pub fn list(&self) -> Vec<String> {
        let mut all: Vec<String> = self.files.iter().chain(&self.folders).map(|p| show(p)).collect();
        all.sort();
        all
    }

    pub fn revoke(&mut self, shown: &str) {
        self.files.retain(|p| show(p) != shown);
        self.folders.retain(|p| show(p) != shown);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn folder(name: &str) -> PathBuf {
        let path = std::env::temp_dir().join(format!("ultron-test-{}-{name}", std::process::id()));
        fs::create_dir_all(path.join("inside")).unwrap();
        fs::write(path.join("notes.txt"), "hello").unwrap();
        fs::write(path.join("inside").join("my budget.txt"), "45").unwrap();
        fs::write(path.join(".env"), "KEY=1").unwrap();
        path
    }

    #[test]
    fn reading_needs_permission() {
        let mut p = Permissions::default();
        let item = p.pick(&folder("a").join("notes.txt"), false).unwrap();
        assert!(!item.allowed);
        assert!(p.read(item.id).is_err());
        assert!(p.read(999).is_err());
        p.decide(item.id, "deny").unwrap();
        assert!(p.read(item.id).is_err());
    }

    #[test]
    fn once_works_one_time_only() {
        let mut p = Permissions::default();
        let item = p.pick(&folder("b").join("notes.txt"), false).unwrap();
        p.decide(item.id, "once").unwrap();
        assert_eq!(p.read(item.id).unwrap().2, b"hello");
        assert!(p.read(item.id).is_err());
        assert!(p.list().is_empty());
    }

    #[test]
    fn session_lasts_until_revoked() {
        let mut p = Permissions::default();
        let item = p.pick(&folder("c").join("notes.txt"), false).unwrap();
        p.decide(item.id, "session").unwrap();
        assert!(p.read(item.id).is_ok() && p.read(item.id).is_ok());
        let shown = p.list()[0].clone();
        p.revoke(&shown);
        assert!(p.read(item.id).is_err());
    }

    #[test]
    fn folder_covers_only_its_own_files() {
        let mut p = Permissions::default();
        let (mine, other) = (folder("d"), folder("dd")); // "d" is a prefix of "dd"
        let item = p.pick(&mine, true).unwrap();
        assert!(p.find("budget").is_empty());
        p.decide(item.id, "session").unwrap();
        let found = p.find("my budget file");
        assert_eq!(found.len(), 1);
        assert_eq!(p.read(found[0].id).unwrap().2, b"45");
        assert!(!p.pick(&other.join("notes.txt"), false).unwrap().allowed);
        assert!(p.pick(&mine.join("inside/../notes.txt"), false).unwrap().allowed);
        assert!(!p.pick(&mine.join("../").join(other.file_name().unwrap()).join("notes.txt"), false).unwrap().allowed);
    }

    #[test]
    fn secret_files_are_always_blocked() {
        let mut p = Permissions::default();
        let place = folder("e");
        let item = p.pick(&place, true).unwrap();
        p.decide(item.id, "session").unwrap();
        assert!(p.pick(&place.join(".env"), false).is_err());
        assert!(p.find("env").is_empty());
        for name in [".env.local", "fake.env", "server.PEM", "id_rsa", "Login Data", "a.txt:b", ".ssh/config"] {
            assert!(is_blocked(Path::new(name)), "{name}");
        }
        for name in ["notes.txt", "environment.md", "keynote.docx", "monkey.png"] {
            assert!(!is_blocked(Path::new(name)), "{name}");
        }
    }
}
