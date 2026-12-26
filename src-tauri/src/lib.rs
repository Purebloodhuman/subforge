use serde::Serialize;
use std::net::TcpListener;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use tauri::{Manager, RunEvent, State};
use uuid::Uuid;

#[cfg(windows)]
use std::os::windows::io::AsRawHandle;
#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[derive(Clone, Serialize)]
struct BackendConfig {
    base_url: String,
    token: Option<String>,
}

struct BackendState {
    config: BackendConfig,
    child: Mutex<Option<Child>>,
    #[cfg(windows)]
    _job_handle: Mutex<Option<isize>>,
}

fn find_free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(8765)
}

#[cfg(windows)]
fn attach_kill_on_close_job(child: &Child) -> Option<isize> {
    use windows_sys::Win32::Foundation::CloseHandle;
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    unsafe {
        let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if job.is_null() {
            return None;
        }
        let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let ok = SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            &info as *const _ as *const _,
            std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        );
        if ok == 0 {
            CloseHandle(job);
            return None;
        }
        let proc_handle = child.as_raw_handle() as _;
        if AssignProcessToJobObject(job, proc_handle) == 0 {
            CloseHandle(job);
            return None;
        }
        Some(job as isize)
    }
}

fn locate_packaged_backend(app: &tauri::AppHandle) -> Option<PathBuf> {
    if let Ok(res_dir) = app.path().resource_dir() {
        for candidate in [
            res_dir.join("resources").join("backend").join("subforge-engine.exe"),
            res_dir.join("backend").join("subforge-engine.exe"),
        ] {
            if candidate.exists() {
                return Some(candidate);
            }
        }
    }
    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(dir) = exe_path.parent() {
            for candidate in [
                dir.join("resources").join("backend").join("subforge-engine.exe"),
                dir.join("backend").join("subforge-engine.exe"),
            ] {
                if candidate.exists() {
                    return Some(candidate);
                }
            }
        }
    }
    None
}

fn spawn_backend(app: &tauri::AppHandle) -> (BackendConfig, Option<Child>, Option<isize>) {
    // Allow external backend during dev when SUBFORGE_DEV_EXTERNAL=1
    if std::env::var("SUBFORGE_DEV_EXTERNAL").ok().as_deref() == Some("1") {
        let port = std::env::var("SUBFORGE_PORT").unwrap_or_else(|_| "8765".to_string());
        return (
            BackendConfig {
                base_url: format!("http://127.0.0.1:{}", port),
                token: None,
            },
            None,
            None,
        );
    }

    let port = find_free_port();
    let token = Uuid::new_v4().to_string();
    let base_url = format!("http://127.0.0.1:{}", port);

    let mut cmd = if let Some(packaged) = locate_packaged_backend(app) {
        let mut c = Command::new(&packaged);
        c.args(["--host", "127.0.0.1", "--port", &port.to_string()]);
        c
    } else {
        // Dev fallback: spawn backend/.venv/Scripts/python.exe backend/run_server.py
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("."));
        let py = root.join("backend").join(".venv").join("Scripts").join("python.exe");
        let script = root.join("backend").join("run_server.py");
        let mut c = Command::new(if py.exists() {
            py
        } else {
            PathBuf::from("python")
        });
        c.current_dir(root.join("backend"))
            .arg(script)
            .args(["--host", "127.0.0.1", "--port", &port.to_string()]);
        c
    };

    cmd.env("SUBFORGE_AUTH_TOKEN", &token)
        .env("PYTHONIOENCODING", "utf-8")
        .stdout(Stdio::null())
        .stderr(Stdio::null());

    #[cfg(windows)]
    {
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    match cmd.spawn() {
        Ok(child) => {
            #[cfg(windows)]
            let job = attach_kill_on_close_job(&child);
            #[cfg(not(windows))]
            let job: Option<isize> = None;

            (
                BackendConfig {
                    base_url,
                    token: Some(token),
                },
                Some(child),
                job,
            )
        }
        Err(err) => {
            eprintln!("Failed to spawn SubForge backend sidecar: {err}");
            (
                BackendConfig {
                    base_url: "http://127.0.0.1:8765".to_string(),
                    token: None,
                },
                None,
                None,
            )
        }
    }
}

#[tauri::command]
fn get_backend_config(state: State<'_, BackendState>) -> BackendConfig {
    state.config.clone()
}

#[tauri::command]
fn reveal_in_explorer(path: String) -> Result<(), String> {
    #[cfg(windows)]
    {
        let normalized = path.replace('/', "\\");
        Command::new("explorer")
            .raw_arg(format!("/select,\"{}\"", normalized))
            .spawn()
            .map_err(|e| e.to_string())?;
    }
    #[cfg(not(windows))]
    {
        let _ = path;
    }
    Ok(())
}

pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let (config, child, job_handle) = spawn_backend(app.handle());
            app.manage(BackendState {
                config,
                child: Mutex::new(child),
                #[cfg(windows)]
                _job_handle: Mutex::new(job_handle),
            });
            #[cfg(not(windows))]
            let _ = job_handle;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_backend_config,
            reveal_in_explorer
        ])
        .build(tauri::generate_context!())
        .expect("error while building SubForge Tauri application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<BackendState>() {
                if let Ok(mut guard) = state.child.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        }
    });
}
