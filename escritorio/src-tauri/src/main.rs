#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod runner;
use runner::EngineCommand;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{fs, path::PathBuf, sync::Mutex, time::Duration};
use tauri::{path::BaseDirectory, Manager, State};

#[derive(Clone, Deserialize, Serialize)]
struct Preferences {
    root: PathBuf,
    python: PathBuf,
}
struct Runtime {
    spec: Mutex<EngineCommand>,
    settings_file: PathBuf,
}

#[tauri::command]
async fn engine_request(request: Value, runtime: State<'_, Runtime>) -> Result<Value, String> {
    let spec = runtime.spec.lock().map_err(|e| e.to_string())?.clone();
    tauri::async_runtime::spawn_blocking(move || {
        runner::execute(&spec, &request, Duration::from_secs(180))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn configure_engine(
    root: String,
    python: String,
    runtime: State<'_, Runtime>,
) -> Result<(), String> {
    let root = PathBuf::from(root);
    let python = PathBuf::from(python);
    if !root.is_absolute() || !root.is_dir() || !python.is_absolute() || !python.is_file() {
        return Err(
            "Indica una carpeta existente y la ruta absoluta al Python de la factoría.".into(),
        );
    }
    let preferences = Preferences {
        root: root.clone(),
        python: python.clone(),
    };
    let bytes = serde_json::to_vec_pretty(&preferences).map_err(|e| e.to_string())?;
    let temporary = runtime.settings_file.with_extension("tmp");
    fs::write(&temporary, bytes).map_err(|e| e.to_string())?;
    #[cfg(windows)]
    if runtime.settings_file.exists() {
        fs::remove_file(&runtime.settings_file).map_err(|e| e.to_string())?;
    }
    fs::rename(temporary, &runtime.settings_file).map_err(|e| e.to_string())?;
    let mut spec = runtime.spec.lock().map_err(|e| e.to_string())?;
    spec.executable = python;
    spec.root = root.clone();
    spec.cwd = root;
    spec.args = vec!["-m".into(), "herramientas.desktop.bridge".into()];
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let app_data = app.path().app_data_dir()?;
            fs::create_dir_all(&app_data)?;
            let source = if cfg!(debug_assertions) {
                PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                    .join("../..")
                    .canonicalize()?
            } else {
                app_data.clone()
            };
            let settings_file = app_data.join("engine.json");
            let preferences = if settings_file.exists() {
                Some(serde_json::from_slice::<Preferences>(&fs::read(
                    &settings_file,
                )?)?)
            } else {
                None
            };
            let root = std::env::var_os("MORGENSTERN_ROOT")
                .map(PathBuf::from)
                .or_else(|| preferences.as_ref().map(|p| p.root.clone()))
                .unwrap_or_else(|| {
                    if cfg!(debug_assertions) {
                        source.clone()
                    } else {
                        app_data.join("workspace")
                    }
                });
            fs::create_dir_all(&root)?;
            let packed = app.path().resolve(
                if cfg!(windows) {
                    "engine/morgenstern-engine.exe"
                } else {
                    "engine/morgenstern-engine"
                },
                BaseDirectory::Resource,
            )?;
            let venv = root.join(if cfg!(windows) {
                ".venv/Scripts/python.exe"
            } else {
                ".venv/bin/python"
            });
            let override_python = std::env::var_os("MORGENSTERN_PYTHON")
                .map(PathBuf::from)
                .or_else(|| preferences.as_ref().map(|p| p.python.clone()));
            let (executable, args) = if packed.is_file() && override_python.is_none() {
                (packed, vec![])
            } else {
                (
                    override_python.unwrap_or_else(|| {
                        if venv.is_file() {
                            venv
                        } else if cfg!(windows) {
                            "python".into()
                        } else {
                            "python3".into()
                        }
                    }),
                    vec!["-m".into(), "herramientas.desktop.bridge".into()],
                )
            };
            let native_name = if cfg!(windows) {
                "morgenstern-native.exe"
            } else {
                "morgenstern-native"
            };
            let native = if cfg!(debug_assertions) {
                source.join("bin").join(native_name)
            } else {
                std::env::current_exe()?
                    .parent()
                    .ok_or("No hay carpeta del ejecutable")?
                    .join(native_name)
            };
            let spec = EngineCommand {
                executable,
                args,
                cwd: if cfg!(debug_assertions) {
                    source
                } else {
                    root.clone()
                },
                root,
                native: native.is_file().then_some(native),
            };
            app.manage(Runtime {
                spec: Mutex::new(spec),
                settings_file,
            });
            tauri::WebviewWindowBuilder::new(
                app,
                "main",
                tauri::WebviewUrl::App("index.html".into()),
            )
            .title("MORGENSTERN · Estudio de escritura")
            .inner_size(1480.0, 920.0)
            .min_inner_size(740.0, 580.0)
            .on_navigation(|url| {
                (url.scheme() == "tauri" && url.host_str() == Some("localhost"))
                    || (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"))
                    || (cfg!(debug_assertions)
                        && url.scheme() == "http"
                        && url.host_str() == Some("127.0.0.1")
                        && url.port() == Some(1477))
            })
            .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
            .build()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![engine_request, configure_engine])
        .run(tauri::generate_context!())
        .expect("No se pudo iniciar MORGENSTERN");
}
