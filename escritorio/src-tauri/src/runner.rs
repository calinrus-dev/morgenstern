use serde_json::Value;
use std::{
    io::{Read, Write},
    path::PathBuf,
    process::{Command, Stdio},
    thread,
    time::Duration,
};
use wait_timeout::ChildExt;

#[derive(Clone)]
pub struct EngineCommand {
    pub executable: PathBuf,
    pub args: Vec<String>,
    pub cwd: PathBuf,
    pub root: PathBuf,
    pub native: Option<PathBuf>,
}

pub fn validate(request: &Value) -> Result<Vec<u8>, String> {
    let allowed = [
        "workspace",
        "project",
        "read",
        "save",
        "create_project",
        "create_node",
        "create_character",
        "character_appearances",
        "history",
        "review_status",
        "review",
        "review_overview",
        "chat",
        "settings",
        "doctor",
        "export",
        "factory_status",
        "factory_propose",
        "factory_approve_task",
        "factory_reject_task",
        "factory_run",
        "factory_preview",
        "factory_accept",
        "factory_decline",
        "factory_audit",
    ];
    let action = request
        .get("action")
        .and_then(Value::as_str)
        .ok_or("Falta la operación")?;
    if !allowed.contains(&action) {
        return Err("Operación no permitida".into());
    }
    let bytes = serde_json::to_vec(request).map_err(|e| e.to_string())?;
    if bytes.len() > 2_000_000 {
        return Err("Petición demasiado grande".into());
    }
    Ok(bytes)
}

pub fn execute(spec: &EngineCommand, request: &Value, timeout: Duration) -> Result<Value, String> {
    let input = validate(request)?;
    let mut command = Command::new(&spec.executable);
    command
        .args(&spec.args)
        .current_dir(&spec.cwd)
        .env("MORGENSTERN_ROOT", &spec.root)
        .env("PYTHONIOENCODING", "utf-8")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if let Some(native) = &spec.native {
        command.env("MORGENSTERN_NATIVE_BIN", native);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let mut child = command.spawn().map_err(|e| format!("No se pudo iniciar el motor Python: {e}. Conecta el entorno de la factoría en Configuración."))?;
    let stdout = child.stdout.take().ok_or("No hay stdout del motor")?;
    let stderr = child.stderr.take().ok_or("No hay stderr del motor")?;
    let output_reader = thread::spawn(move || {
        let mut bytes = Vec::new();
        stdout
            .take(8_000_001)
            .read_to_end(&mut bytes)
            .map(|_| bytes)
    });
    let error_reader = thread::spawn(move || {
        let mut bytes = Vec::new();
        stderr.take(64_001).read_to_end(&mut bytes).map(|_| bytes)
    });
    if let Some(mut stdin) = child.stdin.take() {
        if let Err(error) = stdin.write_all(&input) {
            let _ = child.kill();
            let _ = child.wait();
            return Err(format!("Falló la comunicación con el motor: {error}"));
        }
    }
    let status = match child.wait_timeout(timeout).map_err(|e| e.to_string())? {
        Some(status) => status,
        None => {
            let _ = child.kill();
            let _ = child.wait();
            let _ = output_reader.join();
            let _ = error_reader.join();
            return Err(
                "El motor superó el tiempo de espera. Los archivos guardados permanecen en disco."
                    .into(),
            );
        }
    };
    let bytes = output_reader
        .join()
        .map_err(|_| "Falló la lectura del motor")?
        .map_err(|e| e.to_string())?;
    let errors = error_reader
        .join()
        .map_err(|_| "Falló la lectura de diagnóstico")?
        .map_err(|e| e.to_string())?;
    if !status.success() {
        return Err(format!(
            "El motor terminó con {status}: {}",
            String::from_utf8_lossy(&errors)
        ));
    }
    if bytes.len() > 8_000_000 {
        return Err("Respuesta demasiado grande".into());
    }
    let result: Value = serde_json::from_slice(&bytes)
        .map_err(|e| format!("Respuesta JSON del motor inválida: {e}"))?;
    if !result.get("ok").is_some_and(Value::is_boolean) {
        return Err("Contrato de respuesta inválido".into());
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn rejects_arbitrary_operations_and_large_requests() {
        assert!(validate(&json!({"action":"exec"})).is_err());
        assert!(validate(&json!({"action":"chat", "message":"é".repeat(1_000_001)})).is_err());
        assert!(validate(&json!({"action":"factory_preview", "task_id":"test"})).is_ok());
    }
    fn python(script: &str) -> EngineCommand {
        let root = std::env::temp_dir();
        EngineCommand {
            executable: if cfg!(windows) {
                "python".into()
            } else {
                "python3".into()
            },
            args: vec!["-c".into(), script.into()],
            cwd: root.clone(),
            root,
            native: None,
        }
    }
    #[test]
    fn unicode_and_protocol_errors() {
        let spec = python("import sys,json;json.load(sys.stdin);print(json.dumps({'ok':True,'data':'Última luz ✦'}))");
        let result = execute(
            &spec,
            &json!({"action":"workspace"}),
            Duration::from_secs(5),
        )
        .unwrap();
        assert_eq!(result["data"], "Última luz ✦");
        assert!(execute(
            &python("print('INVALIDO')"),
            &json!({"action":"workspace"}),
            Duration::from_secs(5)
        )
        .is_err());
    }
    #[test]
    fn timeout_terminates_child() {
        assert!(execute(
            &python("import time;time.sleep(5)"),
            &json!({"action":"workspace"}),
            Duration::from_millis(100)
        )
        .unwrap_err()
        .contains("tiempo de espera"));
    }
}
