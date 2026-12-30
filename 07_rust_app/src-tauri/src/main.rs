//! Ultron's desktop app. The window (ui/) shows things; this Rust side talks to
//! the local programs and guards access to files.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod files;
mod mini;
mod guard;
mod keys;
mod history;
mod meters;
mod paper;
mod pc;
mod words;
mod through;

use files::{Item, Kind, Permissions};
use guard::{Guard, Step, Who};
use history::History;
use meters::Meters;
use pc::Action;
use reqwest::{Client, RequestBuilder};
use serde::Serialize;
use serde_json::{Value, json};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, MutexGuard};
use std::time::Duration;
use tauri::ipc::{Channel, InvokeBody, InvokeResponseBody, Request, Response};
use tauri::{AppHandle, Emitter, Manager, State, UserAttentionType, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_dialog::DialogExt;
use words::Wish;

const SERVICE: &str = "http://127.0.0.1:8765";
const N8N: &str = "http://127.0.0.1:5678";
const OLLAMA: &str = "http://127.0.0.1:11434";

struct App {
    http: Client,
    permissions: Mutex<Permissions>,
    history: History,
    speech: AtomicU64, // number of the answer being spoken, 0 for none
    guard: Mutex<Guard>,
    made: Mutex<Vec<PathBuf>>, // files that Ultron wrote since it started
    paper: Mutex<Option<paper::Paper>>, // the document that the hidden page has to show
    meters: Mutex<Meters>,
}

type Answer<T> = Result<T, String>;

fn lock(app: &App) -> MutexGuard<'_, Permissions> {
    app.permissions.lock().unwrap_or_else(|broken| broken.into_inner())
}

fn guard(app: &App) -> MutexGuard<'_, Guard> {
    app.guard.lock().unwrap_or_else(|broken| broken.into_inner())
}

/// Send a request and turn every failure into a sentence for the user.
async fn send(request: RequestBuilder, who: &str, seconds: u64) -> Answer<reqwest::Response> {
    let reply = request.timeout(Duration::from_secs(seconds)).send().await.map_err(|e| {
        if e.is_timeout() {
            format!("{who} took too long to reply. Please try again.")
        } else {
            format!("{who} is not running. Start Ultron with start_ultron.cmd.")
        }
    })?;
    if reply.status().is_success() {
        return Ok(reply);
    }
    let status = reply.status();
    let body: Value = reply.json().await.unwrap_or_default();
    Err(body["detail"].as_str().or(body["error"].as_str()).map_or_else(
        || format!("{who} reported a problem (error {}).", status.as_u16()),
        String::from,
    ))
}

async fn read_json(reply: reqwest::Response, who: &str) -> Answer<Value> {
    reply.json().await.map_err(|_| format!("{who} sent a reply I cannot read."))
}

#[derive(Serialize)]
struct Status {
    service: bool,
    brain: bool,
    backup: bool,
    problems: Value,
}

/// n8n answers before its workflow is loaded. Once loaded, it says that this address
/// wants a POST request. Asking this way does not run the workflow.
async fn brain_ready(http: &Client) -> bool {
    let get = http.get(format!("{N8N}/webhook/ultron")).timeout(Duration::from_secs(3));
    match get.send().await {
        Ok(reply) => reply.text().await.is_ok_and(|text| text.contains("POST request")),
        Err(_) => false,
    }
}

#[tauri::command]
async fn status(app: State<'_, App>) -> Answer<Status> {
    let check = async |url: String| {
        let reply = app.http.get(url).timeout(Duration::from_secs(3)).send().await;
        reply.is_ok_and(|r| r.status().is_success())
    };
    let health = app.http.get(format!("{SERVICE}/health")).timeout(Duration::from_secs(3)).send().await;
    let health: Option<Value> = match health {
        Ok(reply) => reply.json().await.ok(),
        Err(_) => None,
    };
    Ok(Status {
        service: health.is_some(),
        problems: health.map_or(json!([]), |h| h["problems"].clone()),
        brain: brain_ready(&app.http).await,
        backup: check(format!("{OLLAMA}/api/version")).await,
    })
}

