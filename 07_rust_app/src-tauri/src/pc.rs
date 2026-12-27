//! The actions Ultron can do on this PC. There is no code here that deletes, sends, buys,
//! installs, types into other programs or runs commands, so nobody can talk Ultron into it.
use crate::words::{Media, Wish};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::Url;
use windows::Media::Control::GlobalSystemMediaTransportControlsSessionManager as MediaManager;
use windows::Win32::Foundation::{CloseHandle, HWND, LPARAM, WPARAM};
use windows::Win32::Media::Audio::Endpoints::IAudioEndpointVolume;
use windows::Win32::Media::Audio::{IMMDeviceEnumerator, MMDeviceEnumerator, eMultimedia, eRender};
use windows::Win32::System::Com::{CLSCTX_ALL, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize};
use windows::Win32::System::Shutdown::LockWorkStation;
use windows::Win32::System::Threading::{OpenProcess, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW};
use windows::Win32::System::SystemInformation::GetTickCount;
use windows::Win32::UI::Input::KeyboardAndMouse::{GetLastInputInfo, LASTINPUTINFO};
use windows::Win32::UI::Shell::{
    BHID_EnumItems, FOLDERID_AppsFolder, FOLDERID_Desktop, SHGetKnownFolderPath, IEnumShellItems, IShellDispatch, IShellItem, KF_FLAG_DEFAULT,
    SHGetKnownFolderItem, SIGDN, SIGDN_NORMALDISPLAY, SIGDN_PARENTRELATIVEPARSING, Shell, ShellExecuteW,
};
use windows::Win32::UI::WindowsAndMessaging::{
    EnumWindows, GetWindowTextW, GetWindowThreadProcessId, IsWindowVisible, PostMessageW, SW_SHOWNORMAL, WM_CLOSE,
};
use windows::core::{BOOL, HSTRING, PWSTR, w};

type Answer<T> = Result<T, String>;

#[derive(Clone, Debug, PartialEq)]
pub struct Window {
    handle: isize,
    process: u32,
    title: String,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Action {
    App { name: String, id: String },
    Folder { name: String, path: String },
    Site { name: String, url: String },
    Close { name: String, windows: Vec<Window> },
    Volume(u8),
    VolumeBy(i8),
    Sound(bool),
    Media(Media),
    Desktop,
    Lock,
    /// Written by the service and saved by main.rs, because it takes a while.
    Document { kind: String, request: String, web: bool, talk: String },
    PhoneTest,
}

const SITES: [(&str, &str); 22] = [
    ("youtube", "https://www.youtube.com"), ("google", "https://www.google.com"), ("gmail", "https://mail.google.com"),
    ("google maps", "https://maps.google.com"), ("maps", "https://maps.google.com"), ("google drive", "https://drive.google.com"),
    ("github", "https://github.com"), ("wikipedia", "https://www.wikipedia.org"), ("whatsapp", "https://web.whatsapp.com"),
    ("chatgpt", "https://chatgpt.com"), ("claude", "https://claude.ai"), ("netflix", "https://www.netflix.com"),
    ("facebook", "https://www.facebook.com"), ("instagram", "https://www.instagram.com"), ("twitter", "https://x.com"),
    ("x", "https://x.com"), ("reddit", "https://www.reddit.com"), ("linkedin", "https://www.linkedin.com"),
    ("twitch", "https://www.twitch.tv"), ("spotify", "https://open.spotify.com"), ("amazon", "https://www.amazon.com"),
    ("tiktok", "https://www.tiktok.com"),
];
const FOLDERS: [(&str, &str); 8] = [
    ("downloads", "shell:Downloads"), ("documents", "shell:Personal"), ("desktop", "shell:Desktop"),
    ("pictures", "shell:My Pictures"), ("photos", "shell:My Pictures"), ("music", "shell:My Music"),
    ("videos", "shell:My Video"), ("recycle bin", "shell:RecycleBinFolder"),
];
/// Names people say for programs that Windows calls something else.
const NICKNAMES: [(&str, &str); 9] = [
    ("files", "file explorer"), ("explorer", "file explorer"), ("chrome", "google chrome"), ("edge", "microsoft edge"),
    ("vs code", "visual studio code"), ("vscode", "visual studio code"), ("code", "visual studio code"),
    ("calc", "calculator"), ("powershell", "windows powershell"),
];
const ENDINGS: [&str; 16] = [".com", ".org", ".net", ".io", ".dev", ".ai", ".ma", ".fr", ".uk", ".tv", ".gov", ".edu", ".co", ".app", ".me", ".de"];

fn full_name(name: &str) -> &str {
    NICKNAMES.iter().find(|(short, _)| *short == name).map_or(name, |(_, long)| long)
}

/// A web address, or nothing if it could be anything else.
pub fn address(text: &str) -> Option<String> {
    let url = Url::parse(text).ok()?;
    let fine = matches!(url.scheme(), "https" | "http") && url.host_str().is_some() && url.username().is_empty() && url.password().is_none();
    fine.then(|| url.to_string())
}

pub fn kind_name(kind: &str) -> &'static str {
    match kind {
        "pdf" => "PDF",
        "docx" => "Word document",
        _ => "text file",
    }
}

