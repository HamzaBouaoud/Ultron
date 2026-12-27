//! Keys that work in every program. The emergency stop runs here, so it also works if the page hangs.
//! The page decides about all others.
use std::sync::{Mutex, PoisonError};
use tauri::{AppHandle, Emitter};
use windows::Win32::UI::Input::KeyboardAndMouse::{MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, RegisterHotKey, VK_END, VK_SPACE};
use windows::Win32::UI::WindowsAndMessaging::{GetMessageW, MSG, WM_HOTKEY};

/// All with Ctrl+Alt. "type2" is only used if another program has "type".
const KEYS: [(&str, u16); 8] = [
    ("stop", VK_END.0), ("talk", b'V' as u16), ("type", VK_SPACE.0), ("toggle", b'H' as u16),
    ("quiet", b'X' as u16), ("yes", b'Y' as u16), ("no", b'N' as u16), ("type2", b'I' as u16),
];

/// Keys that another program already uses.
static TAKEN: Mutex<Vec<&str>> = Mutex::new(Vec::new());

fn taken() -> std::sync::MutexGuard<'static, Vec<&'static str>> {
    TAKEN.lock().unwrap_or_else(PoisonError::into_inner)
}

#[tauri::command]
pub fn taken_keys() -> Vec<&'static str> {
    taken().clone()
}

pub fn watch(handle: AppHandle) {
    std::thread::spawn(move || {
        for (id, (name, key)) in (1..).zip(KEYS) {
            if name == "type2" && !taken().contains(&"type") {
                continue;
            }
            // SAFETY: the keys belong to this thread, which also reads their messages below.
            if unsafe { RegisterHotKey(None, id, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, key.into()) }.is_err() {
                taken().push(name);
            }
        }
        let mut message = MSG::default();
        // SAFETY: the message is a plain struct on this stack.
        while unsafe { GetMessageW(&mut message, None, 0, 0) }.as_bool() {
            if message.message != WM_HOTKEY {
                continue;
            }
            match message.wParam.0.checked_sub(1).and_then(|at| KEYS.get(at)) {
                Some(("stop", _)) => crate::stop_all(&handle),
                Some((name, _)) => { let _ = handle.emit("key", name.trim_end_matches('2')); }
                None => {}
            }
        }
    });
}