/// A tenth of a second of sound arrives as raw bytes. The service replies with an event.
#[tauri::command]
async fn hear(app: State<'_, App>, request: Request<'_>) -> Answer<Value> {
    let InvokeBody::Raw(sound) = request.body() else {
        return Err("The sound is missing.".into());
    };
    let header = |name: &str| request.headers().get(name).and_then(|v| v.to_str().ok()).unwrap_or("");
    let post = app
        .http
        .post(format!("{SERVICE}/listen"))
        .query(&[("mode", header("mode")), ("take", header("take"))])
        .body(sound.clone());
    let reply = read_json(send(post, "The voice service", 20).await?, "The voice service").await?;
    Ok(reply["event"].clone())
}

/// What the user said until now, while they are still speaking.
#[tauri::command]
async fn words(app: State<'_, App>, how: String, speaking: String) -> Answer<Value> {
    let post = app.http.post(format!("{SERVICE}/listen/words")).json(&json!({ "how": how, "speaking": speaking }));
    let reply = read_json(send(post, "The voice service", 15).await?, "The voice service").await?;
    Ok(reply["text"].clone())
}

/// The question is complete: get it as text.
#[tauri::command]
async fn heard(app: State<'_, App>, how: String, speaking: String) -> Answer<Value> {
    let body = json!({ "how": how, "speaking": speaking });
    let post = app.http.post(format!("{SERVICE}/listen/finish")).json(&body);
    read_json(send(post, "The voice service", 60).await?, "The voice service").await
}

#[tauri::command]
async fn ask(
    app: State<'_, App>,
    message: String,
    session: String,
    mode: String,
    image_id: Option<String>,
    file: Option<Value>,
    earlier: Value,
    last: String,
    skills: Value,
) -> Answer<Value> {
    let body = json!({
        "message": message, "session_id": session, "mode": mode,
        "image_id": image_id.unwrap_or_default(), "file": file.unwrap_or_else(|| json!({})),
        "earlier": earlier, "last": last, "skills": skills,
    });
    let post = app.http.post(format!("{N8N}/webhook/ultron")).json(&body);
    read_json(send(post, "The brain (n8n)", 120).await?, "The brain (n8n)").await
}

/// Save a note about this conversation for a person. Nothing is sent to anyone.
#[tauri::command]
async fn save_note(app: State<'_, App>, reason: String, exchanges: Value) -> Answer<Value> {
    let body = json!({ "reason": reason, "exchanges": exchanges });
    let post = app.http.post(format!("{SERVICE}/handoff")).json(&body);
    read_json(send(post, "The note writer", 90).await?, "The note writer").await
}

