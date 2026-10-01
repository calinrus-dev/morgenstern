use rayon::prelude::*;
use serde::Deserialize;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File},
    io::{self, Read},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    time::Duration,
};
use tempfile::Builder;
use wait_timeout::ChildExt;

type Result<T> = std::result::Result<T, String>;
fn threads() -> usize {
    2
}
fn timeout() -> u64 {
    900
}
fn lufs() -> f64 {
    -16.0
}
fn peak() -> f64 {
    -1.5
}
fn lra() -> f64 {
    11.0
}
fn fade_in() -> f64 {
    0.5
}
fn fade_out() -> f64 {
    1.0
}

#[derive(Deserialize)]
#[serde(tag = "operation", rename_all = "snake_case")]
enum Request {
    HashFiles {
        paths: Vec<PathBuf>,
        #[serde(default = "threads")]
        concurrency: usize,
    },
    MasterAudio {
        ffmpeg: PathBuf,
        ffprobe: PathBuf,
        input: PathBuf,
        output: PathBuf,
        #[serde(default = "lufs")]
        lufs: f64,
        #[serde(default = "peak")]
        true_peak: f64,
        #[serde(default = "lra")]
        lra: f64,
        #[serde(default = "fade_in")]
        fade_in: f64,
        #[serde(default = "fade_out")]
        fade_out: f64,
        #[serde(default = "threads")]
        threads: usize,
        #[serde(default = "timeout")]
        timeout_seconds: u64,
    },
    RenderVideo {
        ffmpeg: PathBuf,
        audio: PathBuf,
        visual: PathBuf,
        output: PathBuf,
        width: u32,
        height: u32,
        fps: u32,
        bitrate: String,
        duration: f64,
        #[serde(default = "threads")]
        threads: usize,
        #[serde(default = "timeout")]
        timeout_seconds: u64,
    },
}

fn hash_file(path: &Path) -> Result<String> {
    let mut file = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut sha = Sha256::new();
    let mut buffer = [0_u8; 65536];
    loop {
        let count = file.read(&mut buffer).map_err(|e| e.to_string())?;
        if count == 0 {
            break;
        }
        sha.update(&buffer[..count]);
    }
    Ok(format!("{:x}", sha.finalize()))
}

fn limits(threads: usize, seconds: u64) -> Result<()> {
    if !(1..=16).contains(&threads) || !(1..=86400).contains(&seconds) {
        return Err("Límites inválidos: 1–16 threads y 1–86400 segundos".into());
    }
    Ok(())
}

fn local_input(path: &Path) -> Result<PathBuf> {
    if !path.is_file() {
        return Err(format!("No existe la fuente local: {}", path.display()));
    }
    path.canonicalize().map_err(|e| e.to_string())
}

fn ffmpeg(command: &mut Command, seconds: u64, log_dir: &Path) -> Result<()> {
    // Los logs se escriben en disco: un render largo no ocupa RAM por su stderr.
    let diagnostic = Builder::new()
        .prefix(".morgenstern-ffmpeg-")
        .tempfile_in(log_dir)
        .map_err(|e| e.to_string())?;
    command
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(diagnostic.reopen().map_err(|e| e.to_string())?);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let mut child = command
        .spawn()
        .map_err(|e| format!("No se pudo iniciar FFmpeg: {e}"))?;
    let status = match child
        .wait_timeout(Duration::from_secs(seconds))
        .map_err(|e| e.to_string())?
    {
        Some(status) => status,
        None => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("FFmpeg superó el tiempo de espera; la salida anterior se conserva".into());
        }
    };
    if !status.success() {
        let mut log = String::new();
        diagnostic
            .reopen()
            .map_err(|e| e.to_string())?
            .take(65536)
            .read_to_string(&mut log)
            .map_err(|e| e.to_string())?;
        return Err(format!("FFmpeg falló ({status}): {log}"));
    }
    Ok(())
}

