#![cfg_attr(
  all(not(debug_assertions), target_os = "windows"),
  windows_subsystem = "windows"
)]

use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

use anyhow::Result;
use dirs::data_dir;
use serde::{Deserialize, Serialize};
use tauri::{
  AppHandle, CustomMenuItem, Manager, Menu, MenuEntry, MenuItem, SystemTray, SystemTrayEvent,
  SystemTrayMenu, SystemTrayMenuItem, WindowEvent,
};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tokio::time::sleep;

// State for managing the sidecar process
struct SidecarState {
  child: Mutex<Option<CommandChild>>,
  api_port: Mutex<u16>,
}

#[derive(Serialize, Deserialize)]
struct ApiConfig {
  port: u16,
  database_url: String,
  jwt_secret: String,
}

#[derive(Serialize, Deserialize)]
struct AppSettings {
  theme: String,
  auto_start: bool,
  minimize_to_tray: bool,
  notifications_enabled: bool,
}

impl Default for AppSettings {
  fn default() -> Self {
    Self {
      theme: "dark".to_string(),
      auto_start: false,
      minimize_to_tray: true,
      notifications_enabled: true,
    }
  }
}

fn get_data_dir() -> PathBuf {
  data_dir()
    .unwrap_or_else(|| PathBuf::from("."))
    .join("game-dashboard")
}

fn get_api_port() -> u16 {
  // Use a fixed port for the embedded API
  18080
}

async fn start_sidecar(app: &AppHandle) -> Result<()> {
  let data_dir = get_data_dir();
  std::fs::create_dir_all(&data_dir)?;

  let sidecar_command = app.shell().sidecar("dashboard-api")?;
  
  let port = get_api_port();
  let database_url = format!("sqlite://{}/dashboard.db", data_dir.display());
  let jwt_secret = std::env::var("JWT_SECRET_KEY")
    .unwrap_or_else(|_| "dev-secret-change-in-production".to_string());

  let (mut rx, _child) = sidecar_command
    .env("DATABASE_URL", database_url)
    .env("JWT_SECRET_KEY", jwt_secret)
    .env("REDIS_URL", "") // Disable Redis for desktop
    .env("PORT", port.to_string())
    .env("HOST", "127.0.0.1")
    .env("LOG_LEVEL", "info")
    .spawn()?;

  // Store the child process
  let state: tauri::State<'_, SidecarState> = app.state();
  *state.child.lock().unwrap() = Some(_child);
  *state.api_port.lock().unwrap() = port;

  // Wait for API to be ready
  for _ in 0..30 {
    if is_api_ready(port).await {
      println!("API ready on port {}", port);
      break;
    }
    sleep(Duration::from_millis(500)).await;
  }

  // Monitor sidecar output
  tauri::async_runtime::spawn(async move {
    while let Some(event) = rx.recv().await {
      match event {
        CommandEvent::Stdout(line) => println!("[API] {}", String::from_utf8_lossy(&line)),
        CommandEvent::Stderr(line) => eprintln!("[API ERROR] {}", String::from_utf8_lossy(&line)),
        CommandEvent::Error(err) => eprintln!("[API Process Error] {}", err),
        CommandEvent::Terminated(payload) => {
          println!("[API] Process terminated: {:?}", payload);
          break;
        }
        _ => {}
      }
    }
  });

  Ok(())
}

async fn is_api_ready(port: u16) -> bool {
  let url = format!("http://127.0.0.1:{}/healthz", port);
  reqwest::get(&url).await.map(|r| r.status().is_success()).unwrap_or(false)
}

async fn stop_sidecar(app: &AppHandle) -> Result<()> {
  let state: tauri::State<'_, SidecarState> = app.state();
  if let Some(mut child) = state.child.lock().unwrap().take() {
    child.kill()?;
  }
  Ok(())
}

fn create_system_tray() -> SystemTray {
  let show = CustomMenuItem::new("show".to_string(), "Show Dashboard");
  let quit = CustomMenuItem::new("quit".to_string(), "Quit");
  let tray_menu = SystemTrayMenu::new()
    .add_item(show)
    .add_native_item(SystemTrayMenuItem::Separator)
    .add_item(quit);
  
  SystemTray::new().with_menu(tray_menu)
}