/// Speak an answer. Sound goes to the window piece by piece, while it is still being made.
#[tauri::command]
async fn speak(
    app: State<'_, App>,
    id: u64,
    text: String,
    sound: Channel<InvokeResponseBody>,
) -> Answer<()> {
    app.speech.store(id, Ordering::Relaxed);
    let post = app.http.post(format!("{SERVICE}/speech/stream")).json(&json!({ "text": text }));
    let mut reply = send(post, "The voice service", 300).await?;
    while let Some(piece) = reply.chunk().await.map_err(|_| "The voice stopped early.")? {
        if app.speech.load(Ordering::Relaxed) != id {
            break; // stopped by the user; dropping the reply also stops the voice service
        }
        sound.send(InvokeResponseBody::Raw(piece.to_vec())).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn hush(app: State<'_, App>, id: u64) {
    // Only stop this answer, never a newer one.
    let _ = app.speech.compare_exchange(id, 0, Ordering::Relaxed, Ordering::Relaxed);
}

/// Open the Windows picker. Choosing something does not allow reading it yet.
#[tauri::command]
async fn choose(handle: AppHandle, app: State<'_, App>, kind: String) -> Answer<Option<Item>> {
    let folder = kind == "folder";
    let path = pick_path(&handle, &kind).await;
    path.map(|p| lock(&app).pick(&p, folder)).transpose()
}

async fn pick_path(handle: &AppHandle, kind: &str) -> Option<PathBuf> {
    // Automatic tests cannot click a Windows dialog. Release builds do not contain this.
    #[cfg(debug_assertions)]
    if let Ok(path) = std::env::var(format!("ULTRON_TEST_{}", kind.to_uppercase())) {
        return Some(path.into());
    }
    let mut dialog = handle.dialog().file();
    if let Some(window) = handle.get_webview_window("main") {
        dialog = dialog.set_parent(&window);
    }
    if kind == "image" {
        dialog = dialog.add_filter("Images", &["png", "jpg", "jpeg"]);
    }
    let folder = kind == "folder";
    let chosen = tauri::async_runtime::spawn_blocking(move || {
        if folder { dialog.blocking_pick_folder() } else { dialog.blocking_pick_file() }
    });
    chosen.await.ok().flatten()?.into_path().ok()
}

#[tauri::command]
fn decide(app: State<'_, App>, id: u64, decision: String) -> Answer<()> {
    lock(&app).decide(id, &decision)
}

/// Read an allowed file and prepare it for the brain.
#[tauri::command]
async fn read_item(app: State<'_, App>, id: u64) -> Answer<Value> {
    let (name, kind, data) = lock(&app).read(id)?;
    let post = if kind == Kind::Image {
        app.http.post(format!("{SERVICE}/images"))
    } else {
        app.http.post(format!("{SERVICE}/files/text")).query(&[("name", &name)])
    };
    let mut reply = read_json(send(post.body(data), "The file reader", 30).await?, "The file reader").await?;
    reply["name"] = json!(name);
    Ok(reply)
}

#[tauri::command]
async fn image(app: State<'_, App>, image_id: String) -> Answer<Response> {
    if !image_id.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("The image id is not valid.".into());
    }
    let reply = send(app.http.get(format!("{SERVICE}/images/{image_id}")), "The file reader", 10).await?;
    let data = reply.bytes().await.map_err(|_| "The image could not be shown.")?;
    Ok(Response::new(data.to_vec()))
}

#[tauri::command]
fn find(app: State<'_, App>, name: String) -> Vec<Item> {
    lock(&app).find(&name)
}

#[tauri::command]
fn permissions(app: State<'_, App>) -> Vec<String> {
    lock(&app).list()
}

#[tauri::command]
fn revoke(app: State<'_, App>, path: String) {
    lock(&app).revoke(&path)
}

#[tauri::command]
fn save_chat(app: State<'_, App>, id: String, chat: Value) -> Answer<()> {
    app.history.save(&id, chat)
}

#[tauri::command]
fn list_chats(app: State<'_, App>) -> Vec<Value> {
    app.history.list()
}

#[tauri::command]
fn open_chat(app: State<'_, App>, id: String) -> Answer<Value> {
    app.history.open(&id)
}

#[tauri::command]
fn delete_chat(app: State<'_, App>, id: String) -> Answer<()> {
    app.history.delete(&id)
}

/* ---------- Doing things on this PC ---------- */

/// Prepare the actions on a thread that Windows accepts, then let the guard number them.
async fn prepare(app: &App, wishes: Vec<Wish>, who: Who) -> Answer<Option<Vec<Step>>> {
    let work = move || pc::on_shell_thread(move || wishes.iter().map(Action::from).collect::<Option<Vec<Action>>>());
    let actions = tauri::async_runtime::spawn_blocking(work).await.ok().flatten().flatten();
    let Some(actions) = actions else { return Ok(None) };
    let mut guard = guard(app);
    actions.into_iter().map(|action| guard.plan(action, who)).collect::<Answer<Vec<Step>>>().map(Some)
}

/// A plain command or a question about the day plan needs no AI. Null means: ask the brain.
#[tauri::command]
async fn quick(handle: AppHandle, app: State<'_, App>, message: String, talk: String) -> Answer<Value> {
    match words::read(&message).as_deref() {
        Some([Wish::Stop]) => {
            stop_all(&handle);
            return Ok(json!({ "answer": "Stopped. I will do nothing on this PC until you say resume." }));
        }
        Some([Wish::Resume]) if guard(&app).stopped => {
            guard(&app).resume();
            let _ = handle.emit("resumed", ());
            return Ok(json!({ "answer": "I am ready to act again." }));
        }
        Some([Wish::Report]) => return Ok(json!({ "answer": meters::report(&read_meters(&app)) })),
        Some(wishes) => match prepare(&app, wishes.to_vec(), Who::You).await {
            Ok(Some(steps)) => return Ok(json!({ "steps": steps })),
            Ok(None) => {} // it does not know that name, so the brain may
            Err(why) => return Ok(json!({ "answer": why })),
        },
        None => {}
    }
    let post = app.http.post(format!("{SERVICE}/plan/quick")).json(&json!({ "message": message }));
    match send(post, "The day plan", 5).await {
        Ok(reply) => {
            let quick = read_json(reply, "The day plan").await?;
            let wish = &quick["document"];
            let (Some(kind), Some(request)) = (wish["kind"].as_str(), wish["request"].as_str()) else { return Ok(quick) };
            let keep = wish["keep"] == true;
            let action = Action::Document {
                kind: kind.into(),
                request: request.into(),
                web: wish["web"] == true,
                talk: if keep { talk } else { String::new() },
            };
            Ok(match guard(&app).plan(action, Who::You) {
                Ok(step) => json!({ "steps": [step] }),
                Err(why) => json!({ "answer": why }),
            })
        }
        Err(_) => Ok(Value::Null),
    }
}

/// The language model suggested an action. This only prepares the question to the user.
#[tauri::command]
async fn suggest(app: State<'_, App>, action: String, target: String, talk: String) -> Answer<Step> {
    let kind = match action.as_str() {
        "create_pdf" => Some("pdf"),
        "create_word" => Some("docx"),
        "create_text" => Some("txt"),
        _ => None,
    };
    if let Some(kind) = kind {
        let request = target.chars().take(1400).collect();
        return guard(&app).plan(Action::Document { kind: kind.into(), request, web: false, talk }, Who::Model);
    }
    let wish = words::suggested(&action, &target).ok_or("I cannot do that on this PC.")?;
    let steps = prepare(&app, vec![wish], Who::Model).await?;
    steps.and_then(|mut s| s.pop()).ok_or_else(|| format!("I could not find {target} on this PC."))
}

/// The user pressed a link in a source card.
#[tauri::command]
async fn open_link(handle: AppHandle, app: State<'_, App>, name: String, url: String) -> Answer<Value> {
    let url = pc::address(&url).ok_or("That is not a web address.")?;
    let step = guard(&app).plan(Action::Site { name, url }, Who::You)?;
    act(handle, app, step.id, true).await
}

#[tauri::command]
async fn act(handle: AppHandle, app: State<'_, App>, id: u64, allowed: bool) -> Answer<Value> {
    let (action, who) = guard(&app).take(id, allowed)?;
    let title = action.title();
    if let Action::Document { kind, request, web, talk } = action {
        let result = make_document(&handle, &app, &kind, json!({ "kind": kind, "request": request, "web": web, "talk": talk })).await;
        guard(&app).finish(&title, who, &result.as_ref().map(|_| String::new()).map_err(String::clone));
        let path = result?;
        let name = files::file_name(&path);
        let mut made = app.made.lock().unwrap_or_else(|broken| broken.into_inner());
        made.push(path);
        return Ok(json!({ "said": format!("I saved {name} on your desktop."), "file": made.len() - 1 }));
    }
    let work = move || pc::on_shell_thread(move || action.run());
    let result = tauri::async_runtime::spawn_blocking(work).await.ok().flatten();
    let result = result.unwrap_or_else(|| Err("Something went wrong while I did that.".into()));
    guard(&app).finish(&title, who, &result);
    result.map(|said| json!({ "said": said }))
}

/// Get the text from the service and save it as a new file. It never replaces a file.
async fn make_document(handle: &AppHandle, app: &App, kind: &str, wish: Value) -> Answer<PathBuf> {
    let post = app.http.post(format!("{SERVICE}/documents/write")).json(&wish);
    let made = read_json(send(post, "The writer", 150).await?, "The writer").await?;
    if guard(app).stopped {
        return Err(guard::STOPPED.into());
    }
    let folder = pc::desktop().ok_or("I cannot find your desktop folder.")?;
    let path = pc::free_name(&folder, made["title"].as_str().unwrap_or_default(), kind);
    if kind == "pdf" {
        paper::print(handle, app, &path, made).await?;
    } else {
        let data = made["data"].as_str().and_then(paper::from_base64).ok_or("The writer sent a file I cannot read.")?;
        let mut file = std::fs::File::create_new(&path).map_err(|_| "Windows did not let me save on your desktop.")?;
        std::io::Write::write_all(&mut file, &data).map_err(|_| "The disk may be full, so the file is not complete.")?;
    }
    Ok(path)
}

/// The user pressed Open or Show in folder. The window only knows the number of the file.
#[tauri::command]
async fn show_made(app: State<'_, App>, file: usize, folder: bool) -> Answer<()> {
    let path = app.made.lock().unwrap_or_else(|broken| broken.into_inner()).get(file).cloned();
    let path = path.ok_or("I do not know that file any more.")?;
    let work = move || pc::on_shell_thread(move || pc::show_file(&path, folder));
    tauri::async_runtime::spawn_blocking(work).await.ok().flatten().ok_or("Windows could not open that.")?
}

/// The hidden page asks what it has to show.
#[tauri::command]
fn paper_content(app: State<'_, App>) -> Value {
    app.paper.lock().unwrap_or_else(|broken| broken.into_inner()).as_ref().map_or(Value::Null, |p| p.content.clone())
}

#[tauri::command]
fn paper_ready(app: State<'_, App>) {
    if let Some(ready) = app.paper.lock().unwrap_or_else(|broken| broken.into_inner()).as_mut().and_then(|p| p.ready.take()) {
        let _ = ready.send(());
    }
}

/* ---------- New abilities ---------- */

#[tauri::command]
async fn skills(app: State<'_, App>) -> Answer<Value> {
    read_json(send(app.http.get(format!("{SERVICE}/skills")), "The workshop", 5).await?, "The workshop").await
}

/// Write and test a new ability. Nothing is installed before the user allows it.
#[tauri::command]
async fn build_skill(app: State<'_, App>, wish: String) -> Answer<Value> {
    if guard(&app).stopped {
        return Err(guard::STOPPED.into());
    }
    let post = app.http.post(format!("{SERVICE}/skills/build")).json(&json!({ "wish": wish }));
    read_json(send(post, "The workshop", 200).await?, "The workshop").await
}

#[tauri::command]
async fn install_skill(app: State<'_, App>, draft: String, name: String, allowed: bool) -> Answer<()> {
    let title = format!("Learn the ability {name}");
    if !allowed {
        return guard(&app).record(&title, Who::Model, "denied");
    }
    let clean: String = draft.chars().filter(char::is_ascii_hexdigit).collect();
    let result = send(app.http.post(format!("{SERVICE}/skills/install/{clean}")), "The workshop", 5).await;
    guard(&app).record(&title, Who::Model, if result.is_ok() { "done" } else { "failed" })?;
    result.map(|_| ())
}

#[tauri::command]
async fn remove_skill(app: State<'_, App>, name: String) -> Answer<()> {
    let clean: String = name.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '_').collect();
    send(app.http.delete(format!("{SERVICE}/skills/{clean}")), "The workshop", 5).await?;
    guard(&app).record(&format!("Remove the ability {clean}"), Who::You, "done")
}