fn duration(ffprobe: &Path, input: &Path) -> Result<f64> {
    let stdout = tempfile::tempfile().map_err(|e| e.to_string())?;
    let stderr = tempfile::tempfile().map_err(|e| e.to_string())?;
    let mut command = Command::new(ffprobe);
    command
        .args([
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
        ])
        .arg(input)
        .stdin(Stdio::null())
        .stdout(stdout.try_clone().map_err(|e| e.to_string())?)
        .stderr(stderr.try_clone().map_err(|e| e.to_string())?);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let mut child = command
        .spawn()
        .map_err(|e| format!("No se pudo iniciar ffprobe: {e}"))?;
    let status = match child.wait_timeout(Duration::from_secs(30)) {
        Ok(Some(status)) => status,
        outcome => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(match outcome {
                Ok(None) => "ffprobe superó 30 segundos".into(),
                Err(e) => e.to_string(),
                _ => unreachable!(),
            });
        }
    };
    use std::io::{Seek, SeekFrom};
    let mut stdout = stdout;
    let mut stderr = stderr;
    stdout.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
    stderr.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
    let mut diagnostic = String::new();
    if !status.success() {
        stderr
            .take(65536)
            .read_to_string(&mut diagnostic)
            .map_err(|e| e.to_string())?;
        return Err(format!("ffprobe falló: {diagnostic}"));
    }
    stdout
        .take(4096)
        .read_to_string(&mut diagnostic)
        .map_err(|e| e.to_string())?;
    let duration: f64 = diagnostic
        .trim()
        .parse()
        .map_err(|e| format!("Duración inválida: {e}"))?;
    if !duration.is_finite() || duration <= 0.0 {
        return Err("La fuente no tiene una duración válida".into());
    }
    Ok(duration)
}

fn output_dir(path: &Path) -> Result<PathBuf> {
    let parent = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or_else(|| Path::new("."));
    fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    parent.canonicalize().map_err(|e| e.to_string())
}

fn run(request: Request) -> Result<Value> {
    match request {
        Request::HashFiles { paths, concurrency } => {
            limits(concurrency, 1)?;
            if paths.len() > 10000 {
                return Err("Lote demasiado grande".into());
            }
            let pool = rayon::ThreadPoolBuilder::new()
                .num_threads(concurrency)
                .build()
                .map_err(|e| e.to_string())?;
            let result: Result<Vec<Value>> = pool.install(|| {
                paths
                    .par_iter()
                    .map(|path| Ok(json!({"path": path, "sha256": hash_file(path)?})))
                    .collect()
            });
            Ok(json!({"files": result?}))
        }
        Request::MasterAudio {
            ffmpeg: executable,
            ffprobe,
            input,
            output,
            lufs,
            true_peak,
            lra,
            fade_in,
            fade_out,
            threads,
            timeout_seconds,
        } => {
            limits(threads, timeout_seconds)?;
            if !(-70.0..=-5.0).contains(&lufs)
                || !(-9.0..=0.0).contains(&true_peak)
                || !(1.0..=50.0).contains(&lra)
                || !fade_in.is_finite()
                || !fade_out.is_finite()
                || fade_in < 0.0
                || fade_out < 0.0
            {
                return Err("Parámetros de mastering inválidos".into());
            }
            let input = local_input(&input)?;
            let duration = duration(&ffprobe, &input)?;
            let parent = output_dir(&output)?;
            let temporary = Builder::new()
                .prefix(".morgenstern-master-")
                .suffix(".wav")
                .tempfile_in(&parent)
                .map_err(|e| e.to_string())?;
            let filter = format!("afade=t=in:ss=0:d={fade_in},loudnorm=I={lufs}:TP={true_peak}:LRA={lra},afade=t=out:st={}:d={fade_out}", (duration-fade_out).max(0.0));
            let mut command = Command::new(executable);
            command
                .args(["-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i"])
                .arg(input)
                .args([
                    "-af",
                    &filter,
                    "-threads",
                    &threads.to_string(),
                    "-filter_threads",
                    &threads.to_string(),
                    "-acodec",
                    "pcm_s16le",
                ])
                .arg(temporary.path());
            ffmpeg(&mut command, timeout_seconds, &parent)?;
            if temporary
                .as_file()
                .metadata()
                .map_err(|e| e.to_string())?
                .len()
                <= 44
            {
                return Err("FFmpeg produjo un WAV vacío".into());
            }
            temporary
                .persist(&output)
                .map_err(|e| format!("No se pudo aplicar el WAV: {e}"))?;
            Ok(json!({"path": output, "duration": duration, "backend": "rust"}))
        }
        Request::RenderVideo {
            ffmpeg: executable,
            audio,
            visual,
            output,
            width,
            height,
            fps,
            bitrate,
            duration,
            threads,
            timeout_seconds,
        } => {
            limits(threads, timeout_seconds)?;
            if !(2..=8192).contains(&width)
                || !(2..=8192).contains(&height)
                || width % 2 != 0
                || height % 2 != 0
                || !(1..=120).contains(&fps)
                || !duration.is_finite()
                || duration <= 0.0
            {
                return Err("Parámetros de vídeo inválidos".into());
            }
            let numeric = bitrate
                .strip_suffix(['k', 'K', 'm', 'M'])
                .unwrap_or(&bitrate);
            if numeric.is_empty()
                || !numeric.chars().all(|c| c.is_ascii_digit())
                || numeric.parse::<u64>().unwrap_or(0) == 0
            {
                return Err("Bitrate inválido".into());
            }
            let audio = local_input(&audio)?;
            let visual = local_input(&visual)?;
            let parent = output_dir(&output)?;
            let temporary = Builder::new()
                .prefix(".morgenstern-video-")
                .suffix(".mp4")
                .tempfile_in(&parent)
                .map_err(|e| e.to_string())?;
            let filter = format!("[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v];[1:a]anull[a]");
            let mut command = Command::new(executable);
            command
                .args([
                    "-hide_banner",
                    "-loglevel",
                    "warning",
                    "-nostdin",
                    "-stream_loop",
                    "-1",
                    "-i",
                ])
                .arg(visual)
                .arg("-i")
                .arg(audio)
                .args([
                    "-filter_complex",
                    &filter,
                    "-filter_complex_threads",
                    &threads.to_string(),
                    "-map",
                    "[v]",
                    "-map",
                    "[a]",
                    "-t",
                    &duration.to_string(),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-threads",
                    &threads.to_string(),
                    "-b:v",
                    &bitrate,
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-pix_fmt",
                    "yuv420p",
                    "-y",
                ])
                .arg(temporary.path());
            ffmpeg(&mut command, timeout_seconds, &parent)?;
            if temporary
                .as_file()
                .metadata()
                .map_err(|e| e.to_string())?
                .len()
                == 0
            {
                return Err("FFmpeg produjo un vídeo vacío".into());
            }
            temporary
                .persist(&output)
                .map_err(|e| format!("No se pudo aplicar el vídeo: {e}"))?;
            Ok(json!({"path": output,"backend":"rust"}))
        }
    }
}