/// The real desktop folder, also if OneDrive moved it.
pub fn desktop() -> Option<PathBuf> {
    #[cfg(debug_assertions)]
    if let Ok(path) = std::env::var("ULTRON_TEST_DESKTOP") {
        return Some(path.into());
    }
    unsafe {
        let text = SHGetKnownFolderPath(&FOLDERID_Desktop, KF_FLAG_DEFAULT, None).ok()?;
        let path = text.to_string().ok();
        CoTaskMemFree(Some(text.0 as _));
        path.map(PathBuf::from)
    }
}

/// A name for a new file that Windows accepts and that does not exist yet.
pub fn free_name(folder: &Path, title: &str, ending: &str) -> PathBuf {
    let clean: String = title.chars().map(|c| if c.is_control() || r#"<>:"/\|?*"#.contains(c) { ' ' } else { c }).collect();
    let short: String = clean.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(70).collect();
    let name = match short.trim_matches(['.', ' ']) {
        "" => "Ultron document",
        name => name,
    };
    // The names below belong to old devices, and Windows would not make such a file.
    let device = ["con", "prn", "aux", "nul"].contains(&name.to_lowercase().as_str());
    let name = if device { format!("{name} document") } else { name.to_string() };
    (1..).map(|n| folder.join(if n == 1 { format!("{name}.{ending}") } else { format!("{name} ({n}).{ending}") }))
        .find(|path| !path.exists()).expect("there is always a free number")
}

/// Open a file that Ultron made, or show it in its folder.
pub fn show_file(path: &Path, folder: bool) -> Answer<()> {
    if !path.exists() {
        return Err("That file is no longer there.".into());
    }
    if !folder {
        return start(&path.to_string_lossy());
    }
    std::process::Command::new("explorer.exe").raw_arg(format!("/select,\"{}\"", path.display())).spawn().map(|_| ())
        .map_err(|_| "Windows could not open the folder.".into())
}

/// Seconds since the keyboard or mouse was last used.
pub fn idle_seconds() -> u64 {
    let mut last = LASTINPUTINFO { cbSize: size_of::<LASTINPUTINFO>() as u32, dwTime: 0 };
    unsafe {
        if !GetLastInputInfo(&mut last).as_bool() {
            return 0;
        }
        u64::from(GetTickCount().wrapping_sub(last.dwTime)) / 1000
    }
}

impl Action {
    /// Turn a wish into something this PC can do. Nothing if it does not know the name.
    pub fn from(wish: &Wish) -> Option<Action> {
        Some(match wish {
            Wish::Open(name) => Self::open(name)?,
            Wish::Close(name) => {
                let windows = find_windows(full_name(name));
                if windows.is_empty() {
                    return None;
                }
                Action::Close { name: name.clone(), windows }
            }
            Wish::Search { site, words } => {
                let (start, key) = if site == "youtube" { ("https://www.youtube.com/results", "search_query") } else { ("https://www.google.com/search", "q") };
                let url = Url::parse_with_params(start, [(key, words)]).ok()?;
                Action::Site { name: format!("{} for {words}", if site == "youtube" { "YouTube" } else { "Google" }), url: url.to_string() }
            }
            Wish::Volume(n) => Action::Volume(*n),
            Wish::VolumeBy(n) => Action::VolumeBy(*n),
            Wish::Sound(on) => Action::Sound(*on),
            Wish::Media(m) => Action::Media(*m),
            Wish::Desktop => Action::Desktop,
            Wish::Lock => Action::Lock,
            Wish::Report | Wish::Stop | Wish::Resume => return None,
        })
    }

    fn open(name: &str) -> Option<Action> {
        if let Some((name, path)) = FOLDERS.iter().find(|(folder, _)| *folder == name) {
            return Some(Action::Folder { name: name.to_string(), path: path.to_string() });
        }
        if let Some((name, id)) = find_app(full_name(name)) {
            return Some(Action::App { name, id });
        }
        if let Some((name, url)) = SITES.iter().find(|(site, _)| *site == name) {
            return Some(Action::Site { name: name.to_string(), url: url.to_string() });
        }
        let host = name.trim_start_matches("https://").trim_start_matches("http://");
        let bare = host.split('/').next()?;
        let site = !name.contains(' ') && ENDINGS.iter().any(|e| bare.ends_with(e)) && bare.len() > 4;
        site.then(|| address(&format!("https://{host}"))).flatten().map(|url| Action::Site { name: bare.into(), url })
    }

    pub fn can_lose_work(&self) -> bool {
        matches!(self, Action::Close { .. } | Action::PhoneTest)
    }

    /// Short and spoken, for the permission window and the record.
    pub fn title(&self) -> String {
        match self {
            Action::App { name, .. } | Action::Site { name, .. } => format!("Open {name}"),
            Action::Folder { name, .. } => format!("Open the {name} folder"),
            Action::Close { name, windows } if windows.len() == 1 => format!("Close {name}"),
            Action::Close { name, windows } => format!("Close {} windows of {name}", windows.len()),
            Action::Volume(n) => format!("Set the volume to {n} percent"),
            Action::VolumeBy(n) => format!("Turn the volume {}", if *n > 0 { "up" } else { "down" }),
            Action::Sound(on) => format!("{} the sound of this PC", if *on { "Turn on" } else { "Mute" }),
            Action::Media(m) => match m {
                Media::Play => "Play the music or video",
                Media::Pause => "Pause the music or video",
                Media::Next => "Go to the next song",
                Media::Previous => "Go to the previous song",
            }.into(),
            Action::Desktop => "Show the desktop".into(),
            Action::Lock => "Lock this PC".into(),
            Action::Document { kind, .. } => format!("Write a {} on your desktop", kind_name(kind)),
            Action::PhoneTest => "Call your phone".into(),
        }
    }

    /// Exactly what it touches.
    pub fn detail(&self) -> String {
        match self {
            Action::Site { url, .. } => url.clone(),
            Action::Document { request, .. } => request.clone(),
            Action::PhoneTest => "Twilio may charge your account for this call.".into(),
            Action::Close { windows, .. } => windows.iter().map(|w| w.title.as_str()).collect::<Vec<_>>().join("\n"),
            _ => String::new(),
        }
    }

    /// Do it, and answer with what really happened.
    pub fn run(&self) -> Answer<String> {
        let failed = |e: windows::core::Error| format!("Windows did not let me do that: {}", e.message());
        match self {
            Action::App { name, id } => start(&format!(r"shell:AppsFolder\{id}")).map(|_| format!("Opening {name}.")),
            Action::Folder { name, path } => start(path).map(|_| format!("Opening your {name} folder.")),
            Action::Site { name, url } => start(&address(url).ok_or("That is not a web address.")?).map(|_| format!("Opening {name}.")),
            Action::Close { name, windows } => close(name, windows),
            Action::Volume(n) => with_volume(|v| unsafe {
                v.SetMute(false, std::ptr::null())?;
                v.SetMasterVolumeLevelScalar(f32::from(*n) / 100., std::ptr::null())
            }).map_err(failed),
            Action::VolumeBy(n) => with_volume(|v| unsafe {
                let now = v.GetMasterVolumeLevelScalar()? + f32::from(*n) / 100.;
                v.SetMute(false, std::ptr::null())?;
                v.SetMasterVolumeLevelScalar(now.clamp(0., 1.), std::ptr::null())
            }).map_err(failed),
            Action::Sound(on) => {
                with_volume(|v| unsafe { v.SetMute(!on, std::ptr::null()) }).map_err(failed)?;
                Ok(if *on { "The sound is on.".into() } else { "The PC is muted. That includes my voice.".into() })
            }
            Action::Media(what) => media(*what),
            Action::Desktop => {
                let shell: IShellDispatch = unsafe { CoCreateInstance(&Shell, None, CLSCTX_ALL) }.map_err(failed)?;
                unsafe { shell.MinimizeAll() }.map_err(failed)?;
                Ok("Here is your desktop.".into())
            }
            Action::Document { .. } | Action::PhoneTest => Err("This needs the service.".into()),
            Action::Lock => unsafe { LockWorkStation() }.map(|_| "Locking your PC.".into()).map_err(failed),
        }
    }
}

/// Windows shell calls need their own prepared thread.
pub fn on_shell_thread<T: Send + 'static>(work: impl FnOnce() -> T + Send + 'static) -> Option<T> {
    std::thread::spawn(move || {
        let ready = unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED) }.is_ok();
        let result = work();
        if ready {
            unsafe { CoUninitialize() };
        }
        result
    }).join().ok()
}