#[tauri::command]
fn list_actions(app: State<'_, App>) -> Value {
    let guard = guard(&app);
    json!({ "stopped": guard.stopped, "rows": guard.list() })
}

fn read_meters(app: &App) -> meters::Reading {
    app.meters.lock().unwrap_or_else(|broken| broken.into_inner()).read()
}

#[tauri::command(async)]
fn read_pc(app: State<'_, App>) -> meters::Reading {
    read_meters(&app)
}

fn stop_all(handle: &AppHandle) {
    let app = handle.state::<App>();
    guard(&app).stop();
    app.speech.store(0, Ordering::Relaxed);
    let _ = handle.emit("stopped", ());
}

#[tauri::command]
fn emergency_stop(handle: AppHandle) {
    stop_all(&handle);
}

/* ---------- Day plan and web pages ---------- */

#[tauri::command]
async fn plan(app: State<'_, App>) -> Answer<Value> {
    read_json(send(app.http.get(format!("{SERVICE}/plan")), "The day plan", 5).await?, "The day plan").await
}

#[tauri::command]
async fn change_task(app: State<'_, App>, id: u64, change: String) -> Answer<Value> {
    let post = app.http.post(format!("{SERVICE}/plan/{id}")).json(&json!({ "change": change }));
    read_json(send(post, "The day plan", 5).await?, "The day plan").await
}

