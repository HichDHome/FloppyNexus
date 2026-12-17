"""Ziskbit Daikin dashboard; cloud controls and native ONECTA schedules."""
from __future__ import annotations

import asyncio
import ctypes
import json
import queue
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.automation import WEEKDAYS, build_actions, extract_schedule_state, prepare_schedule_replacement, schedule_slots, current_schedule_mode
from lib.integration import AuthorizationRequired, DaikinClient, DaikinError

BG = "#edf1f8"
PANEL = "#fbfcff"
TEXT = "#24334b"
MUTED = "#77849a"
ACCENT = "#317a72"
ACCENT_PALE = "#d8eee9"
LINE = "#dfe6f0"
DANGER = "#b44f5d"

WEEKDAY_FR = {
    "monday": "Lundi", "tuesday": "Mardi", "wednesday": "Mercredi",
    "thursday": "Jeudi", "friday": "Vendredi", "saturday": "Samedi", "sunday": "Dimanche",
}
MODE_FR = {
    "off": "Arrêt", "heating": "Chauffage", "cooling": "Froid",
    "auto": "Auto", "dry": "Déshumidification", "fanOnly": "Ventilation",
}
MODE_COLORS = {
    "off": ("#eef1f5", "#657184"), "heating": ("#fff0df", "#9b5b13"),
    "cooling": ("#e3f2ff", "#286b9c"), "auto": ("#e9e9ff", "#5353a0"),
    "dry": ("#e2f4f1", "#28766b"), "fanOnly": ("#edf0f7", "#56627a"),
}


def _value(obj, *path, default=None):
    cur = obj
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _climate_point(device):
    points = device.get("managementPoints", [])
    if isinstance(points, dict):
        points = list(points.values())
    return next((p for p in points if isinstance(p, dict) and p.get("embeddedId") == "climateControl"), None)


def _unit_state(device):
    point = _climate_point(device)
    if not point:
        return None
    mode = _value(point, "operationMode", "value", default="auto")
    onoff = _value(point, "onOffMode", "value", default="on")
    target = _value(point, "temperatureControl", "value", "operationModes", mode, "setpoints", "roomTemperature", "value")
    room = _value(point, "sensoryData", "value", "roomTemperature", "value")
    name = _value(point, "name", "value") or device.get("name") or "Pompe à chaleur"
    return {"id": device.get("id"), "name": name, "point": point, "mode": mode,
            "on": str(onoff).lower() != "off", "target": target, "room": room}


class RoundedCard(tk.Frame):
    def __init__(self, parent, bg=BG, padding=18):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self.surface = tk.Frame(self, bg=PANEL, bd=0, highlightbackground=LINE, highlightthickness=1)
        self.surface.pack(fill="both", expand=True, padx=1, pady=1)
        self.body = tk.Frame(self.surface, bg=PANEL, padx=padding, pady=padding)
        self.body.pack(fill="both", expand=True)