fn start(what: &str) -> Answer<()> {
    let result = unsafe { ShellExecuteW(None, w!("open"), &HSTRING::from(what), None, None, SW_SHOWNORMAL) };
    if result.0 as usize > 32 { Ok(()) } else { Err("Windows could not open that.".into()) }
}

/* ---------- Installed programs ---------- */

static APPS: Mutex<Option<(Instant, Vec<(String, String)>)>> = Mutex::new(None);

fn text_of(item: &IShellItem, kind: SIGDN) -> Option<String> {
    unsafe {
        let text = item.GetDisplayName(kind).ok()?;
        let copy = text.to_string().ok();
        CoTaskMemFree(Some(text.0 as _));
        copy
    }
}

/// Everything in the Start menu, including Store apps.
fn installed() -> windows::core::Result<Vec<(String, String)>> {
    let mut apps = Vec::new();
    unsafe {
        let folder: IShellItem = SHGetKnownFolderItem(&FOLDERID_AppsFolder, KF_FLAG_DEFAULT, None)?;
        let items: IEnumShellItems = folder.BindToHandler(None, &BHID_EnumItems)?;
        loop {
            let mut one = [None];
            let mut count = 0;
            if items.Next(&mut one, Some(&mut count)).is_err() || count == 0 {
                break;
            }
            let Some(item) = one[0].take() else { break };
            if let (Some(name), Some(id)) = (text_of(&item, SIGDN_NORMALDISPLAY), text_of(&item, SIGDN_PARENTRELATIVEPARSING)) {
                if !name.to_lowercase().contains("uninstall") {
                    apps.push((name, id));
                }
            }
        }
    }
    Ok(apps)
}