/// Look for reminders here and not in the window, because a hidden window is slowed down.
fn watch_reminders(handle: AppHandle) {
    std::thread::spawn(move || {
        loop {
            std::thread::sleep(Duration::from_secs(5));
            let app = handle.state::<App>();
            let get = app.http.get(format!("{SERVICE}/plan/due")).timeout(Duration::from_secs(20));
            let due: Option<Value> = tauri::async_runtime::block_on(async { get.send().await.ok()?.json().await.ok() });
            if let Some(due) = due.filter(|d| d.as_array().is_some_and(|d| !d.is_empty())) {
                if let Some(window) = handle.get_webview_window("main") {
                    let _ = window.request_user_attention(Some(UserAttentionType::Informational));
                }
                let _ = handle.emit("reminders", due);
            }
        }
    });
}

/// The main picture of a page that was used as a source. Returns an image id, or null.
#[tauri::command]
async fn page_picture(app: State<'_, App>, url: String) -> Answer<Value> {
    let get = app.http.get(format!("{SERVICE}/web/picture")).query(&[("url", &url)]);
    read_json(send(get, "The page", 20).await?, "The page").await
}

/// Make the window the mini orb, or open it again.
#[tauri::command]
async fn mini_orb(handle: AppHandle, on: bool) -> Answer<()> {
    let work = move || mini::set(&handle, on);
    tauri::async_runtime::spawn_blocking(work).await.ok().and_then(Result::ok).ok_or("Windows could not change the window.")?;
    Ok(())
}

