//! Clicks between Ultron's parts reach the desktop behind it. The page tells where its parts
//! are. This thread compares them with the mouse and makes the window solid or not.
use std::sync::{Mutex, PoisonError};
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager};
use windows::Win32::Foundation::{HWND, POINT, RECT};
use windows::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_LBUTTON, VK_RBUTTON};
use windows::Win32::UI::WindowsAndMessaging::{GetClientRect, GetCursorPos, GetWindowRect};

/// Left, top, right and bottom in screen pixels, from the corner of the window.
type Part = [f64; 4];

/// None: the whole window takes clicks.
static PARTS: Mutex<Option<Vec<Part>>> = Mutex::new(None);

pub fn set(parts: Option<Vec<Part>>) {
    *PARTS.lock().unwrap_or_else(PoisonError::into_inner) = parts;
}

/// Where the mouse is in the window. None if it is outside.
fn mouse_in(window: HWND) -> Option<(f64, f64)> {
    let (mut mouse, mut outer, mut inner) = (POINT::default(), RECT::default(), RECT::default());
    // SAFETY: the window belongs to this program, and all three values are plain structs on the stack.
    unsafe {
        GetCursorPos(&mut mouse).ok()?;
        GetWindowRect(window, &mut outer).ok()?;
        GetClientRect(window, &mut inner).ok()?;
    }
    let border = ((outer.right - outer.left - inner.right) / 2, (outer.bottom - outer.top - inner.bottom) / 2);
    let (x, y) = (mouse.x - outer.left - border.0, mouse.y - outer.top - border.1);
    (x >= 0 && y >= 0 && x < inner.right && y < inner.bottom).then_some((f64::from(x), f64::from(y)))
}

fn hits(parts: &[Part], (x, y): (f64, f64)) -> bool {
    parts.iter().any(|p| x >= p[0] && y >= p[1] && x < p[2] && y < p[3])
}

pub fn watch(handle: AppHandle) {
    std::thread::spawn(move || {
        let mut open = false;
        let mut told = (0.0, 0.0);
        let mut turn = 0_u8;
        loop {
            // Slower while the whole window takes clicks, for example as the mini orb.
            let whole = !open && PARTS.lock().unwrap_or_else(PoisonError::into_inner).is_none();
            std::thread::sleep(Duration::from_millis(if whole { 150 } else { 30 }));
            // Never change in the middle of a click or a drag.
            // SAFETY: only reads the state of the mouse buttons.
            if unsafe { GetAsyncKeyState(i32::from(VK_LBUTTON.0)) < 0 || GetAsyncKeyState(i32::from(VK_RBUTTON.0)) < 0 } {
                continue;
            }
            let Some(window) = handle.get_webview_window("main") else { return };
            let Ok(raw) = window.hwnd() else { continue };
            let Some(mouse) = mouse_in(HWND(raw.0)) else { continue };
            // The cockpit leans towards the mouse, also while clicks go to the desktop.
            turn = (turn + 1) % 3;
            if open && turn == 0 && mouse != told {
                told = mouse;
                let _ = handle.emit("mouse", mouse);
            }
            let wanted = PARTS.lock().unwrap_or_else(PoisonError::into_inner).as_ref().is_some_and(|parts| !hits(parts, mouse));
            if wanted != open && window.set_ignore_cursor_events(wanted).is_ok() {
                open = wanted;
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::hits;

    #[test]
    fn only_the_parts_take_clicks() {
        let parts = [[10.0, 10.0, 50.0, 30.0], [100.0, 0.0, 120.0, 20.0]];
        assert!(hits(&parts, (10.0, 10.0)) && hits(&parts, (119.0, 5.0)));
        assert!(!hits(&parts, (50.0, 20.0)) && !hits(&parts, (70.0, 15.0)) && !hits(&[], (1.0, 1.0)));
    }
}