fn find_app(wanted: &str) -> Option<(String, String)> {
    let mut apps = APPS.lock().unwrap_or_else(|e| e.into_inner());
    if apps.as_ref().is_none_or(|(since, _)| since.elapsed() > Duration::from_secs(300)) {
        *apps = Some((Instant::now(), installed().unwrap_or_default()));
    }
    best(wanted, &apps.as_ref()?.1)
}

/// The exact name, or else the shortest name that starts with the words, or contains them all.
fn best(wanted: &str, apps: &[(String, String)]) -> Option<(String, String)> {
    let words: Vec<&str> = wanted.split_whitespace().collect();
    if words.is_empty() {
        return None;
    }
    let rank = |name: &str| {
        let name = name.to_lowercase();
        let parts: Vec<&str> = name.split(|c: char| !c.is_alphanumeric() && c != '+' && c != '.').filter(|p| !p.is_empty()).collect();
        if name == wanted {
            Some(0)
        } else if parts.starts_with(&words) {
            Some(1)
        } else if wanted.len() >= 4 && words.iter().all(|w| parts.contains(w)) {
            Some(2)
        } else {
            None
        }
    };
    apps.iter().filter_map(|app| rank(&app.0).map(|r| (r, app.0.len(), app))).min_by_key(|(r, len, _)| (*r, *len)).map(|(.., app)| app.clone())
}