/// The Close button: end the app, not the mini orb, and all programs that it needed. Only the
/// "Hey Ultron" listener stays, so that Ultron can be opened again by voice.
#[tauri::command]
fn quit(handle: AppHandle) {
    run_hidden("stop_ultron.cmd", &[]);
    handle.exit(0);
}

/// Run one of the .cmd files of the project folder, without a window.
fn run_hidden(file: &str, words: &[&str]) {
    use std::os::windows::process::CommandExt;
    const NO_WINDOW: u32 = 0x0800_0000;
    if let Some(project) = window_data_folder().and_then(|folder| Some(folder.parent()?.parent()?.to_path_buf())) {
        let _ = std::process::Command::new("cmd").arg("/c").arg(project.join(file)).args(words).creation_flags(NO_WINDOW).spawn();
    }
}

/// Where the window takes clicks. Without parts, everywhere.
#[tauri::command]
fn click_parts(parts: Option<Vec<[f64; 4]>>) {
    through::set(parts);
}

/// The 3D head that Ultron shows while he talks: the first .glb file in the storage folder. It stays on this PC.
#[tauri::command]
async fn face() -> Answer<Response> {
    let window = window_data_folder().ok_or("The project folder was not found.")?;
    let storage = window.parent().ok_or("The storage folder was not found.")?;
    let mut models: Vec<PathBuf> = std::fs::read_dir(storage).map_err(|_| "The storage folder was not found.")?
        .flatten().map(|file| file.path()).filter(|path| path.extension().is_some_and(|end| end == "glb")).collect();
    models.sort();
    let model = models.first().ok_or("There is no 3D head.")?;
    Ok(Response::new(std::fs::read(model).map_err(|_| "The 3D head could not be read.")?))
}

/// A picture card with verified facts for this question, or an empty object.
#[tauri::command]
async fn visual(app: State<'_, App>, question: String) -> Answer<Value> {
    let get = app.http.get(format!("{SERVICE}/visual")).query(&[("question", &question)]);
    read_json(send(get, "The picture service", 20).await?, "The picture service").await
}