fn main() {
    let result = (|| -> Result<Value> {
        let mut input = String::new();
        io::stdin()
            .take(2_000_001)
            .read_to_string(&mut input)
            .map_err(|e| e.to_string())?;
        if input.len() > 2_000_000 {
            return Err("Petición demasiado grande".into());
        }
        run(serde_json::from_str(&input).map_err(|e| e.to_string())?)
    })();
    let response = match result {
        Ok(data) => json!({"ok":true,"data":data}),
        Err(error) => json!({"ok":false,"error":error}),
    };
    println!("{response}");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hashes_empty_and_unicode_files_in_input_order() {
        let dir = tempfile::tempdir().unwrap();
        let empty = dir.path().join("vacío.txt");
        let unicode = dir.path().join("luz.txt");
        fs::write(&empty, "").unwrap();
        fs::write(&unicode, "Última luz ✦").unwrap();
        let result = run(Request::HashFiles {
            paths: vec![empty, unicode.clone()],
            concurrency: 2,
        })
        .unwrap();
        assert_eq!(
            result["files"][0]["sha256"],
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(result["files"][1]["sha256"], hash_file(&unicode).unwrap());
    }
    #[test]
    fn missing_files_and_invalid_limits_fail() {
        assert!(run(Request::HashFiles {
            paths: vec!["no-existe/archivo".into()],
            concurrency: 2
        })
        .is_err());
        assert!(limits(0, 1).is_err());
        assert!(limits(2, 0).is_err());
    }
    #[test]
    fn malformed_media_does_not_modify_output() {
        let dir = tempfile::tempdir().unwrap();
        let output = dir.path().join("guardado.mp4");
        fs::write(&output, "original").unwrap();
        assert!(run(Request::RenderVideo {
            ffmpeg: "ffmpeg".into(),
            audio: "no-existe".into(),
            visual: "no-existe".into(),
            output: output.clone(),
            width: 3,
            height: 2,
            fps: 30,
            bitrate: "8M".into(),
            duration: 1.0,
            threads: 2,
            timeout_seconds: 1
        })
        .is_err());
        assert_eq!(fs::read_to_string(output).unwrap(), "original");
    }
}