class DaikinDashboard:
    def __init__(self):
        self.client = DaikinClient()
        # Give Windows a separate taskbar identity, matching the Lighting app.
        if hasattr(ctypes, "windll"):
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ziskbit.Climat")
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.title("Ziskbit · Climat")
        self.root.geometry("1100x820")
        self.root.minsize(820, 620)
        self.root.configure(bg=BG)
        icon = Path(__file__).with_name("daikin-climat.ico")
        if icon.is_file():
            try: self.root.iconbitmap(default=str(icon))
            except tk.TclError: pass
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="onecta")
        self.events = queue.Queue()
        self.units = []
        _appdata = Path(__import__("os").environ.get("LOCALAPPDATA", str(Path.home())))
        _ancien = _appdata / "FloppyNexus"
        if _ancien.is_dir() and not (_appdata / "Ziskbit").exists():
            try:
                import shutil
                shutil.copytree(_ancien, _appdata / "Ziskbit")
            except OSError:
                pass
        self.ui_path = _appdata / "Ziskbit" / "Daikin" / "ui.json"
        self.ui_data = self._load_ui_data()
        if self.ui_data.get("secret_file"):
            self.client.secret_file = Path(self.ui_data["secret_file"])
        self.status = tk.StringVar(value="Prêt à se connecter à ONECTA")
        self._setup_style()
        self._build()
        self.root.after(100, self._drain_events)
        self.root.after(350, self.refresh)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _load_ui_data(self):
        try:
            value = json.loads(self.ui_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except Exception:
            return {}

    def _save_ui_data(self):
        self.ui_path.parent.mkdir(parents=True, exist_ok=True)
        self.ui_path.write_text(json.dumps(self.ui_data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _setup_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI Semibold", 27))
        style.configure("TButton", font=("Segoe UI Semibold", 9), padding=(12, 8), background="#e8edf5", foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#dce4ef"), ("disabled", "#f4f6fa")])
        style.configure("Accent.TButton", background=ACCENT_PALE, foreground=ACCENT)
        style.map("Accent.TButton", background=[("active", "#c5e5dd")])
        style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, padding=7)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background="#e8edf5", foreground=TEXT, padding=(18, 9), font=("Segoe UI Semibold", 9))
        style.map("TNotebook.Tab", background=[("selected", PANEL)])

    def _build(self):
        top = tk.Frame(self.root, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        eyebrow = tk.Frame(top, bg=BG)
        eyebrow.pack(fill="x")
        tk.Label(eyebrow, text="●  ZISKBIT   /   ONECTA CLOUD", bg=BG, fg=ACCENT, font=("Consolas", 9, "bold")).pack(side="left")
        self.connect_button = ttk.Button(eyebrow, text="Connecter Onecta", command=self.connect_dialog)
        self.connect_button.pack(side="right")
        tk.Label(top, text="Climatisation", bg=BG, fg=TEXT, font=("Segoe UI Semibold", 27)).pack(anchor="w", pady=(10, 0))
        tk.Label(top, text="Vos trois splits Daikin, réunis dans Ziskbit.", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(1, 0))
        self.status_label = tk.Label(top, textvariable=self.status, bg=BG, fg=ACCENT, font=("Segoe UI", 9))
        self.status_label.pack(anchor="w", pady=(8, 0))

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=22, pady=(0, 16))
        self.devices_page = tk.Frame(self.tabs, bg=BG)
        self.programs_page = tk.Frame(self.tabs, bg=BG)
        self.tabs.add(self.devices_page, text="  Appareils  ")
        self.tabs.add(self.programs_page, text="  Programmes Onecta  ")
        self._build_devices_page()
        self._build_programs_page()
        footer = tk.Frame(self.root, bg=BG, padx=24, pady=0)
        footer.pack(fill="x", pady=(0, 12))
        tk.Label(footer, text="ZISKBIT OS 95  ·  DAIKIN CLOUD CONTROL", bg=BG, fg="#9aa5b7", font=("Consolas", 8)).pack(side="left")
        ttk.Button(footer, text="Actualiser", command=self.refresh).pack(side="right")

    def _build_devices_page(self):
        self.device_canvas = tk.Canvas(self.devices_page, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(self.devices_page, orient="vertical", command=self.device_canvas.yview)
        self.device_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.device_canvas.pack(side="left", fill="both", expand=True)
        self.device_grid = tk.Frame(self.device_canvas, bg=BG)
        self._device_window = self.device_canvas.create_window((0, 0), window=self.device_grid, anchor="nw")
        self.device_grid.bind("<Configure>", lambda _e: self.device_canvas.configure(scrollregion=self.device_canvas.bbox("all")))
        self.device_canvas.bind("<Configure>", self._resize_cards)

    def _resize_cards(self, event):
        self.device_canvas.itemconfigure(self._device_window, width=event.width)
        self._render_devices()

    def _build_programs_page(self):
        header = tk.Frame(self.programs_page, bg=BG, padx=14, pady=14)
        header.pack(fill="x")
        tk.Label(header, text="Horaires enregistrés dans le cloud Daikin", bg=BG, fg=TEXT, font=("Segoe UI Semibold", 15)).pack(side="left")
        ttk.Button(header, text="＋  Créer un programme", style="Accent.TButton", command=self.create_program_dialog).pack(side="right")
        tk.Label(self.programs_page,
                 text="Calendrier hebdomadaire des horaires Daikin. Les créneaux vides sont masqués; toute modification reste enregistrée dans le cloud.",
                 bg=BG, fg=MUTED, wraplength=850, justify="left").pack(anchor="w", padx=14, pady=(0, 12))
        list_shell = tk.Frame(self.programs_page, bg=BG)
        list_shell.pack(fill="both", expand=True, padx=10)
        self.program_canvas = tk.Canvas(list_shell, bg=BG, highlightthickness=0)
        program_scroll = ttk.Scrollbar(list_shell, orient="vertical", command=self.program_canvas.yview)
        self.program_canvas.configure(yscrollcommand=program_scroll.set)
        program_scroll.pack(side="right", fill="y")
        self.program_canvas.pack(side="left", fill="both", expand=True)
        self.program_list = tk.Frame(self.program_canvas, bg=BG)
        self._program_window = self.program_canvas.create_window((0, 0), window=self.program_list, anchor="nw")
        self.program_list.bind("<Configure>", lambda _e: self.program_canvas.configure(scrollregion=self.program_canvas.bbox("all")))
        self.program_canvas.bind("<Configure>", lambda event: self.program_canvas.itemconfigure(self._program_window, width=event.width))
        self._render_programs()

    def _submit(self, label, awaitable_factory, on_success):
        self.status.set(label)
        future = self.pool.submit(lambda: asyncio.run(awaitable_factory()))
        def finish(fut):
            try: self.events.put((on_success, fut.result(), None))
            except Exception as exc: self.events.put((on_success, None, exc))
        future.add_done_callback(finish)

    def _drain_events(self):
        while True:
            try: callback, result, error = self.events.get_nowait()
            except queue.Empty: break
            callback(result, error)
        self.root.after(100, self._drain_events)

    def refresh(self):
        self._submit("Récupération des unités Daikin…", self.client.get_devices, self._on_devices)

    def _on_devices(self, payload, error):
        if error:
            if isinstance(error, AuthorizationRequired):
                self.status.set("Autorisation ONECTA requise · connecte ton compte une fois")
                self.status_label.configure(fg=DANGER)
            else:
                self.status.set(str(error))
                self.status_label.configure(fg=DANGER)
            return
        configured = self.client.config.get("device_ids")
        if isinstance(configured, list) and configured:
            allowed = {str(item) for item in configured}
            payload = [item for item in payload if str(item.get("id")) in allowed]
        self.units = [state for raw in payload if (state := _unit_state(raw)) and state.get("id")]
        self._render_devices()
        self._render_programs()
        self.status.set(f"{len(self.units)} unité(s) synchronisée(s) · mise à jour manuelle ou toutes les 10 min")
        self.status_label.configure(fg=ACCENT)
        if not getattr(self, "poll_scheduled", False):
            self.poll_scheduled = True
            self.root.after(600_000, self._scheduled_refresh)

    def _scheduled_refresh(self):
        self.poll_scheduled = False
        self.refresh()

    def _render_devices(self):
        if not hasattr(self, "device_grid"):
            return
        for child in self.device_grid.winfo_children(): child.destroy()
        if not self.units:
            RoundedCard(self.device_grid).pack(fill="x", padx=12, pady=10)
            body = self.device_grid.winfo_children()[-1].body
            tk.Label(body, text="Aucune unité détectée pour le moment.", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 14)).pack(anchor="w")
            tk.Label(body, text="Vérifie que les splits apparaissent dans l’application ONECTA, puis actualise.", bg=PANEL, fg=MUTED).pack(anchor="w", pady=(4, 0))
            return
        columns = 2 if self.device_canvas.winfo_width() > 730 else 1
        for column in range(columns): self.device_grid.grid_columnconfigure(column, weight=1)
        for index, unit in enumerate(self.units):
            card = RoundedCard(self.device_grid)
            card.grid(row=index // columns, column=index % columns, sticky="nsew", padx=9, pady=9)
            body = card.body
            header = tk.Frame(body, bg=PANEL)
            header.pack(fill="x")
            local_name = self.ui_data.get("names", {}).get(unit["id"], unit["name"])
            tk.Label(header, text=f"SPLIT  /  {index + 1:02d}", bg=PANEL, fg=ACCENT, font=("Consolas", 8, "bold")).pack(anchor="w")
            tk.Label(header, text=local_name, bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 15)).pack(side="left", pady=(3, 0))
            state_text = "●  En marche" if unit["on"] else "●  Arrêté"
            tk.Label(header, text=state_text, bg=PANEL, fg=ACCENT if unit["on"] else MUTED, font=("Segoe UI", 9)).pack(side="right")
            stats = tk.Frame(body, bg=PANEL)
            stats.pack(fill="x", pady=(12, 10))
            room = "—" if unit["room"] is None else f"{unit['room']} °C"
            target = "—" if unit["target"] is None else f"{unit['target']} °C"
            tk.Label(stats, text=f"{room}  ·  Ambiante", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 11)).pack(side="left")
            tk.Label(stats, text=f"Cible  {target}", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="right")
            controls = tk.Frame(body, bg=PANEL)
            controls.pack(fill="x")
            ttk.Button(controls, text="Allumer", style="Accent.TButton", command=lambda u=unit: self.set_power(u, True)).pack(side="left", padx=(0, 6))
            ttk.Button(controls, text="Éteindre", command=lambda u=unit: self.set_power(u, False)).pack(side="left", padx=(0, 12))
            supported_modes = _value(unit["point"], "operationMode", "values", default=["auto", "heating", "cooling", "dry", "fanOnly"])
            supported_modes = [m for m in supported_modes if m in ("auto", "heating", "cooling", "dry", "fanOnly")]
            if not supported_modes: supported_modes = ["auto"]
            mode = ttk.Combobox(controls, values=tuple(supported_modes), state="readonly", width=12)
            mode.set(unit["mode"] if unit["mode"] in supported_modes else supported_modes[0])
            mode.pack(side="left")
            ttk.Button(controls, text="Mode", command=lambda u=unit, w=mode: self.set_mode(u, w.get())).pack(side="left", padx=5)
            temperature = tk.StringVar(value=str(unit["target"] or 21))
            entry = ttk.Entry(controls, textvariable=temperature, width=6, justify="center")
            entry.pack(side="left", padx=(8, 4))
            ttk.Button(controls, text="°C", command=lambda u=unit, v=temperature: self.set_temperature(u, v.get())).pack(side="left")

    def _render_programs(self):
        if not hasattr(self, "program_list"): return
        for child in self.program_list.winfo_children(): child.destroy()
        if not self.units:
            panel = RoundedCard(self.program_list); panel.pack(fill="x", pady=5)
            tk.Label(panel.body, text="Connecte ONECTA pour lire les programmes cloud.", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 13)).pack(anchor="w")
            return

        legend = tk.Frame(self.program_list, bg=BG)
        legend.pack(fill="x", pady=(0, 5))
        tk.Label(legend, text="VUE SEMAINE", bg=BG, fg=MUTED, font=("Consolas", 9, "bold")).pack(side="left", padx=(6, 12))
        for mode in ("heating", "cooling", "off"):
            chip_bg, chip_fg = MODE_COLORS[mode]
            tk.Label(legend, text=MODE_FR[mode], bg=chip_bg, fg=chip_fg, font=("Segoe UI", 8), padx=8, pady=3).pack(side="left", padx=3)

        rendered = 0
        for unit in self.units:
            try:
                schedule_value = extract_schedule_state({"managementPoints": [unit["point"]]})[1]
                slots = schedule_slots(schedule_value)
                mode_name = current_schedule_mode(schedule_value)
            except Exception:
                continue
            mode_state = schedule_value["modes"][mode_name]
            active_id = str(_value(mode_state, "currentSchedule", "value", default=""))
            enabled = bool(_value(mode_state, "enabled", "value", default=False))
            room_name = self.ui_data.get("names", {}).get(unit["id"], unit["name"])

            for slot_id, slot in slots.items():
                actions = slot.get("actions", {}) if isinstance(slot, dict) else {}
                actions = actions if isinstance(actions, dict) else {}
                weekly_events = {day: [] for day in WEEKDAYS}
                for raw_day, events in actions.items():
                    day_key = str(raw_day).strip().casefold()
                    day = next((name for name in WEEKDAYS if day_key == name or day_key[:3] == name[:3]), None)
                    if day is None or not isinstance(events, dict):
                        continue
                    for at, action in sorted(events.items(), key=lambda item: str(item[0])):
                        if isinstance(action, dict):
                            weekly_events[day].append((str(at)[:5], action))
                if not any(weekly_events.values()):
                    continue

                local = next((p for p in self.ui_data.get("programs", []) if str(p.get("slot")) == str(slot_id) and unit["id"] in p.get("device_ids", [])), None)
                title = local.get("name") if local else f"Planning Daikin {slot_id}"
                is_active = enabled and str(slot_id) == active_id
                card = RoundedCard(self.program_list); card.pack(fill="x", pady=6)
                header = tk.Frame(card.body, bg=PANEL)
                header.pack(fill="x")
                tk.Label(header, text=room_name, bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 14)).pack(side="left")
                tk.Label(header, text=title, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(10, 0))
                badge_bg, badge_fg = (ACCENT_PALE, ACCENT) if is_active else ("#eef1f5", MUTED)
                tk.Label(header, text="ACTIF" if is_active else "INACTIF", bg=badge_bg, fg=badge_fg, font=("Segoe UI Semibold", 8), padx=9, pady=4).pack(side="right")

                week = tk.Frame(card.body, bg=PANEL)
                week.pack(fill="x", pady=(12, 0))
                for column, day_name in enumerate(WEEKDAYS):
                    week.grid_columnconfigure(column, weight=1, uniform="weekdays")
                    cell = tk.Frame(week, bg="#f4f6fa", highlightbackground=LINE, highlightthickness=1, padx=7, pady=7)
                    cell.grid(row=0, column=column, sticky="nsew", padx=2)
                    cell.grid_columnconfigure(0, weight=1)
                    tk.Label(cell, text=WEEKDAY_FR[day_name], bg="#f4f6fa", fg=TEXT, font=("Segoe UI Semibold", 9)).grid(row=0, column=0, sticky="w", pady=(0, 5))
                    day_events = weekly_events[day_name]
                    if not day_events:
                        tk.Label(cell, text="—", bg="#f4f6fa", fg="#aab3c1", font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w")
                    for row, (at, action) in enumerate(day_events, start=1):
                        mode = str(action.get("operationMode", "unknown"))
                        chip_bg, chip_fg = MODE_COLORS.get(mode, ("#edf0f7", MUTED))
                        chip = tk.Frame(cell, bg=chip_bg, padx=5, pady=4)
                        chip.grid(row=row, column=0, sticky="ew", pady=2)
                        tk.Label(chip, text=at, bg=chip_bg, fg=chip_fg, font=("Segoe UI Semibold", 9)).pack(anchor="w")
                        label = MODE_FR.get(mode, mode)
                        if "roomTemperature" in action:
                            try:
                                temperature = f"{float(action['roomTemperature']):g}".replace(".", ",")
                            except (TypeError, ValueError):
                                temperature = str(action["roomTemperature"])
                            label += f" · {temperature} °C"
                        tk.Label(chip, text=label, bg=chip_bg, fg=chip_fg, font=("Segoe UI", 8), wraplength=120, justify="left").pack(anchor="w")
                rendered += 1

        if rendered == 0:
            panel = RoundedCard(self.program_list); panel.pack(fill="x", pady=5)
            tk.Label(panel.body, text="Aucune action programmée", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 13)).pack(anchor="w")
            tk.Label(panel.body, text="Les créneaux vides ne sont pas affichés. Actualise les unités ou crée un programme pour commencer.", bg=PANEL, fg=MUTED).pack(anchor="w", pady=(4, 0))

    def connect_dialog(self):
        win = tk.Toplevel(self.root); win.title("Connexion ONECTA"); win.transient(self.root); win.grab_set(); win.configure(bg=BG); win.geometry("650x330")
        card = RoundedCard(win); card.pack(fill="both", expand=True, padx=16, pady=16)
        tk.Label(card.body, text="Autoriser Ziskbit", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(card.body, text="Saisis l’URL de redirection exactement comme elle est enregistrée dans ton application Daikin Developer.", bg=PANEL, fg=MUTED, wraplength=560, justify="left").pack(anchor="w", pady=(4, 10))
        redirect = tk.StringVar(value=self.ui_data.get("redirect_uri", self.client.config.get("redirect_uri", "")))
        ttk.Entry(card.body, textvariable=redirect).pack(fill="x")
        tk.Label(card.body, text="Après connexion, copie l’URL complète de retour depuis le navigateur et colle-la ici. Le code est échangé immédiatement puis conservé chiffré par Windows.", bg=PANEL, fg=MUTED, wraplength=560, justify="left").pack(anchor="w", pady=(10, 6))
        callback = tk.StringVar()
        ttk.Entry(card.body, textvariable=callback).pack(fill="x")
        buttons = tk.Frame(card.body, bg=PANEL); buttons.pack(fill="x", pady=(12, 0))
        state = uuid.uuid4().hex
        def begin():
            uri = redirect.get().strip()
            if not uri:
                messagebox.showwarning("URL manquante", "Saisis d’abord l’URL de redirection enregistrée dans le portail Daikin.", parent=win); return
            self.client.config["redirect_uri"] = uri
            self.ui_data["redirect_uri"] = uri
            self._save_ui_data()
            self.status.set("Ouverture de la page Daikin…")
            try: self.client.open_authorization(uri, state)
            except Exception as exc: messagebox.showerror("Daikin", str(exc), parent=win)
        def finish():
            uri, url = redirect.get().strip(), callback.get().strip()
            if not uri or not url: messagebox.showwarning("URL manquante", "Il faut fournir l’URL de redirection et le lien de retour complet.", parent=win); return
            self.client.config["redirect_uri"] = uri
            self.ui_data["redirect_uri"] = uri
            self._save_ui_data()
            self._submit("Finalisation de l’autorisation Daikin…", lambda: self.client.exchange_callback(url, uri, state), lambda _r, e: self._auth_done(win, e))
        ttk.Button(buttons, text="Ouvrir Daikin", style="Accent.TButton", command=begin).pack(side="left")
        ttk.Button(buttons, text="Valider le retour", command=finish).pack(side="right")
        ttk.Button(buttons, text="Choisir Secret DAIKIN.txt…", command=lambda: self._choose_secret(win)).pack(side="right", padx=8)

    def _choose_secret(self, parent):
        path = filedialog.askopenfilename(parent=parent, title="Choisir Secret DAIKIN.txt", filetypes=(("Fichier texte", "*.txt"), ("Tous les fichiers", "*.*")))
        if path:
            self.client.secret_file = Path(path)
            self.ui_data["secret_file"] = path
            self._save_ui_data()
            self.status.set("Fichier d’identifiants sélectionné; ses valeurs ne sont pas affichées.")

    def _auth_done(self, win, error):
        if error:
            messagebox.showerror("Autorisation Daikin", str(error), parent=win); return
        win.destroy(); self.status.set("Compte ONECTA autorisé"); self.refresh()

    def _command(self, label, coro):
        self._submit(label, coro, self._command_done)

    def _command_done(self, _result, error):
        if error:
            self.status.set(str(error)); self.status_label.configure(fg=DANGER)
        else:
            self.status.set("Commande Daikin envoyée"); self.status_label.configure(fg=ACCENT); self.refresh()

    def set_power(self, unit, on):
        if _value(unit["point"], "onOffMode", "settable", default=False) is not True:
            messagebox.showwarning("ONECTA", "Cette unité n'expose pas de commande marche/arrêt modifiable.", parent=self.root); return
        if not messagebox.askyesno("Commande ONECTA", f"{('Allumer' if on else 'Éteindre')} {unit['name']} ?", parent=self.root): return
        self._command("Envoi de la commande…", lambda: self.client.patch_characteristic(unit["id"], "climateControl", "onOffMode", "on" if on else "off"))

    def set_mode(self, unit, mode):
        if mode not in ("auto", "heating", "cooling", "dry", "fanOnly"): return
        characteristic = _value(unit["point"], "operationMode", default={})
        if characteristic.get("settable") is not True or mode not in characteristic.get("values", []):
            messagebox.showwarning("ONECTA", "Ce mode n'est pas proposé comme modifiable par cette unité.", parent=self.root); return
        self._command("Changement du mode…", lambda: self.client.patch_characteristic(unit["id"], "climateControl", "operationMode", mode))

    def set_temperature(self, unit, raw):
        try: temp = float(raw.replace(",", "."))
        except ValueError:
            messagebox.showerror("Température", "Saisis une température valide.", parent=self.root); return
        mode = unit["mode"] if unit["mode"] != "off" else "heating"
        setpoint = _value(unit["point"], "temperatureControl", "value", "operationModes", mode, "setpoints", "roomTemperature", default={})
        if not isinstance(setpoint, dict) or setpoint.get("settable") is not True:
            messagebox.showwarning("ONECTA", f"La consigne n'est pas modifiable en mode {mode} sur cette unité.", parent=self.root); return
        minimum, maximum = setpoint.get("minValue"), setpoint.get("maxValue")
        if minimum is not None and temp < float(minimum) or maximum is not None and temp > float(maximum):
            messagebox.showerror("Température", f"Cette unité accepte {minimum} à {maximum} °C pour {mode}.", parent=self.root); return
        step = setpoint.get("stepValue")
        if step and minimum is not None and abs((temp-float(minimum))/float(step)-round((temp-float(minimum))/float(step))) > 1e-6:
            messagebox.showerror("Température", f"Utilise un pas de {step} °C.", parent=self.root); return
        path = f"/operationModes/{mode}/setpoints/roomTemperature"
        self._command("Réglage de la consigne…", lambda: self.client.patch_characteristic(unit["id"], "climateControl", "temperatureControl", temp, path))

    def create_program_dialog(self):
        if not self.units:
            messagebox.showinfo("Programmes", "Connecte et actualise d’abord tes unités Daikin.", parent=self.root); return
        try:
            slot_sets = [set(schedule_slots(extract_schedule_state({"managementPoints": [unit["point"]]})[1]).keys()) for unit in self.units]
            common_slots = sorted(set.intersection(*slot_sets), key=lambda value: int(value)) if slot_sets else []
        except Exception as exc:
            messagebox.showerror("Programmes ONECTA", str(exc), parent=self.root); return
        if not common_slots:
            messagebox.showerror("Programmes ONECTA", "Aucun créneau de planning commun n'est disponible sur tous les splits.", parent=self.root); return
        win = tk.Toplevel(self.root); win.title("Nouveau programme Onecta"); win.transient(self.root); win.grab_set(); win.configure(bg=BG); win.geometry("660x700")
        outer = tk.Frame(win, bg=BG, padx=16, pady=14); outer.pack(fill="both", expand=True)
        tk.Label(outer, text="Créer un programme", bg=BG, fg=TEXT, font=("Segoe UI Semibold", 19)).pack(anchor="w")
        tk.Label(outer, text="Le créneau sélectionné sera remplacé dans ONECTA. Les autres créneaux seront gardés.", bg=BG, fg=MUTED, wraplength=600).pack(anchor="w", pady=(3, 12))
        form = RoundedCard(outer); form.pack(fill="both", expand=True)
        body = form.body
        def field(label, default=""):
            row = tk.Frame(body, bg=PANEL); row.pack(fill="x", pady=4)
            tk.Label(row, text=label, bg=PANEL, fg=TEXT, width=22, anchor="w").pack(side="left")
            var = tk.StringVar(value=default); entry = ttk.Entry(row, textvariable=var); entry.pack(side="left", fill="x", expand=True)
            return var
        name = field("Nom du programme", "Confort du soir")
        slot = tk.StringVar(value="0")
        row = tk.Frame(body, bg=PANEL); row.pack(fill="x", pady=4)
        tk.Label(row, text="Créneau cloud Daikin", bg=PANEL, fg=TEXT, width=22, anchor="w").pack(side="left")
        slot.set(common_slots[0])
        ttk.Combobox(row, textvariable=slot, values=tuple(common_slots), state="readonly", width=12).pack(side="left")
        start = field("Démarrage (HH:MM)", "18:00")
        stop = field("Extinction (HH:MM)", "22:30")
        mode = tk.StringVar(value="heating")
        row = tk.Frame(body, bg=PANEL); row.pack(fill="x", pady=4)
        tk.Label(row, text="Mode", bg=PANEL, fg=TEXT, width=22, anchor="w").pack(side="left")
        ttk.Combobox(row, textvariable=mode, values=("auto", "heating", "cooling", "dry", "fanOnly"), state="readonly", width=12).pack(side="left")
        temp = field("Consigne (°C)", "21")
        tk.Label(body, text="Jours", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(10, 4))
        day_vars = {}
        day_names = dict(zip(WEEKDAYS, ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")))
        days_row = tk.Frame(body, bg=PANEL); days_row.pack(fill="x")
        for day in WEEKDAYS:
            var = tk.BooleanVar(value=day in WEEKDAYS[:5]); day_vars[day] = var
            ttk.Checkbutton(days_row, text=day_names[day], variable=var).pack(side="left", padx=(0, 7))
        tk.Label(body, text="Unités", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(10, 4))
        unit_vars = {}
        units_row = tk.Frame(body, bg=PANEL); units_row.pack(fill="x")
        for index, unit in enumerate(self.units, 1):
            var = tk.BooleanVar(value=True); unit_vars[unit["id"]] = var
            ttk.Checkbutton(units_row, text=self.ui_data.get("names", {}).get(unit["id"], unit["name"]), variable=var).pack(anchor="w")
        buttons = tk.Frame(outer, bg=BG); buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Annuler", command=win.destroy).pack(side="right")
        def apply_program():
            selected_days = [day for day, var in day_vars.items() if var.get()]
            selected_units = [unit for unit in self.units if unit_vars[unit["id"]].get()]
            if not name.get().strip() or not selected_units:
                messagebox.showwarning("Programme incomplet", "Ajoute un nom et sélectionne au moins une unité.", parent=win); return
            try:
                actions = build_actions(selected_days, start.get().strip(), stop.get().strip(), mode.get(), float(temp.get().replace(",", ".")))
            except Exception as exc:
                messagebox.showerror("Programme invalide", str(exc), parent=win); return
            detail = f"{name.get().strip()}\nCréneau {slot.get()} · {', '.join(day_names[d] for d in selected_days)} · {start.get()}–{stop.get()}\n\nLes actions de ce créneau seront remplacées sur {len(selected_units)} unité(s). Les autres créneaux du planning resteront en place. Continuer ?"
            if not messagebox.askyesno("Écrire dans le cloud Daikin", detail, parent=win): return
            self._submit("Lecture et mise à jour des programmes cloud…",
                         lambda: self._apply_cloud_program(selected_units, slot.get(), actions),
                         lambda result, error: self._program_done(win, result, error, name.get().strip(), slot.get(), selected_days, start.get(), stop.get(), mode.get(), temp.get(), selected_units))
        ttk.Button(buttons, text="Enregistrer dans ONECTA", style="Accent.TButton", command=apply_program).pack(side="right", padx=8)

    async def _apply_cloud_program(self, selected_units, slot_id, actions):
        devices = await self.client.get_devices()
        by_id = {str(item.get("id")): item for item in devices}
        results = []
        for unit in selected_units:
            raw = by_id.get(str(unit["id"]))
            if raw is None: raise DaikinError("Une unité sélectionnée n'est plus disponible sur le compte ONECTA.")
            point, schedule_value = extract_schedule_state(raw)
            mode_name = current_schedule_mode(schedule_value)
            payload = prepare_schedule_replacement(schedule_value, slot_id, actions)
            # Daikin's schedule resource replaces the full mode map; preserve other slots.
            path = f"schedule/{mode_name}/schedules"
            await self.client.put_management_point(unit["id"], "climateControl", path, payload)
            await self.client.put_management_point(unit["id"], "climateControl", f"schedule/{mode_name}/current", {"scheduleId": str(slot_id), "enabled": True})
            results.append(str(unit["id"]))
        return results

    def _program_done(self, win, result, error, name, slot, days, start, stop, mode, temp, units):
        if error:
            self.status.set(str(error)); self.status_label.configure(fg=DANGER)
            messagebox.showerror("Programme Daikin", f"Le cloud a refusé la mise à jour :\n{error}\n\nLes unités déjà traitées peuvent avoir reçu le programme; actualise les horaires dans ONECTA avant de recommencer.", parent=win)
            return
        labels = [self.ui_data.get("names", {}).get(u["id"], u["name"]) for u in units]
        weekday_names = dict(zip(WEEKDAYS, ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")))
        item = {"name": name, "slot": slot, "days_label": ", ".join(weekday_names[d] for d in days),
                "start": start, "stop": stop, "mode": mode, "temperature": temp, "units_label": ", ".join(labels),
                "device_ids": [u["id"] for u in units]}
        entries = [p for p in self.ui_data.get("programs", []) if not (p.get("slot") == slot and p.get("device_ids") == item["device_ids"])]
        entries.append(item); self.ui_data["programs"] = entries
        try: self._save_ui_data()
        except OSError as exc: self.status.set(f"Cloud mis à jour; nom local non sauvegardé ({exc})")
        else: self.status.set("Programme enregistré et activé dans le cloud Daikin")
        self.status_label.configure(fg=ACCENT); self._render_programs(); win.destroy(); self.refresh()

    def _close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    DaikinDashboard().run()


if __name__ == "__main__":
    main()
