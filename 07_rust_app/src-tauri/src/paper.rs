//! Prints a document as a PDF. A hidden page (ui/paper.html) lays it out, and the same
//! browser engine that shows the app prints it. So every language works, and there is
//! no extra program to install.
use crate::App;
use serde_json::Value;
use std::path::Path;
use std::sync::mpsc;
use std::time::Duration;
use tauri::{AppHandle, WebviewUrl, WebviewWindowBuilder};
use webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2_7;
use webview2_com::PrintToPdfCompletedHandler;
use windows::core::{HSTRING, Interface};

pub struct Paper {
    pub content: Value,
    pub ready: Option<mpsc::Sender<()>>,
}

const FAILED: &str = "I could not make the PDF.";

pub async fn print(handle: &AppHandle, app: &App, path: &Path, content: Value) -> Result<(), String> {
    let (ready, is_ready) = mpsc::channel();
    {
        let mut paper = app.paper.lock().unwrap_or_else(|broken| broken.into_inner());
        if paper.is_some() {
            return Err("I am still making another PDF.".into());
        }
        *paper = Some(Paper { content, ready: Some(ready) });
    }
    let (handle, path) = (handle.clone(), path.to_path_buf());
    let result = tauri::async_runtime::spawn_blocking(move || {
        let mut page = WebviewWindowBuilder::new(&handle, "paper", WebviewUrl::App("paper.html".into())).visible(false).skip_taskbar(true);
        if let Some(folder) = crate::window_data_folder() {
            page = page.data_directory(folder);
        }
        let page = page.build().map_err(|_| FAILED)?;
        let print = || {
            is_ready.recv_timeout(Duration::from_secs(15)).map_err(|_| FAILED)?;
            let (done, is_done) = mpsc::channel();
            let file = HSTRING::from(path.as_os_str());
            page.with_webview(move |view| {
                let late = done.clone();
                let start = || unsafe {
                    let core: ICoreWebView2_7 = view.controller().CoreWebView2()?.cast()?;
                    let handler = PrintToPdfCompletedHandler::create(Box::new(move |result, saved| {
                        let _ = late.send(result.is_ok() && saved);
                        Ok(())
                    }));
                    core.PrintToPdf(&file, None, &handler)
                };
                if start().is_err() {
                    let _ = done.send(false);
                }
            }).map_err(|_| FAILED)?;
            is_done.recv_timeout(Duration::from_secs(30)).ok().filter(|saved| *saved).map(|_| ()).ok_or(FAILED)
        };
        let result = print();
        let _ = page.destroy();
        result
    }).await.unwrap_or(Err(FAILED));
    *app.paper.lock().unwrap_or_else(|broken| broken.into_inner()) = None;
    result.map_err(String::from)
}

pub fn from_base64(text: &str) -> Option<Vec<u8>> {
    let mut data = Vec::with_capacity(text.len() / 4 * 3);
    let (mut bits, mut count) = (0u32, 0);
    for c in text.bytes().filter(|c| *c != b'=') {
        let value = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            _ => return None,
        };
        bits = bits << 6 | u32::from(value);
        count += 6;
        if count >= 8 {
            count -= 8;
            data.push((bits >> count) as u8);
        }
    }
    Some(data)
}

#[cfg(test)]
mod tests {
    #[test]
    fn reads_base64() {
        assert_eq!(super::from_base64("VWx0cm9u").unwrap(), b"Ultron");
        assert_eq!(super::from_base64("VWx0cm8=").unwrap(), b"Ultro");
        assert!(super::from_base64("a b").is_none());
    }
}
