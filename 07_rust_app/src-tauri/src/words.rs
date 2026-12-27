//! Turns a plain command such as "open Notepad and set the volume to 30" into steps,
//! without any AI. Anything else is not a command, and goes to the brain.

#[derive(Clone, Debug, PartialEq)]
pub enum Wish {
    Open(String),
    Close(String),
    Search { site: String, words: String },
    Volume(u8),
    VolumeBy(i8),
    Sound(bool),
    Media(Media),
    Desktop,
    Lock,
    Report,
    Stop,
    Resume,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Media {
    Play,
    Pause,
    Next,
    Previous,
}

const BEFORE: [&str; 17] = [
    "hey ", "okay ", "ok ", "ultron ", "please ", "can you ", "could you ", "would you ", "will you ",
    "i want you to ", "go ahead and ", "now ", "just ", "then ", "and ", "also ", "kindly ",
];
const AFTER: [&str; 6] = [" please", " for me", " now", " ultron", " right now", " thanks"];

/// Small letters, no punctuation at the edges, no polite words.
fn plain(text: &str) -> String {
    let mut text: String = text.to_lowercase().replace([',', '!', '?', '"', '“', '”'], " ");
    text = text.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut text = text.trim_end_matches(['.', ' ', ';']).to_string();
    loop {
        let before = text.len();
        for word in BEFORE {
            if let Some(rest) = text.strip_prefix(word) {
                text = rest.to_string();
            }
        }
        for word in AFTER {
            if let Some(rest) = text.strip_suffix(word) {
                text = rest.trim_end().to_string();
            }
        }
        if text.len() == before {
            return text;
        }
    }
}

pub fn read(message: &str) -> Option<Vec<Wish>> {
    let text = plain(message);
    if text.is_empty() || text.len() > 200 {
        return None;
    }
    if let Some(wish) = one(&text) {
        // "open word and excel" is two wishes, but "search for salt and pepper" is one.
        if !matches!(wish, Wish::Open(_) | Wish::Close(_)) || !text.contains(" and ") {
            return Some(vec![wish]);
        }
    }
    let parts: Vec<String> = text.replace(" and then ", " and ").split(" and ").map(plain).collect();
    if parts.len() > 5 {
        return None;
    }
    let mut wishes: Vec<Wish> = Vec::new();
    for part in &parts {
        // "open word and excel", but not "open Notepad and tell me a joke".
        let same = match wishes.last().filter(|_| part.split(' ').count() <= 3) {
            Some(Wish::Open(_)) => Some(Wish::Open(thing(part))),
            Some(Wish::Close(_)) => Some(Wish::Close(thing(part))),
            _ => None,
        };
        wishes.push(one(part).or(same)?);
    }
    Some(wishes)
}

/// "my Downloads folder" is "downloads".
fn thing(text: &str) -> String {
    let mut text = text.trim();
    for word in ["up ", "the ", "my ", "a "] {
        text = text.strip_prefix(word).unwrap_or(text);
    }
    for word in [" folder", " app", " application", " program", " website", " window"] {
        text = text.strip_suffix(word).unwrap_or(text);
    }
    text.trim().to_string()
}

fn number(text: &str) -> Option<u8> {
    const WORDS: [(&str, u8); 13] = [
        ("zero", 0), ("five", 5), ("ten", 10), ("twenty", 20), ("thirty", 30), ("forty", 40), ("fifty", 50),
        ("sixty", 60), ("seventy", 70), ("eighty", 80), ("ninety", 90), ("hundred", 100), ("one hundred", 100),
    ];
    let text = text.trim_end_matches('%').trim_end_matches(" percent").trim();
    match text {
        "half" => return Some(50),
        "max" | "maximum" | "full" => return Some(100),
        _ => {}
    }
    WORDS.iter().find(|(word, _)| *word == text).map(|(_, n)| *n)
        .or_else(|| text.parse().ok()).filter(|n| *n <= 100)
}

fn one(text: &str) -> Option<Wish> {
    use Media::*;
    let is = |list: &[&str]| list.contains(&text);
    if is(&["stop everything", "emergency stop", "stop all actions"]) {
        return Some(Wish::Stop);
    }
    if is(&["resume", "resume actions", "you can continue", "resume everything"]) {
        return Some(Wish::Resume);
    }
    if is(&["show the desktop", "show desktop", "minimize everything", "minimise everything", "minimize all windows", "show me the desktop"]) {
        return Some(Wish::Desktop);
    }
    if is(&["lock my pc", "lock the pc", "lock my computer", "lock the computer", "lock the screen", "lock my screen", "lock windows"]) {
        return Some(Wish::Lock);
    }
    if is(&["how is my pc", "how is my computer", "how's my pc", "how's my computer", "system status", "how is my pc doing",
            "how's my pc doing", "how is my computer doing", "pc status", "how much space do i have left", "how much disk space do i have"]) {
        return Some(Wish::Report);
    }
    if is(&["next song", "next track", "next", "skip", "skip this song", "skip this", "play the next song", "next video"]) {
        return Some(Wish::Media(Next));
    }
    if is(&["previous song", "previous track", "go back a song", "play the previous song", "last song"]) {
        return Some(Wish::Media(Previous));
    }
    if is(&["pause", "pause the music", "pause music", "pause the video", "pause it", "pause the song", "stop the music", "stop the song", "stop the video", "stop music"]) {
        return Some(Wish::Media(Pause));
    }
    if is(&["play", "play music", "play the music", "resume the music", "continue the music", "unpause", "play the video", "resume the video", "continue the video"]) {
        return Some(Wish::Media(Play));
    }
    if is(&["volume up", "turn up the volume", "turn the volume up", "turn it up", "increase the volume", "raise the volume", "louder"]) {
        return Some(Wish::VolumeBy(10));
    }
    if is(&["volume down", "turn down the volume", "turn the volume down", "turn it down", "decrease the volume", "lower the volume", "quieter"]) {
        return Some(Wish::VolumeBy(-10));
    }
    if is(&["mute my pc", "mute the pc", "mute the computer", "mute my computer", "mute the sound", "mute the volume", "turn off the sound", "turn the sound off"]) {
        return Some(Wish::Sound(false));
    }
    if is(&["unmute my pc", "unmute the pc", "unmute the computer", "unmute my computer", "unmute the sound", "unmute the volume", "unmute", "turn on the sound", "turn the sound on"]) {
        return Some(Wish::Sound(true));
    }
    for start in ["set the volume to ", "set volume to ", "volume to ", "volume ", "turn the volume to ", "turn the volume up to ",
                  "turn the volume down to ", "put the volume at ", "put the volume on ", "change the volume to "] {
        if let Some(n) = text.strip_prefix(start).and_then(number) {
            return Some(Wish::Volume(n));
        }
    }
    let after = |list: &[&str]| list.iter().find_map(|start| text.strip_prefix(start)).map(str::trim).filter(|t| !t.is_empty());
    if let Some(words) = after(&["search youtube for ", "search on youtube for ", "youtube search for "]) {
        return Some(search("youtube", words));
    }
    if let Some(words) = after(&["play "]).and_then(|t| t.strip_suffix(" on youtube")) {
        return Some(search("youtube", words));
    }
    if let Some(words) = after(&["search google for ", "search on google for ", "google "]) {
        return Some(search("google", words));
    }
    if let Some(name) = after(&["open ", "launch ", "start ", "run "]) {
        let name = thing(name);
        return (!name.is_empty()).then_some(Wish::Open(name));
    }
    if let Some(name) = after(&["close ", "quit ", "exit "]) {
        let name = thing(name);
        return (!name.is_empty()).then_some(Wish::Close(name));
    }
    None
}

pub fn search(site: &str, words: &str) -> Wish {
    Wish::Search { site: site.into(), words: words.into() }
}

/// What the language model may suggest. The user is always asked before these run.
pub fn suggested(action: &str, target: &str) -> Option<Wish> {
    let target = plain(target);
    Some(match action {
        "open" => Wish::Open(thing(&target)),
        "close" => Wish::Close(thing(&target)),
        "search_youtube" => search("youtube", &target),
        "search_google" => search("google", &target),
        "volume" => Wish::Volume(number(&target)?),
        "volume_up" => Wish::VolumeBy(10),
        "volume_down" => Wish::VolumeBy(-10),
        "mute" => Wish::Sound(false),
        "unmute" => Wish::Sound(true),
        "play" => Wish::Media(Media::Play),
        "pause" => Wish::Media(Media::Pause),
        "next" => Wish::Media(Media::Next),
        "previous" => Wish::Media(Media::Previous),
        "show_desktop" => Wish::Desktop,
        "lock" => Wish::Lock,
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plain_commands() {
        let one = |text: &str| read(text).map(|mut w| (w.len(), w.remove(0)));
        assert_eq!(one("Open Notepad."), Some((1, Wish::Open("notepad".into()))));
        assert_eq!(one("Hey Ultron, could you please open my Downloads folder?"), Some((1, Wish::Open("downloads".into()))));
        assert_eq!(one("Set the volume to 30%."), Some((1, Wish::Volume(30))));
        assert_eq!(one("Volume fifty"), Some((1, Wish::Volume(50))));
        assert_eq!(one("Turn it up!"), Some((1, Wish::VolumeBy(10))));
        assert_eq!(one("Pause the music, please."), Some((1, Wish::Media(Media::Pause))));
        assert_eq!(one("Play lo-fi beats on YouTube"), Some((1, search("youtube", "lo-fi beats"))));
        assert_eq!(one("Close Chrome"), Some((1, Wish::Close("chrome".into()))));
        assert_eq!(one("Emergency stop!"), Some((1, Wish::Stop)));
    }

    #[test]
    fn several_at_once() {
        assert_eq!(read("Open Notepad and set the volume to 30"), Some(vec![Wish::Open("notepad".into()), Wish::Volume(30)]));
        assert_eq!(read("open word and excel"), Some(vec![Wish::Open("word".into()), Wish::Open("excel".into())]));
        assert_eq!(read("search google for salt and pepper"), Some(vec![search("google", "salt and pepper")]));
    }

    #[test]
    fn questions_are_not_commands() {
        for text in ["What is the volume of a sphere?", "Don't open Notepad", "How do I close Chrome?", "volume 300",
                     "Tell me how to lock my computer", "Why did the music stop?", "Open Notepad and tell me a joke", ""] {
            assert_eq!(read(text), None, "{text}");
        }
    }

    #[test]
    fn the_model_cannot_invent_actions() {
        assert_eq!(suggested("delete", "C:/"), None);
        assert_eq!(suggested("run_command", "format c:"), None);
        assert_eq!(suggested("volume", "loud"), None);
    }
}