#[tauri::command]
async fn get_api_url(app: AppHandle) -> Result<String, String> {
  let state: tauri::State<'_, SidecarState> = app.state();
  let port = *state.api_port.lock().unwrap();
  Ok(format!("http://127.0.0.1:{}", port))
}

#[tauri::command]
async fn get_settings(app: AppHandle) -> Result<AppSettings, String> {
  let data_dir = get_data_dir();
  let settings_path = data_dir.join("settings.json");
  
  if settings_path.exists() {
    let content = std::fs::read_to_string(settings_path).map_err(|e| e.to_string())?;
    serde_json::from_str(&content).map_err(|e| e.to_string())
  } else {
    Ok(AppSettings::default())
  }
}

#[tauri::command]
async fn save_settings(app: AppHandle, settings: AppSettings) -> Result<(), String> {
  let data_dir = get_data_dir();
  std::fs::create_dir_all(&data_dir).map_err(|e| e.to_string())?;
  
  let settings_path = data_dir.join("settings.json");
  let content = serde_json::to_string_pretty(&settings).map_err(|e| e.to_string())?;
  std::fs::write(settings_path, content).map_err(|e| e.to_string())?;
  
  Ok(())
}

#[tauri::command]
async fn open_external(url: String) -> Result<(), String> {
  tauri::api::shell::open(&tauri::Shell::new(&app), &url, None)
    .map_err(|e| e.to_string())
}

fn setup_window(window: &tauri::Window) {
  let app_handle = window.app_handle();
  
  // Handle window close event
  let app_handle_clone = app_handle.clone();
  window.on_window_event(move |event| {
    if let WindowEvent::CloseRequested { api, .. } = event {
      let settings: tauri::State<SidecarState> = app_handle_clone.state();
      let app_settings: AppSettings = get_settings(app_handle_clone.clone()).await.unwrap_or_default();
      
      if app_settings.minimize_to_tray {
        api.prevent_close();
        window.hide().unwrap();
      }
    }
  });

  // Set up global shortcut (Cmd/Ctrl+Shift+G)
  let _ = app_handle.global_shortcut_manager().register("CommandOrControl+Shift+G", move || {
    let window = app_handle.get_window("main").unwrap();
    if window.is_visible().unwrap_or(false) {
      window.hide().unwrap();
    } else {
      window.show().unwrap();
      window.set_focus().unwrap();
    }
  });
}

fn main() {
  tauri::Builder::default()
    .manage(SidecarState {
      child: Mutex::new(None),
      api_port: Mutex::new(get_api_port()),
    })
    .system_tray(create_system_tray())
    .on_system_tray_event(|app, event| match event {
      SystemTrayEvent::LeftClick { .. } => {
        let window = app.get_window("main").unwrap();
        if window.is_visible().unwrap_or(false) {
          window.hide().unwrap();
        } else {
          window.show().unwrap();
          window.set_focus().unwrap();
        }
      }
      SystemTrayEvent::MenuItemClick { id, .. } => match id.as_str() {
        "show" => {
          let window = app.get_window("main").unwrap();
          window.show().unwrap();
          window.set_focus().unwrap();
        }
        "quit" => {
          stop_sidecar(app).ok();
          std::process::exit(0);
        }
        _ => {}
      },
      _ => {}
    })
    .invoke_handler(tauri::generate_handler![
      get_api_url,
      get_settings,
      save_settings,
      open_external
    ])
    .setup(|app| {
      let window = app.get_window("main").unwrap();
      setup_window(&window);
      
      // Start the sidecar API
      let app_handle = app.handle();
      tauri::async_runtime::spawn(async move {
        if let Err(e) = start_sidecar(&app_handle).await {
          eprintln!("Failed to start API sidecar: {}", e);
        }
      });
      
      Ok(())
    })
    .build(tauri::generate_context!())
    .expect("error while building tauri application")
    .run(|_app_handle, event| match event {
      tauri::RunEvent::ExitRequested { api, .. } => {
        api.prevent_exit();
      }
      tauri::RunEvent::Exit => {
        // Cleanup handled by drop
      }
      _ => {}
    });
}