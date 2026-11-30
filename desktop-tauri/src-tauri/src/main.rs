#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

// Relay — shell Tauri v2 + sidecar Python.
//
// O Tauri só orquestra janela, instância única e o ciclo de vida do sidecar.
// A UI React e a API continuam no `relay-server` (FastAPI + SQLite), na mesma
// origem local. O Electron segue como fallback até a paridade de tray/hotkey.

use std::fs::{self, OpenOptions};
use std::io;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

const PORT: u16 = 9777;
const BASE: &str = "http://127.0.0.1:9777";

struct SidecarState(Mutex<Option<Child>>);

struct AppDirs {
    log: PathBuf,
    sidecar_bin: Option<PathBuf>,
    python: Option<PathBuf>,
    repo: PathBuf,
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            show_main_window(app);
            let route = parse_route_from(&args);
            if !route.is_empty() {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.eval(&format!("window.location.href = \"{BASE}{route}\";"));
                }
            }
        }))
        .setup(|app| {
            let dirs = AppDirs::resolve(app)?;
            let child = start_sidecar(&dirs)?;
            app.manage(SidecarState(Mutex::new(child)));

            let route = parse_route();
            let url = format!("{BASE}{route}");
            let parsed = url
                .parse()
                .map_err(|error| io::Error::new(io::ErrorKind::Other, format!("URL inválida: {error}")))?;

            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::External(parsed))
                .title("Relay")
                .inner_size(1400.0, 900.0)
                .min_inner_size(1000.0, 680.0)
                .background_color(tauri::window::Color(7, 11, 18, 255))
                .build()?;
            window.show()?;

            #[cfg(feature = "tray")]
            {
                let window_close = window.clone();
                window.on_window_event(move |event| {
                    if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                        api.prevent_close();
                        let _ = window_close.hide();
                    }
                });
                if let Err(error) = setup_tray(app.handle()) {
                    eprintln!("tray indisponível ({error}); seguindo sem tray");
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("falha ao construir a janela do Relay")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(state) = app.try_state::<SidecarState>() {
                    if let Some(mut child) = state.0.lock().unwrap().take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        });
}

impl AppDirs {
    fn resolve(app: &tauri::App) -> Result<Self, Box<dyn std::error::Error>> {
        let config = app.path().config_dir()?.join("Relay");
        fs::create_dir_all(&config)?;
        let log = config.join("tauri-sidecar.log");

        let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..")
            .canonicalize()
            .unwrap_or_else(|_| PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(".."));

        let resource = app.path().resource_dir().ok();
        let env_bin = std::env::var("RELAY_SIDECAR")
            .ok()
            .filter(|value| !value.trim().is_empty())
            .map(PathBuf::from);

        let sidecar_bin = env_bin
            .filter(|path| path.exists())
            .or_else(|| {
                resource
                    .as_ref()
                    .map(|dir| dir.join("sidecar/relay-server"))
                    .filter(|path| path.exists())
            })
            .or_else(|| {
                let dev = repo.join("local-client/dist-sidecar/relay-server");
                dev.exists().then_some(dev)
            });

        let python = {
            let venv = repo.join("local-client/.venv/bin/python");
            if venv.exists() {
                Some(venv)
            } else {
                which("python3")
            }
        };

        Ok(Self { log, sidecar_bin, python, repo })
    }
}

fn which(name: &str) -> Option<PathBuf> {
    std::env::var_os("PATH").and_then(|paths| {
        std::env::split_paths(&paths)
            .map(|dir| dir.join(name))
            .find(|path| path.is_file())
    })
}

fn healthy() -> bool {
    ureq::get(&format!("{BASE}/api/health"))
        .timeout(Duration::from_secs(2))
        .call()
        .map(|response| response.status() == 200)
        .unwrap_or(false)
}

fn start_sidecar(dirs: &AppDirs) -> Result<Option<Child>, Box<dyn std::error::Error>> {
    if healthy() {
        eprintln!("sidecar já rodando — reaproveitando");
        return Ok(None);
    }

    let mut command = if let Some(binary) = &dirs.sidecar_bin {
        let mut cmd = Command::new(binary);
        cmd.arg("--port").arg(PORT.to_string());
        cmd
    } else {
        let python = dirs
            .python
            .as_ref()
            .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Python não encontrado para o sidecar"))?;
        let mut cmd = Command::new(python);
        cmd.current_dir(dirs.repo.join("local-client"))
            .arg("-m")
            .arg("relay.webmain")
            .arg("--port")
            .arg(PORT.to_string());
        cmd
    };

    let log = OpenOptions::new().create(true).append(true).open(&dirs.log)?;
    let log_err = log.try_clone()?;
    command.stdout(Stdio::from(log)).stderr(Stdio::from(log_err)).stdin(Stdio::null());

    let mut child = command.spawn()?;
    let deadline = Instant::now() + Duration::from_secs(35);
    while Instant::now() < deadline {
        if healthy() {
            eprintln!("sidecar saudável em {BASE}");
            return Ok(Some(child));
        }
        std::thread::sleep(Duration::from_millis(500));
    }

    let _ = child.kill();
    let _ = child.wait();
    Err(io::Error::new(
        io::ErrorKind::TimedOut,
        format!("sidecar não respondeu em {BASE}/api/health (log: {})", dirs.log.display()),
    )
    .into())
}

fn show_main_window(app: &tauri::AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn parse_route() -> String {
    parse_route_from(&std::env::args().collect::<Vec<_>>())
}

fn parse_route_from(args: &[String]) -> String {
    for arg in args.iter().skip(1) {
        let raw = arg
            .strip_prefix("--route=")
            .or_else(|| arg.strip_prefix("--view="))
            .unwrap_or(arg);
        let raw = raw.strip_prefix("relay://").unwrap_or(raw);
        let raw = raw.trim_start_matches('/');
        if raw.is_empty() {
            continue;
        }
        let route = format!("/{raw}");
        if route
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '/' || c == '-')
        {
            return route;
        }
    }
    String::new()
}

#[cfg(feature = "tray")]
fn setup_tray(app: &tauri::AppHandle) -> tauri::Result<()> {
    use tauri::menu::{Menu, MenuItem};
    use tauri::tray::TrayIconBuilder;

    let show = MenuItem::with_id(app, "show", "Abrir Relay", true, None::<&str>)?;
    let reload = MenuItem::with_id(app, "reload", "Recarregar janela", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Sair", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&show, &reload, &quit])?;

    let mut builder = TrayIconBuilder::with_id("relay-tray")
        .tooltip("Relay")
        .menu(&menu);
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder
        .on_menu_event(|app, event| match event.id.as_ref() {
            "show" => show_main_window(app),
            "reload" => {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.eval("location.reload()");
                }
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .build(app)?;
    Ok(())
}