/* ---------- Windows on the screen ---------- */

unsafe extern "system" fn collect(window: HWND, list: LPARAM) -> BOOL {
    unsafe { (*(list.0 as *mut Vec<HWND>)).push(window) };
    true.into()
}

fn program_of(process: u32) -> String {
    let mut path = [0u16; 520];
    let mut size = path.len() as u32;
    unsafe {
        let Ok(handle) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, process) else { return String::new() };
        let read = QueryFullProcessImageNameW(handle, PROCESS_NAME_WIN32, PWSTR(path.as_mut_ptr()), &mut size);
        let _ = CloseHandle(handle);
        if read.is_err() {
            return String::new();
        }
    }
    let path = String::from_utf16_lossy(&path[..size as usize]);
    Path::new(&path).file_stem().map_or(String::new(), |n| n.to_string_lossy().to_lowercase())
}

fn find_windows(wanted: &str) -> Vec<Window> {
    let mut all: Vec<HWND> = Vec::new();
    let _ = unsafe { EnumWindows(Some(collect), LPARAM(&raw mut all as isize)) };
    let mut found = Vec::new();
    for window in all {
        let (mut text, mut process) = ([0u16; 512], 0);
        let length = unsafe {
            if !IsWindowVisible(window).as_bool() {
                continue;
            }
            GetWindowThreadProcessId(window, Some(&mut process));
            GetWindowTextW(window, &mut text)
        };
        if length == 0 || process == std::process::id() {
            continue;
        }
        let title = String::from_utf16_lossy(&text[..length as usize]).replace('\u{200b}', "");
        let program = program_of(process);
        // The desktop and the taskbar belong to explorer too.
        if title == "Program Manager" || program == "textinputhost" {
            continue;
        }
        if belongs(wanted, &title, &program) {
            found.push(Window { handle: window.0 as isize, process, title });
        }
    }
    found
}

fn belongs(wanted: &str, title: &str, program: &str) -> bool {
    let title = title.to_lowercase();
    program == wanted || title == wanted || title.ends_with(&format!(" - {wanted}")) || program == wanted.replace(' ', "")
}

/// Ask each window to close, as if the user pressed X. Programs can still ask to save.
fn close(name: &str, windows: &[Window]) -> Answer<String> {
    for window in windows {
        let handle = HWND(window.handle as _);
        let mut process = 0;
        unsafe { GetWindowThreadProcessId(handle, Some(&mut process)) };
        if process == window.process {
            unsafe { PostMessageW(Some(handle), WM_CLOSE, WPARAM(0), LPARAM(0)) }.map_err(|_| "Windows did not let me close it.")?;
        }
    }
    std::thread::sleep(Duration::from_millis(900));
    let left = find_windows(full_name(name)).iter().filter(|w| windows.iter().any(|old| old.handle == w.handle)).count();
    Ok(if left == 0 { format!("I closed {name}.") } else { format!("I asked {name} to close, but it is still open. It may be asking you to save.") })
}

