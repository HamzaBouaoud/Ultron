//! The mini orb: the same window, made small, round and always on top. It stays the same
//! window, so the microphone keeps waiting for "Hey Ultron" without a break.
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{LazyLock, Mutex, PoisonError};
use std::time::Instant;
use tauri::{AppHandle, Emitter, LogicalSize, Manager, PhysicalPosition, PhysicalSize, Result, Size, WebviewWindow};

const ORB: f64 = 168.0;        // side of the small window, in window units
const EDGE: i32 = 12;          // space to the corner of the screen
const SMALLEST: LogicalSize<f64> = LogicalSize { width: 420.0, height: 560.0 };

#[derive(Default)]
struct Mini {
    on: bool,
    maximized: bool,
    size: PhysicalSize<u32>,
    place: PhysicalPosition<i32>,
    orb: Option<PhysicalPosition<i32>>,        // where the user dragged the orb
}

static MINI: Mutex<Mini> = Mutex::new(Mini {
    on: false, maximized: false, size: PhysicalSize { width: 0, height: 0 }, place: PhysicalPosition { x: 0, y: 0 }, orb: None,
});

static START: LazyLock<Instant> = LazyLock::new(Instant::now);
/// When it became the orb, in milliseconds after START. 0: it is not the orb.
/// Not inside MINI, because the main thread reads it and must never wait for that lock.
static SMALL_SINCE: AtomicU64 = AtomicU64::new(0);

fn clock() -> u64 {
    u64::try_from(START.elapsed().as_millis()).unwrap_or(u64::MAX).max(1)
}

/// Closing the window only makes the orb. Closing the orb really ends Ultron, but not in the
/// first two seconds, so that holding Alt+F4 does not end it by accident.
pub fn may_end() -> bool {
    let since = SMALL_SINCE.load(Ordering::Relaxed);
    since != 0 && clock().saturating_sub(since) > 2000
}

/// Never call this on the main thread: it waits for the window.
pub fn set(handle: &AppHandle, on: bool) -> Result<()> {
    let Some(window) = handle.get_webview_window("main") else { return Ok(()) };
    let mut mini = MINI.lock().unwrap_or_else(PoisonError::into_inner);
    if window.is_minimized()? {
        window.unminimize()?;
    }
    if mini.on != on {
        mini.on = on;
        SMALL_SINCE.store(if on { clock() } else { 0 }, Ordering::Relaxed);
        if on { shrink(&window, &mut mini)? } else { grow(&window, &mut mini)? }
        handle.emit("mini", on)?;
    }
    if on { Ok(()) } else { window.set_focus() }
}

fn shrink(window: &WebviewWindow, mini: &mut Mini) -> Result<()> {
    window.emit("mini", true)?;                // the panels disappear before the window gets small
    mini.maximized = window.is_maximized()?;
    if mini.maximized {
        window.unmaximize()?;
    }
    mini.size = window.inner_size()?;
    mini.place = window.outer_position()?;
    let side = (ORB * window.scale_factor()?) as i32;
    let corner = window.current_monitor()?.map(|screen| {
        let area = screen.work_area();
        PhysicalPosition::new(area.position.x + area.size.width as i32 - side - EDGE, area.position.y + area.size.height as i32 - side - EDGE)
    });
    window.set_min_size(None::<Size>)?;
    window.set_resizable(false)?;
    window.set_size(PhysicalSize::new(side, side))?;
    if let Some(place) = mini.orb.or(corner) {
        window.set_position(place)?;
    }
    window.set_always_on_top(true)?;
    window.set_skip_taskbar(true)
}

fn grow(window: &WebviewWindow, mini: &mut Mini) -> Result<()> {
    mini.orb = Some(window.outer_position()?);
    window.set_skip_taskbar(false)?;
    window.set_resizable(true)?;
    window.set_position(mini.place)?;
    window.set_size(mini.size)?;
    window.set_min_size(Some(SMALLEST))?;
    if mini.maximized {
        window.maximize()?;
    }
    window.set_always_on_top(false)
}