#[tauri::command]
async fn visual_picture(app: State<'_, App>, url: String) -> Answer<Value> {
    let get = app.http.get(format!("{SERVICE}/visual/picture")).query(&[("url", &url)]);
    read_json(send(get, "The picture service", 20).await?, "The picture service").await
}

#[tauri::command]
async fn visual_map(app: State<'_, App>, lat: f64, lon: f64, zoom: u8) -> Answer<Response> {
    let get = app.http.get(format!("{SERVICE}/visual/map")).query(&[("lat", lat), ("lon", lon), ("zoom", zoom.into())]);
    let reply = send(get, "The map", 20).await?;
    let picture = reply.bytes().await.map_err(|_| "The map stopped loading.")?;
    Ok(Response::new(picture.to_vec()))
}

/// Advanced reasoning: switch it, or without `on` only ask what really answered last.
#[tauri::command]
async fn reasoning(app: State<'_, App>, on: Option<bool>) -> Answer<Value> {
    let address = format!("{SERVICE}/reasoning");
    let request = match on {
        Some(on) => app.http.post(address).json(&json!({ "on": on })),
        None => app.http.get(address),
    };
    read_json(send(request, "The brain", 5).await?, "The brain").await
}

/// Next to the window's data: storage/history and storage/actions.jsonl.
fn beside_window(name: &str) -> PathBuf {
    let window = window_data_folder().unwrap_or_else(|| "window".into());
    window.with_file_name(name)
}

/// Keep the window's own data in the project folder on D:, not in AppData on C:.
fn window_data_folder() -> Option<PathBuf> {
    #[cfg(debug_assertions)]
    if let Ok(path) = std::env::var("ULTRON_TEST_DATA") {
        return Some(path.into());
    }
    let program = std::env::current_exe().ok()?;
    let project = program.ancestors().find(|folder| folder.join("start_ultron.cmd").exists())?;
    Some(project.join("storage").join("window"))
}

fn main() {
    let http = Client::builder().no_proxy().build().expect("the HTTP client could not start");
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|handle, _, _| {
            let handle = handle.clone();
            std::thread::spawn(move || mini::set(&handle, false));
        }))
        // Minimizing or closing in any way, also from the taskbar, gives the mini orb.
        .on_window_event(|window, event| {
            let closing = match event {
                WindowEvent::CloseRequested { api, .. } if !mini::may_end() => { api.prevent_close(); true }
                _ => false,
            };
            if closing || (matches!(event, WindowEvent::Resized(_)) && window.is_minimized().unwrap_or(false)) {
                let handle = window.app_handle().clone();
                std::thread::spawn(move || mini::set(&handle, true));
            }
        })
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            // Opened by a double-click: start the service, n8n, the local model and Discord too.
            if !cfg!(debug_assertions) && std::env::var_os("ULTRON_PROGRAMS").is_none() {
                run_hidden("start_ultron.cmd", &["hidden"]);
            }
            let config = &app.config().app.windows[0];
            let mut window = WebviewWindowBuilder::from_config(app.handle(), config)?;
            if let Some(folder) = window_data_folder() {
                window = window.data_directory(folder);
            }
            window.build()?;
            keys::watch(app.handle().clone());
            watch_reminders(app.handle().clone());
            through::watch(app.handle().clone());
            Ok(())
        })
        .manage(App { http, permissions: Mutex::default(), history: History::new(beside_window("history")), speech: AtomicU64::new(0),
            guard: Mutex::new(Guard::new(beside_window("actions.jsonl"))), meters: Mutex::default(), made: Mutex::default(), paper: Mutex::default() })
        .invoke_handler(tauri::generate_handler![
            status, hear, heard, ask, save_note, speak, hush, choose, decide, read_item, image, find,
            permissions, revoke, save_chat, list_chats, open_chat, delete_chat, quick, suggest, open_link, act,
            list_actions, read_pc, emergency_stop, plan, change_task, page_picture,
            face, visual, visual_picture, visual_map, reasoning,
            mini_orb, quit, click_parts, keys::taken_keys, words, show_made, paper_content, paper_ready, skills, build_skill, install_skill, remove_skill
        ])
        .run(tauri::generate_context!())
        .expect("Ultron could not start");
}