/* ---------- Sound ---------- */

fn with_volume(change: impl Fn(&IAudioEndpointVolume) -> windows::core::Result<()>) -> windows::core::Result<String> {
    unsafe {
        let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
        let speaker = devices.GetDefaultAudioEndpoint(eRender, eMultimedia)?;
        let volume: IAudioEndpointVolume = speaker.Activate(CLSCTX_ALL, None)?;
        change(&volume)?;
        // Read it back, so the answer is what really happened.
        Ok(format!("The volume is {} percent.", (volume.GetMasterVolumeLevelScalar()? * 100.).round()))
    }
}

fn media(what: Media) -> Answer<String> {
    let attempt = || -> windows::core::Result<bool> {
        let session = MediaManager::RequestAsync()?.join()?.GetCurrentSession()?;
        match what {
            Media::Play => session.TryPlayAsync()?.join(),
            Media::Pause => session.TryPauseAsync()?.join(),
            Media::Next => session.TrySkipNextAsync()?.join(),
            Media::Previous => session.TrySkipPreviousAsync()?.join(),
        }
    };
    match attempt() {
        Ok(true) => Ok(match what {
            Media::Play => "Playing.",
            Media::Pause => "Paused.",
            Media::Next => "Next one.",
            Media::Previous => "Going back one.",
        }.into()),
        Ok(false) => Err("The player did not accept that.".into()),
        Err(_) => Err("I cannot find any music or video that is open.".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn finds_the_right_program() {
        let apps: Vec<(String, String)> = ["Notepad", "Notepad++", "Google Chrome", "Windows Security", "Word", "WordPad", "Settings"]
            .map(|n| (n.to_string(), n.to_string())).to_vec();
        let name = |w: &str| best(w, &apps).map(|a| a.0);
        assert_eq!(name("notepad").as_deref(), Some("Notepad"));
        assert_eq!(name("chrome").as_deref(), Some("Google Chrome"));
        assert_eq!(name("word").as_deref(), Some("Word"));
        assert_eq!(name("window"), None);
        assert_eq!(name("door"), None);
    }

    #[test]
    fn only_web_addresses_open() {
        assert!(address("https://example.com/a?b=c").is_some());
        for bad in ["file:///C:/Windows", "javascript:alert(1)", "ms-settings:", "C:\\Windows\\notepad.exe", "https://user:pass@example.com"] {
            assert!(address(bad).is_none(), "{bad}");
        }
        assert_eq!(Action::open("budget.txt"), None);
        assert!(matches!(Action::open("example.com"), Some(Action::Site { .. })));
    }

    #[test]
    fn new_files_get_safe_free_names() {
        let folder = std::env::temp_dir().join(format!("ultron-names-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let name = |title: &str| free_name(&folder, title, "pdf").file_name().unwrap().to_string_lossy().into_owned();
        assert_eq!(name("Volcanoes: how they work"), "Volcanoes how they work.pdf");
        assert_eq!(name("..\\..\\evil/..//name"), "evil .. name.pdf");
        assert_eq!(name("con"), "con document.pdf");
        assert_eq!(name("..."), "Ultron document.pdf");
        std::fs::write(folder.join("Plan.pdf"), "x").unwrap();
        assert_eq!(name("Plan"), "Plan (2).pdf");
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn closes_only_what_was_named() {
        assert!(belongs("notepad", "notes.txt - Notepad", "notepad"));
        assert!(belongs("word", "Letter - Word", "winword"));
        assert!(!belongs("notepad", "How to use notepad - Google Chrome", "chrome"));
    }
}
