//! Past conversations: one JSON file each, only on this PC.
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};
use std::{fs, io};

const LARGEST: usize = 5 * 1024 * 1024;

pub struct History {
    folder: PathBuf,
}

fn problem(what: &str) -> impl Fn(io::Error) -> String {
    move |e| format!("I could not {what} the conversation: {e}")
}

impl History {
    pub fn new(folder: PathBuf) -> Self {
        Self { folder }
    }

    /// The id becomes a file name, so it may only hold harmless characters.
    fn file(&self, id: &str) -> Result<PathBuf, String> {
        let safe = |c: char| c.is_ascii_alphanumeric() || c == '-' || c == '_';
        if id.is_empty() || id.len() > 64 || !id.chars().all(safe) {
            return Err("The conversation id is not valid.".into());
        }
        Ok(self.folder.join(format!("{id}.json")))
    }

    pub fn save(&self, id: &str, mut chat: Value) -> Result<(), String> {
        let file = self.file(id)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |t| t.as_millis() as u64);
        chat["id"] = json!(id);
        chat["updated"] = json!(now);
        let text = chat.to_string();
        if text.len() > LARGEST {
            return Err("This conversation is too long to save. Start a new session.".into());
        }
        // Write a second file first, so a crash cannot leave half a conversation.
        let half = file.with_extension("tmp");
        fs::create_dir_all(&self.folder).map_err(problem("save"))?;
        fs::write(&half, text).map_err(problem("save"))?;
        fs::rename(&half, &file).map_err(problem("save"))
    }

    /// Newest first, without the messages.
    pub fn list(&self) -> Vec<Value> {
        let Ok(entries) = fs::read_dir(&self.folder) else { return vec![] };
        let mut chats: Vec<Value> = entries
            .flatten()
            .filter_map(|e| read(&e.path()))
            .map(|c| {
                let count = c["exchanges"].as_array().map_or(0, Vec::len);
                json!({ "id": c["id"], "title": c["title"], "updated": c["updated"], "count": count })
            })
            .collect();
        chats.sort_by_key(|c| std::cmp::Reverse(c["updated"].as_u64()));
        chats
    }

    pub fn open(&self, id: &str) -> Result<Value, String> {
        read(&self.file(id)?).ok_or_else(|| "I cannot read that conversation.".into())
    }

    pub fn delete(&self, id: &str) -> Result<(), String> {
        match fs::remove_file(self.file(id)?) {
            Err(e) if e.kind() != io::ErrorKind::NotFound => Err(problem("delete")(e)),
            _ => Ok(()),
        }
    }
}

fn read(file: &Path) -> Option<Value> {
    if file.extension()? != "json" {
        return None;
    }
    let chat: Value = serde_json::from_slice(&fs::read(file).ok()?).ok()?;
    chat["id"].is_string().then_some(chat)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn saves_lists_opens_and_deletes() {
        let folder = std::env::temp_dir().join(format!("ultron-history-{}", std::process::id()));
        let history = History::new(folder.clone());
        assert!(history.list().is_empty());
        history.save("one", json!({ "title": "First", "exchanges": [{ "you": "Hi", "ultron": "Hello" }] })).unwrap();
        std::thread::sleep(std::time::Duration::from_millis(5));
        history.save("two", json!({ "title": "Second", "exchanges": [] })).unwrap();
        fs::write(folder.join("broken.json"), "{ half").unwrap();
        let titles: Vec<_> = history.list().iter().map(|c| c["title"].clone()).collect();
        assert_eq!(titles, ["Second", "First"]);
        assert_eq!(history.open("one").unwrap()["exchanges"][0]["ultron"], "Hello");
        history.delete("one").unwrap();
        assert!(history.open("one").is_err());
        fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn refuses_ids_that_leave_the_folder() {
        let history = History::new("nowhere".into());
        for id in ["../secret", "a/b", "a\\b", "C:x", ""] {
            assert!(history.open(id).is_err() && history.delete(id).is_err() && history.save(id, json!({})).is_err());
        }
    }
}
