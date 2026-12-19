# -*- coding: utf-8 -*-
"""Interface locale de controle des lampes Tuya pour Ziskbit."""

import colorsys
import ctypes
import ipaddress
import math
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from concurrent.futures import ThreadPoolExecutor

import button_actions
import erreurs
import geometrie_volets
import interface
import lampe as core
import tinytuya
import tuya_buttons
import ui_commun
from ui_commun import RoundedPanel, PillButton
from ui_commun import BG, PANEL, TEXT, MUTED, ACCENT, DANGER, LINE

# Couleurs propres à ce volet, absentes du kit graphique.
PANEL_2 = "#eceef6"
ACCENT_DARK = "#e5e8ff"
PIXEL = "#b5d757"
FADE_DURATION = 2.5
FADE_STEPS = 10
FADE_FLOOR = 10


class LightController:
    def __init__(self):
        self.root = tk.Tk()
        # Donne à Windows une identité et une icône propres dans la barre des tâches.
        ui_commun._iconer(self.root, "ziskbit-lightbulb.ico", "Ziskbit.Lighting")
        self.root.title("Ziskbit · Éclairage")
        self.root.geometry("1120x880")
        self.root.minsize(560, 420)
        self.root.configure(bg=BG)
        self._enable_aero_backdrop()
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

        self.events = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.protocol_lock = threading.Lock()
        self._scan_en_cours = False
        self.protocols = core.load_protocols()
        self.items = []
        self.cards = {}
        self.visible_indices = []
        self.config_path = Path(core.TUYA_DIR) / "lampe_gui_config.json"
        self.ui_config = self._load_ui_config()
        self.button_transition_var = tk.DoubleVar(value=button_actions.duree_valide(
            self.ui_config.get("button_transition_seconds", 4.0)))
        self.current_room = tk.StringVar(value="Toutes les pièces")
        self.linked = tk.BooleanVar(value=False)
        self.ambilight = None
        self.ambilight_module = None
        self.ambilight_erreur = None
        self.ambilight_placeurs = {}
        self.ambilight_ecrans = []
        self.ambilight_ecran_var = tk.StringVar()

        self.load_error = None
        self._reconstruire_items()

        # Moniteur des interrupteurs sans fil Tuya (cloud).
        self.button_monitor = None
        self._boutons_configures = self._charger_boutons_configures()

        self._style()
        self._build()
        self.root.bind("<Configure>", self._on_root_resize)
        self.root.after(120, self._drain_events)
        self.root.after(160, self._adapt_layout)
        self.root.after(400, self.refresh_all)
        self.root.after(1500, self._demarrer_button_monitor)
        geometrie_volets.restaurer(self.root, "eclairage")
        geometrie_volets.brancher_fermeture(self.root, "eclairage")
        self.root.mainloop()
        if self.button_monitor is not None:
            self.button_monitor.arreter()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _enable_aero_backdrop(self):
        """Demande l'Acrylic de Windows 11 en douceur; ignore les versions non compatibles."""
        if not hasattr(ctypes, "windll"):
            return
        try:
            value = ctypes.c_int(3)  # DWMSBT_TRANSIENTWINDOW = Desktop Acrylic
            hwnd = ctypes.c_void_p(self.root.winfo_id())
            dwm = ctypes.windll.dwmapi
            result = dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(value), ctypes.sizeof(value))
            if result == 0:
                # Laisse seulement un filet de transparence : le texte derrière ne doit pas parasiter l'interface.
                self.root.attributes("-alpha", 0.998)
        except Exception:
            pass

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.Card.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI Semibold", 28))
        style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI Semibold", 9), padding=(12, 8), background=PANEL_2, foreground=TEXT, borderwidth=0)
        style.map("TButton", background=[("active", "#d4dfeb"), ("disabled", PANEL)])
        style.configure("Accent.TButton", background=ACCENT_DARK, foreground=ACCENT)
        style.map("Accent.TButton", background=[("active", "#c5e5dd")])
        style.configure("TScale", background=PANEL, troughcolor="#d8e1eb", sliderthickness=16)
        style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT, borderwidth=0, padding=8)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)], selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
        style.configure("TCheckbutton", background=BG, foreground=TEXT, font=("Segoe UI", 9))
        style.map("TCheckbutton", background=[("active", BG)])
        style.configure("Link.TCheckbutton", background="#e9ebff", foreground=ACCENT, font=("Segoe UI Semibold", 9))
        style.map("Link.TCheckbutton", background=[("active", "#e9ebff")])
        style.configure("TMenubutton", background=PANEL_2, foreground=TEXT, font=("Segoe UI Semibold", 9), padding=(10, 7), borderwidth=0)
        style.map("TMenubutton", background=[("active", "#dfe5ef")])
        style.configure("TSeparator", background=LINE)

    def _load_ui_config(self):
        try:
            import json
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_ui_config(self):
        import json
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(self.ui_config, ensure_ascii=False, indent=2), encoding="utf-8")

    def _room_for(self, index):
        lamp = self.items[index]["lamp"]
        mapping = self.ui_config.get("rooms_by_lamp", {})
        return mapping.get(self._lamp_key(lamp), mapping.get(lamp["name"], "Salon"))

    @staticmethod
    def _lamp_key(lamp):
        lamp_type = lamp.get("type")
        if lamp_type == "cloud":
            return "cloud|{}".format(lamp.get("device_id", "").strip())
        if lamp_type == "openrgb":
            return "openrgb|{}".format(lamp.get("name", "").strip())
        return "{}|{}".format(lamp.get("name", "").strip(), lamp.get("ip", "").strip())

    @staticmethod
    def _cle_protocole(lamp):
        lamp_type = lamp.get("type")
        if lamp_type == "cloud":
            return "cloud:" + lamp.get("device_id", "").strip()
        if lamp_type == "openrgb":
            return "openrgb:" + lamp.get("name", "").strip()
        return lamp.get("ip") or "tuya:" + lamp.get("name", "").strip()

    def _lamp_display_name(self, lamp):
        return self.ui_config.get("lamp_names", {}).get(self._lamp_key(lamp), lamp["name"])

    def _device_inventory(self):
        """Lit l'inventaire local sans jamais afficher ni enregistrer les clés Tuya."""
        import json
        try:
            raw = json.loads(Path(core.DEVICES_FILE).read_text(encoding="utf-8"))
        except Exception:
            return []
        rows = raw.get("devices", []) if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            return []
        inventory = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            name, ip = str(row.get("name", "")).strip(), str(row.get("ip", "")).strip()
            if not name or not row.get("id") or not row.get("key"):
                continue
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            lamp = dict(row)
            lamp["name"], lamp["ip"] = name, ip
            inventory.append(lamp)
        return inventory

    def _cloud_inventory(self, categories=("dj",)):
        """Liste les ampoules Tuya cloud (category « dj » etc.).

        Renvoie des dicts {"name", "device_id", "type": "cloud"} prets
        pour lampe_lampes.json. Ne jamais afficher ni enregistrer les cles.
        """
        devices = core.cloud_devices(categories)
        return [{"name": d["name"], "device_id": d["id"],
                 "type": "cloud", "category": d["category"]} for d in devices]

    def _room_changed(self, *_):
        self._render_cards()

    def _render_cards(self):
        for card in self.cards.values():
            card.destroy()
        self.cards.clear()
        self.visible_indices = []
        selected = self.current_room.get()
        for index, item in enumerate(self.items):
            if selected != "Toutes les pièces" and self._room_for(index) != selected:
                continue
            card = LightCard(self, self.cards_frame, index, item)
            card.grid(row=len(self.cards), column=0, sticky="nsew", pady=(0, 12))
            self.cards[index] = card
            self.visible_indices.append(index)
        self._update_color_targets()
        self.root.after_idle(self._adapt_layout)

    def _update_color_targets(self):
        if not hasattr(self, "color_target"):
            return
        choices = ["Toutes les lampes", "Cette pièce"] + [self._lamp_display_name(self.items[i]["lamp"]) for i in self.visible_indices]
        self.color_menu.configure(values=choices)
        if self.color_target.get() not in choices:
            self.color_target.set("Cette pièce" if self.current_room.get() != "Toutes les pièces" else choices[0])

    def _add_room(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Gérer les pièces")
        dialog.configure(bg=BG)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("560x700")
        dialog.minsize(480, 560)
        box = tk.Frame(dialog, bg=PANEL, padx=22, pady=18, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(box, text="Gérer les pièces", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 18)).pack(anchor="w")
        tk.Label(box, text="Renomme une pièce et choisis les lampes qui y apparaissent.", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 14))

        rooms = sorted(set(["Salon"] + self.ui_config.get("rooms", [])))
        new_choice = "＋ Nouvelle pièce"
        start = self.current_room.get()
        if start not in rooms:
            start = rooms[0]
        room_var, name_var = tk.StringVar(value=start), tk.StringVar(value=start)
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x")
        tk.Label(row, text="Pièce", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 9))
        room_combo = ttk.Combobox(row, textvariable=room_var, values=rooms + [new_choice], state="readonly", width=23)
        room_combo.pack(side="left")

        name_row = tk.Frame(box, bg=PANEL)
        name_row.pack(fill="x", pady=(10, 13))
        tk.Label(name_row, text="Nom", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 17))
        entry = ttk.Entry(name_row, textvariable=name_var)
        entry.pack(side="left", fill="x", expand=True)

        lamp_list = tk.Frame(box, bg=PANEL)
        lamp_list.pack(fill="both", expand=True)
        tk.Label(lamp_list, text="LAMPES DE CETTE PIÈCE", bg=PANEL, fg=ACCENT,
                 font=("Consolas", 8, "bold")).pack(anchor="w", pady=(2, 6))
        assigned_frame = tk.Frame(lamp_list, bg=PANEL)
        assigned_frame.pack(fill="x")
        tk.Label(lamp_list, text="APPAREILS CONFIGURÉS À AJOUTER", bg=PANEL, fg=ACCENT,
                 font=("Consolas", 8, "bold")).pack(anchor="w", pady=(13, 6))
        available_frame = tk.Frame(lamp_list, bg=PANEL)
        available_frame.pack(fill="both", expand=True)

        active_keys = {self._lamp_key(item["lamp"]) for item in self.items}
        candidates = [lamp for lamp in self._device_inventory() if self._lamp_key(lamp) not in active_keys]
        assigned_vars, available_vars, name_vars = {}, {}, {}

        def render_assignments(*_):
            for child in assigned_frame.winfo_children() + available_frame.winfo_children():
                child.destroy()
            assigned_vars.clear()
            available_vars.clear()
            name_vars.clear()
            selected = room_var.get()
            for index, item in enumerate(self.items):
                key = self._lamp_key(item["lamp"])
                checked = selected != new_choice and self._room_for(index) == selected
                var = tk.BooleanVar(value=checked)
                assigned_vars[key] = var
                lamp_row = tk.Frame(assigned_frame, bg=PANEL)
                lamp_row.pack(fill="x", pady=2)
                ttk.Checkbutton(lamp_row, variable=var).pack(side="left")
                tk.Label(lamp_row, text=item["lamp"]["name"], bg=PANEL, fg=MUTED,
                         font=("Segoe UI", 8), width=22, anchor="w").pack(side="left", padx=(2, 6))
                display = tk.StringVar(value=self._lamp_display_name(item["lamp"]))
                name_vars[key] = display
                ttk.Entry(lamp_row, textvariable=display).pack(side="left", fill="x", expand=True)
            if not candidates:
                tk.Label(available_frame, text="Aucun autre appareil dans devices.json.", bg=PANEL, fg=MUTED,
                         font=("Segoe UI", 9)).pack(anchor="w")
            for lamp in candidates:
                key = self._lamp_key(lamp)
                var = tk.BooleanVar(value=False)
                available_vars[key] = var
                lamp_row = tk.Frame(available_frame, bg=PANEL)
                lamp_row.pack(fill="x", pady=2)
                ttk.Checkbutton(lamp_row, variable=var).pack(side="left")
                tk.Label(lamp_row, text=lamp["ip"], bg=PANEL, fg=MUTED,
                         font=("Consolas", 8), width=15, anchor="w").pack(side="left", padx=(2, 6))
                display = tk.StringVar(value=self._lamp_display_name(lamp))
                name_vars[key] = display
                ttk.Entry(lamp_row, textvariable=display).pack(side="left", fill="x", expand=True)

        def select_room(_event=None):
            selected = room_var.get()
            name_var.set("" if selected == new_choice else selected)
            render_assignments()

        def new_room():
            room_var.set(new_choice)
            name_var.set("")
            render_assignments()

        room_combo.bind("<<ComboboxSelected>>", select_room)
        ttk.Button(box, text="+ Nouvelle pièce", command=new_room).pack(anchor="w", pady=(10, 0))
        render_assignments()

        def delete_room():
            selected = room_var.get()
            if selected == new_choice or selected == "Salon":
                messagebox.showinfo("Pièces", "La pièce Salon ne peut pas être supprimée.", parent=dialog)
                return
            if not messagebox.askyesno("Supprimer la pièce", "Déplacer ses lampes vers Salon et supprimer « {} » ?".format(selected), parent=dialog):
                return
            self.ui_config["rooms"] = [room for room in rooms if room != selected]
            mapping = self.ui_config.setdefault("rooms_by_lamp", {})
            for key, value in list(mapping.items()):
                if value == selected:
                    mapping[key] = "Salon"
            rooms[:] = [room for room in rooms if room != selected]
            self._save_ui_config()
            room_combo.configure(values=rooms + [new_choice])
            room_var.set("Salon")
            name_var.set("Salon")
            self._refresh_room_menu("Salon")
            render_assignments()

        def save():
            old_room = room_var.get()
            target = name_var.get().strip()
            if not target:
                messagebox.showinfo("Pièce", "Saisis un nom de pièce.", parent=dialog)
                return
            if old_room == new_choice and target in rooms:
                messagebox.showinfo("Pièce", "Cette pièce existe déjà.", parent=dialog)
                return
            if old_room != new_choice and target != old_room and target in rooms:
                messagebox.showinfo("Pièce", "Une pièce porte déjà ce nom.", parent=dialog)
                return
            if old_room == new_choice:
                rooms.append(target)
            elif target != old_room:
                rooms[rooms.index(old_room)] = target
            mapping = self.ui_config.setdefault("rooms_by_lamp", {})
            display_names = self.ui_config.setdefault("lamp_names", {})
            for key, var in name_vars.items():
                if key in active_keys or key in available_vars and available_vars[key].get():
                    display_name = var.get().strip()
                    if not display_name:
                        messagebox.showinfo("Nom de lampe", "Chaque lampe doit avoir un nom.", parent=dialog)
                        return
                    display_names[key] = display_name
            for index, item in enumerate(self.items):
                key = self._lamp_key(item["lamp"])
                var = assigned_vars.get(key)
                if var and var.get():
                    mapping[key] = target
                elif old_room != new_choice and self._room_for(index) == old_room:
                    mapping[key] = "Salon"
            enabled = set(self.ui_config.get("enabled_lamps", []))
            for lamp in candidates:
                key = self._lamp_key(lamp)
                var = available_vars.get(key)
                if var and var.get():
                    enabled.add(key)
                    proto = self.protocols.get(self._cle_protocole(lamp))
                    device = None
                    if proto:
                        try:
                            device = core.new_device(lamp, proto["version"], proto["dev_type"])
                        except Exception:
                            device = None
                    self.items.append({"lamp": lamp, "device": device, "lock": threading.RLock(), "brightness": 70, "temperature": 50})
                    mapping[key] = target
            self.ui_config["enabled_lamps"] = sorted(enabled)
            self.ui_config["rooms"] = sorted(set(rooms + ["Salon"]))
            self._save_ui_config()
            self._refresh_room_menu(target)
            dialog.destroy()

        actions = tk.Frame(box, bg=PANEL)
        actions.pack(fill="x", pady=(12, 0))
        tk.Button(actions, text="Supprimer la pièce", command=delete_room, bg="#f7e8eb", fg=DANGER,
                  relief="flat", padx=10, pady=7, cursor="hand2").pack(side="left")
        PillButton(actions, "Enregistrer", save, variant="accent", width=118).pack(side="right")

    def _refresh_room_menu(self, selected=None):
        rooms = set(["Salon"] + self.ui_config.get("rooms", []) + [self._room_for(i) for i in range(len(self.items))])
        self.ui_config["rooms"] = sorted(rooms)
        names = ["Toutes les pièces"] + sorted(rooms)
        self.room_menu.configure(values=names)
        self.current_room.set(selected or self.current_room.get())
        self._render_cards()

    # -----------------------------------------------------------------
    #  Ajout / suppression de lumières
    # -----------------------------------------------------------------
    def _item_depuis_lamp(self, lamp):
        lamp_type = lamp.get("type")
        device = None
        if lamp_type in ("openrgb", "cloud"):
            # Pas de protocole a negocier : on creer le device directement.
            try:
                device = core.new_device(lamp, 0, lamp_type)
            except Exception:
                device = None
        else:
            proto = self.protocols.get(self._cle_protocole(lamp))
            if proto:
                try:
                    device = core.new_device(lamp, proto["version"], proto["dev_type"])
                except Exception:
                    device = None
        return {
            "lamp": lamp,
            "device": device,
            "lock": threading.RLock(),
            "brightness": 70,
            "temperature": 50,
            "lent": False,
        }

    def _reconstruire_items(self):
        """Reconstruit la liste depuis lampe_lampes.json + appareils activés."""
        try:
            lamps = core.load_lamps()
            self.load_error = None
        except Exception as exc:
            lamps = []
            self.load_error = erreurs.court(exc)
        active_keys = {self._lamp_key(lamp) for lamp in lamps}
        enabled_keys = set(self.ui_config.get("enabled_lamps", []))
        try:
            cloud_candidates = self._cloud_inventory()
        except Exception as exc:
            # Le cloud peut être indisponible : les lampes locales restent utilisables.
            cloud_candidates = []
            core.write_log("Inventaire cloud : {}".format(exc))
        candidates = self._device_inventory() + cloud_candidates
        for candidate in candidates:
            key = self._lamp_key(candidate)
            if key in enabled_keys and key not in active_keys:
                lamps.append(candidate)
                active_keys.add(key)
        self.items = [self._item_depuis_lamp(lamp) for lamp in lamps]
        if hasattr(self, "cards_frame"):
            self._maj_compteur()
            self._refresh_room_menu()

    def _maj_compteur(self):
        if hasattr(self, "count_label"):
            self.count_label.configure(text="{} lampe(s) configurée(s)".format(len(self.items)))

    def _lister_appareils_openrgb(self, host, port):
        """Interroge le serveur SDK OpenRGB ; renvoie (appareils, erreur).

        Chaque appareil : {"index", "nom", "zones": [(index, "nom (n LED)"), ...]}.
        """
        try:
            from openrgb import OpenRGBClient
            client = OpenRGBClient(host, int(port), name="Ziskbit")
            try:
                appareils = []
                for index, device in enumerate(client.devices):
                    zones = [(-1, "Tout l'appareil")]
                    for j, zone in enumerate(device.zones):
                        zones.append((j, "{} ({} LED)".format(zone.name, len(zone.leds))))
                    appareils.append({"index": index, "nom": str(device.name), "zones": zones})
                return appareils, None
            finally:
                try:
                    client.disconnect()
                except Exception:
                    pass
        except ImportError:
            return [], "module 'openrgb' absent : python -m pip install openrgb-python"
        except Exception as exc:
            return [], erreurs.court(exc)

    def _ajouter_lumiere(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Ziskbit · Ajouter une lumière")
        dialog.configure(bg=BG)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("620x640")
        dialog.minsize(560, 560)
        box = tk.Frame(dialog, bg=PANEL, padx=22, pady=18, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(box, text="Ajouter une lumière", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 18)).pack(anchor="w")
        tk.Label(box, text="Une lampe Tuya du réseau local, ou une sortie RVB du PC pilotée par OpenRGB.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 12))

        rooms = sorted(set(["Salon"] + self.ui_config.get("rooms", [])))
        type_var = tk.StringVar(value="cloud")
        ligne_type = tk.Frame(box, bg=PANEL)
        ligne_type.pack(fill="x")
        ttk.Radiobutton(ligne_type, text="RVB du PC (OpenRGB)", value="openrgb",
                        variable=type_var, command=lambda: bascule_section()).pack(side="left", padx=(0, 18))
        ttk.Radiobutton(ligne_type, text="Lampe Tuya (devices.json)", value="tuya",
                        variable=type_var, command=lambda: bascule_section()).pack(side="left", padx=(0, 18))
        ttk.Radiobutton(ligne_type, text="Cloud Tuya (Wi-Fi / Zigbee)", value="cloud",
                        variable=type_var, command=lambda: bascule_section()).pack(side="left")

        # ---- Section OpenRGB -------------------------------------------------
        section_rgb = tk.Frame(box, bg=PANEL)
        champ_rgb = tk.Frame(section_rgb, bg=PANEL)
        champ_rgb.pack(fill="x", pady=(12, 0))
        tk.Label(champ_rgb, text="Nom", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", pady=3)
        nom_rgb = tk.StringVar(value="Fan CPU RVB")
        ttk.Entry(champ_rgb, textvariable=nom_rgb).grid(row=0, column=1, sticky="ew", pady=3, padx=(12, 0))
        tk.Label(champ_rgb, text="Serveur", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w", pady=3)
        serveur_ligne = tk.Frame(champ_rgb, bg=PANEL)
        serveur_ligne.grid(row=1, column=1, sticky="ew", pady=3, padx=(12, 0))
        host_var, port_var = tk.StringVar(value="127.0.0.1"), tk.StringVar(value="6742")
        ttk.Entry(serveur_ligne, textvariable=host_var, width=18).pack(side="left")
        tk.Label(serveur_ligne, text="port", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(8, 4))
        ttk.Entry(serveur_ligne, textvariable=port_var, width=6).pack(side="left")
        tk.Label(champ_rgb, text="Appareil", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w", pady=3)
        appareils_var = tk.StringVar()
        appareil_menu = ttk.Combobox(champ_rgb, textvariable=appareils_var, state="readonly")
        appareil_menu.grid(row=2, column=1, sticky="ew", pady=3, padx=(12, 0))
        tk.Label(champ_rgb, text="Zone", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=3, column=0, sticky="w", pady=3)
        zone_var = tk.StringVar()
        zone_menu = ttk.Combobox(champ_rgb, textvariable=zone_var, state="readonly")
        zone_menu.grid(row=3, column=1, sticky="ew", pady=3, padx=(12, 0))
        tk.Label(champ_rgb, text="LED", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=4, column=0, sticky="w", pady=3)
        leds_var = tk.StringVar()
        ttk.Entry(champ_rgb, textvariable=leds_var, width=8).grid(row=4, column=1, sticky="w", pady=3, padx=(12, 0))
        tk.Label(section_rgb, text="LED : nombre de LED à forcer quand OpenRGB affiche 0 LED sur la zone (header ARGB, ventilateur…). Laisse vide sinon.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=520, justify="left").pack(anchor="w", pady=(4, 0))
        champ_rgb.columnconfigure(1, weight=1)

        appareils_presents = []

        def charger_appareils():
            appareils_var.set("")
            zone_var.set("")
            zone_menu.configure(values=[], state="disabled")
            appareils, probleme = self._lister_appareils_openrgb(host_var.get().strip() or "127.0.0.1",
                                                                 port_var.get().strip() or "6742")
            if probleme:
                messagebox.showinfo("OpenRGB", "Serveur SDK injoignable : {}".format(probleme), parent=dialog)
                return
            appareils_presents[:] = appareils
            if not appareils:
                messagebox.showinfo("OpenRGB", "OpenRGB ne détecte aucun appareil.", parent=dialog)
                return
            appareil_menu.configure(values=[a["nom"] for a in appareils])
            appareils_var.set(appareils[0]["nom"])
            maj_zones()

        def maj_zones(*_):
            appareil = next((a for a in appareils_presents if a["nom"] == appareils_var.get()), None)
            if not appareil:
                return
            zone_menu.configure(values=[libelle for _, libelle in appareil["zones"]], state="readonly")
            zone_var.set(appareil["zones"][0][1])

        appareil_menu.bind("<<ComboboxSelected>>", maj_zones)
        ttk.Button(section_rgb, text="↻  Rechercher les appareils OpenRGB",
                   command=charger_appareils).pack(anchor="w", pady=(8, 0))

        # ---- Section Tuya ----------------------------------------------------
        section_tuya = tk.Frame(box, bg=PANEL)
        active_keys = {self._lamp_key(item["lamp"]) for item in self.items}
        candidats = [lamp for lamp in self._device_inventory() if self._lamp_key(lamp) not in active_keys]
        champ_tuya = tk.Frame(section_tuya, bg=PANEL)
        champ_tuya.pack(fill="x", pady=(12, 0))
        if candidats:
            tk.Label(champ_tuya, text="Appareil", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", pady=3)
            tuya_var = tk.StringVar(value=candidats[0]["name"])
            ttk.Combobox(champ_tuya, textvariable=tuya_var, state="readonly",
                         values=[c["name"] for c in candidats]).grid(row=0, column=1, sticky="ew", pady=3, padx=(12, 0))
        else:
            tuya_var = None
            tk.Label(section_tuya, text="Tous les appareils de devices.json sont déjà affichés dans le volet.",
                     bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(10, 0))
        tk.Label(section_tuya, text="L'appareil doit figurer dans %USERPROFILE%\\tuya\\devices.json (assistant tinytuya).",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=520, justify="left").pack(anchor="w", pady=(4, 0))
        champ_tuya.columnconfigure(1, weight=1)

        # ---- Section Cloud --------------------------------------------------
        section_cloud = tk.Frame(box, bg=PANEL)
        candidats_cloud = []
        cloud_message = tk.StringVar(value="Chargement des ampoules cloud…")
        tk.Label(section_cloud, text="Ampoules Tuya cloud (Wi-Fi et Zigbee)",
                 bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(12, 3))
        cloud_message_label = tk.Label(section_cloud, textvariable=cloud_message,
                                       bg=PANEL, fg=MUTED, font=("Segoe UI", 9),
                                       wraplength=540, justify="left")
        cloud_message_label.pack(anchor="w")
        liste_cloud = tk.Frame(section_cloud, bg=PANEL)
        liste_cloud.pack(fill="both", expand=True, pady=(7, 0))
        cloud_list = tk.Listbox(liste_cloud, selectmode=tk.EXTENDED, height=7,
                                exportselection=False, activestyle="none",
                                bg="white", fg=TEXT, selectbackground=ACCENT_DARK,
                                selectforeground=TEXT, highlightthickness=1,
                                highlightbackground=LINE, font=("Segoe UI", 10))
        cloud_scroll = ttk.Scrollbar(liste_cloud, orient="vertical", command=cloud_list.yview)
        cloud_list.configure(yscrollcommand=cloud_scroll.set)
        cloud_list.pack(side="left", fill="both", expand=True)
        cloud_scroll.pack(side="right", fill="y")

        def charger_cloud():
            nonlocal candidats_cloud
            cloud_list.delete(0, tk.END)
            candidats_cloud = []
            cloud_message.set("Chargement des ampoules cloud…")
            cloud_message_label.configure(fg=MUTED)
            try:
                disponibles = self._cloud_inventory()
                active_cloud_keys = {self._lamp_key(item["lamp"]) for item in self.items}
                active_names = {str(item["lamp"].get("name", "")).strip().casefold()
                                for item in self.items}
                candidats_cloud = [d for d in disponibles
                                   if self._lamp_key(d) not in active_cloud_keys
                                   and str(d["name"]).strip().casefold() not in active_names]
            except Exception as exc:
                core.write_log("Inventaire cloud du dialogue : {}".format(exc))
                cloud_message.set("Impossible de charger les ampoules cloud : {}".format(
                    erreurs.court(exc)))
                cloud_message_label.configure(fg=DANGER)
                return
            if not candidats_cloud:
                cloud_message.set("Aucune nouvelle ampoule cloud à ajouter.")
                return
            for lamp in candidats_cloud:
                cloud_list.insert(tk.END, lamp["name"])
            # Tout est présélectionné : un clic sur Ajouter ajoute le lot ;
            # un clic simple dans la liste permet de ne garder qu'une ampoule.
            cloud_list.selection_set(0, len(candidats_cloud) - 1)
            cloud_message.set("Sélectionne une ou plusieurs ampoules, puis choisis leur pièce.")

        ttk.Button(section_cloud, text="↻  Recharger la liste cloud",
                   command=charger_cloud).pack(anchor="w", pady=(7, 0))
        tk.Label(section_cloud, text="Les clés API restent dans tinytuya.json ; elles ne sont jamais affichées ni enregistrées dans le volet.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=540,
                 justify="left").pack(anchor="w", pady=(4, 0))
        charger_cloud()

        # ---- Commun : pièce + enregistrement ---------------------------------
        ligne_piece = tk.Frame(box, bg=PANEL)
        ligne_piece.pack(fill="x", pady=(14, 0))
        tk.Label(ligne_piece, text="Pièce", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 10))
        piece_var = tk.StringVar(value=self.current_room.get() if self.current_room.get() != "Toutes les pièces" else "Salon")
        ttk.Combobox(ligne_piece, textvariable=piece_var, state="readonly", values=rooms, width=18).pack(side="left")

        def enregistrer():
            nom = ""
            cle = ""
            if type_var.get() == "openrgb":
                nom = nom_rgb.get().strip()
                if not nom:
                    messagebox.showinfo("Nom", "Saisis un nom pour cette lumière.", parent=dialog)
                    return
                if any(self._lamp_key(item["lamp"]) == nom + "|" for item in self.items):
                    messagebox.showinfo("Nom", "Une lumière porte déjà ce nom.", parent=dialog)
                    return
                appareil = next((a for a in appareils_presents if a["nom"] == appareils_var.get()), None)
                if not appareil:
                    messagebox.showinfo("OpenRGB", "Choisis un appareil (bouton « Rechercher les appareils »).", parent=dialog)
                    return
                zone = next((idx for idx, libelle in appareil["zones"] if libelle == zone_var.get()), -1)
                try:
                    port = int(port_var.get().strip() or "6742")
                except ValueError:
                    messagebox.showinfo("Port", "Le port doit être un nombre (défaut 6742).", parent=dialog)
                    return
                entree = {"name": nom, "type": "openrgb", "host": host_var.get().strip() or "127.0.0.1",
                          "port": port, "device": appareil["index"], "zone": zone}
                leds = leds_var.get().strip()
                if leds:
                    try:
                        entree["leds"] = max(1, int(leds))
                    except ValueError:
                        messagebox.showinfo("LED", "Nombre de LED : saisis un entier positif, ou laisse vide.",
                                            parent=dialog)
                        return
                entrees = core.charger_lampes_utilisateur()
                entrees.append(entree)
                core.enregistrer_lampes_utilisateur(entrees)
                cle = "openrgb|" + nom
            elif type_var.get() == "cloud":
                selection = [candidats_cloud[i] for i in cloud_list.curselection()
                             if 0 <= i < len(candidats_cloud)]
                if not selection:
                    messagebox.showinfo("Ampoules cloud", "Sélectionne une ou plusieurs ampoules.", parent=dialog)
                    return
                piece = piece_var.get().strip() or "Salon"
                if piece not in rooms:
                    rooms.append(piece)
                entrees = core.charger_lampes_utilisateur()
                for lamp in selection:
                    if not any(e.get("type") == "cloud" and e.get("device_id") == lamp["device_id"]
                               for e in entrees):
                        entrees.append({"name": lamp["name"], "type": "cloud",
                                        "device_id": lamp["device_id"]})
                    cle = self._lamp_key(lamp)
                    self.ui_config.setdefault("rooms_by_lamp", {})[cle] = piece
                    self.ui_config.setdefault("lamp_names", {})[cle] = lamp["name"]
                core.enregistrer_lampes_utilisateur(entrees)
                self.ui_config["rooms"] = sorted(set(rooms))
                self._save_ui_config()
                self._reconstruire_items()
                self.status_var.set("{} lumière(s) cloud ajoutée(s).".format(len(selection)))
                dialog.destroy()
                return
            else:
                if tuya_var is None:
                    messagebox.showinfo("Lampe Tuya", "Aucun appareil restant à ajouter.", parent=dialog)
                    return
                nom = tuya_var.get()
                lamp = next((c for c in candidats if c["name"] == nom), None)
                if not lamp:
                    messagebox.showinfo("Lampe Tuya", "Choisis un appareil dans la liste.", parent=dialog)
                    return
                enabled = set(self.ui_config.get("enabled_lamps", []))
                enabled.add(self._lamp_key(lamp))
                self.ui_config["enabled_lamps"] = sorted(enabled)
                cle = self._lamp_key(lamp)

            piece = piece_var.get().strip() or "Salon"
            if piece not in rooms:
                rooms.append(piece)
            self.ui_config["rooms"] = sorted(set(rooms))
            self.ui_config.setdefault("rooms_by_lamp", {})[cle] = piece
            self.ui_config.setdefault("lamp_names", {})[cle] = nom
            self._save_ui_config()
            self._reconstruire_items()
            self.status_var.set("Lumière « {} » ajoutée.".format(nom))
            dialog.destroy()

        actions = tk.Frame(box, bg=PANEL)
        actions.pack(fill="x", pady=(16, 0))
        PillButton(actions, "Ajouter", enregistrer, variant="accent", width=110).pack(side="right")
        PillButton(actions, "Annuler", dialog.destroy, variant="quiet", width=96).pack(side="right", padx=(0, 8))

        def bascule_section():
            section_rgb.pack_forget()
            section_tuya.pack_forget()
            section_cloud.pack_forget()
            if type_var.get() == "openrgb":
                section_rgb.pack(fill="x", before=ligne_piece)
            elif type_var.get() == "cloud":
                section_cloud.pack(fill="x", before=ligne_piece)
            else:
                section_tuya.pack(fill="x", before=ligne_piece)
        bascule_section()

    def _gerer_boutons(self):
        """Configure chaque interrupteur pour chacun de ses trois gestes."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Ziskbit · Configuration des interrupteurs")
        dialog.configure(bg=BG)
        ui_commun._iconer(dialog, "ziskbit-lightbulb.ico", "Ziskbit.Buttons")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("1040x720")
        dialog.minsize(700, 480)
        outer = tk.Frame(dialog, bg=BG)
        outer.pack(fill="both", expand=True)
        entete = tk.Frame(outer, bg=BG, padx=20, pady=14)
        entete.pack(fill="x")
        tk.Label(entete, text="Interrupteurs sans fil", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 18)).pack(anchor="w")
        explication = tk.Label(
            entete, text="Choisis une action pour le clic simple, le double-clic et l’appui long. "
                         "Auto utilise la pièce déduite du nom ; tu peux aussi choisir une pièce.",
            bg=BG, fg=MUTED, font=("Segoe UI", 9), justify="left")
        explication.pack(anchor="w", pady=(3, 0))
        interface.texte_fluide(explication)
        actions = tk.Frame(outer, bg=BG, padx=20, pady=12)
        actions.pack(fill="x", side="bottom")
        frame_list = interface.volet_defilant(outer, fond=BG)

        try:
            boutons = self._cloud_button_inventory()
            bouton_erreur = None
        except Exception as exc:
            boutons = []
            bouton_erreur = exc
            core.write_log("Inventaire des interrupteurs cloud : {}".format(exc))
        actifs = self._charger_boutons_configures()
        if bouton_erreur is not None:
            tk.Label(frame_list, text="Impossible de charger les interrupteurs : {}".format(
                         erreurs.court(bouton_erreur)), bg=BG, fg=DANGER,
                     font=("Segoe UI", 9), wraplength=700).pack(anchor="w", padx=20, pady=10)
        elif not boutons:
            tk.Label(frame_list, text="Aucun interrupteur détecté sur le cloud Tuya.",
                     bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=20, pady=10)

        rooms = sorted(set(["Salon"] + self.ui_config.get("rooms", [])))
        actions_par_libelle = {label: value for value, label in button_actions.ACTIONS}
        configured_actions = self.ui_config.get("button_actions", {})
        configured_targets = self.ui_config.get("button_targets", {})
        variables = {}
        action_variables = {}
        target_variables = {}
        for b in boutons:
            device_id = b["device_id"]
            var = tk.BooleanVar(value=device_id in actifs)
            variables[device_id] = var
            row = tk.Frame(frame_list, bg=PANEL, highlightthickness=1,
                           highlightbackground=LINE)
            row.pack(fill="x", padx=20, pady=5)
            haut = tk.Frame(row, bg=PANEL)
            haut.pack(fill="x", padx=12, pady=(8, 4))
            ttk.Checkbutton(haut, variable=var).pack(side="left")
            tk.Label(haut, text=b["name"], bg=PANEL, fg=TEXT, width=25,
                     anchor="w", font=("Segoe UI", 10)).pack(side="left", padx=(4, 12))
            tk.Label(haut, text="Pièce :", bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 9)).pack(side="left")
            cible = configured_targets.get(device_id, "auto")
            target = tk.StringVar(value="Auto" if cible == "auto" else cible)
            if target.get() not in ["Auto"] + rooms:
                target.set("Auto")
            target_variables[device_id] = target
            ttk.Combobox(haut, textvariable=target, state="readonly",
                         values=["Auto"] + rooms, width=20).pack(side="left", padx=(4, 0))

            choix = tk.Frame(row, bg=PANEL)
            choix.pack(fill="x", padx=12, pady=(0, 8))
            action_variables[device_id] = {}
            config_bouton = configured_actions.get(device_id, {})
            for event, event_label in button_actions.EVENT_DEFINITIONS:
                bloc = tk.Frame(choix, bg=PANEL)
                bloc.pack(side="left", fill="x", expand=True, padx=(0, 8))
                tk.Label(bloc, text=event_label, bg=PANEL, fg=MUTED,
                         font=("Segoe UI", 9)).pack(anchor="w")
                courant = config_bouton.get(event, button_actions.DEFAULT_ACTIONS[event])
                var_action = tk.StringVar(value=button_actions.label_action(courant))
                action_variables[device_id][event] = var_action
                ttk.Combobox(bloc, textvariable=var_action, state="readonly",
                             values=list(actions_par_libelle), width=23).pack(
                                 anchor="w", pady=(2, 0))

        def sauvegarder():
            if bouton_erreur is not None:
                messagebox.showerror("Interrupteurs", erreurs.court(bouton_erreur), parent=dialog)
                return
            actions_config = dict(self.ui_config.get("button_actions", {}))
            targets_config = dict(self.ui_config.get("button_targets", {}))
            for device_id in variables:
                actions_config[device_id] = {
                    event: actions_par_libelle.get(action_variables[device_id][event].get(), "none")
                    for event, _label in button_actions.EVENT_DEFINITIONS
                }
                cible = target_variables[device_id].get()
                targets_config[device_id] = "auto" if cible == "Auto" else cible
            self.ui_config["enabled_buttons"] = sorted(
                did for did, var in variables.items() if var.get())
            self.ui_config["button_actions"] = actions_config
            self.ui_config["button_targets"] = targets_config
            self._boutons_configures = set(self.ui_config["enabled_buttons"])
            self._save_ui_config()
            self._demarrer_button_monitor()
            dialog.destroy()

        PillButton(actions, "Enregistrer", sauvegarder, variant="accent", width=118).pack(side="right")
        PillButton(actions, "Annuler", dialog.destroy, variant="quiet", width=96).pack(side="right", padx=(0, 8))

    def supprimer_lumiere(self, index):
        """Retire une lumière du volet (fichier lampe_lampes.json + config GUI)."""
        lamp = self.items[index]["lamp"]
        nom_affiche = self._lamp_display_name(lamp)
        if not messagebox.askyesno(
                "Supprimer la lumière",
                "Retirer « {} » du volet Éclairage ?\n\nLa lampe physique n'est pas touchée : "
                "elle reste pilotable par la suite.".format(nom_affiche),
                parent=self.root):
            return
        cle = self._lamp_key(lamp)
        entrees = core.charger_lampes_utilisateur()
        def concorde(entree):
            if str(entree.get("name", "")).strip() != str(lamp.get("name", "")).strip():
                return False
            entree_type = entree.get("type")
            lamp_type = lamp.get("type")
            if entree_type in ("openrgb", "cloud") or lamp_type in ("openrgb", "cloud"):
                if entree_type != lamp_type:
                    return False
                if lamp_type == "cloud":
                    return str(entree.get("device_id", "")).strip() == str(lamp.get("device_id", "")).strip()
                return True  # openrgb : meme nom suffit
            return str(entree.get("ip", "")).strip() == str(lamp.get("ip", "")).strip()
        core.enregistrer_lampes_utilisateur([e for e in entrees if not concorde(e)])
        enabled = self.ui_config.get("enabled_lamps", [])
        if cle in enabled:
            enabled = [k for k in enabled if k != cle]
            self.ui_config["enabled_lamps"] = enabled
        for section in ("rooms_by_lamp", "lamp_names"):
            if cle in self.ui_config.get(section, {}):
                del self.ui_config[section][cle]
        self._save_ui_config()
        cle_proto = self._cle_protocole(lamp)
        if cle_proto in self.protocols:
            del self.protocols[cle_proto]
            core.save_protocols(self.protocols)
        self._reconstruire_items()
        self.status_var.set("Lumière « {} » retirée.".format(nom_affiche))

    def _scan_network(self):
        # tinytuya bind plusieurs ports UDP fixes. Une seule recherche à la fois
        # évite WinError 10048 lorsque l'utilisateur clique plusieurs fois.
        if self._scan_en_cours:
            self.status_var.set("Une recherche Tuya est déjà en cours…")
            return
        self._scan_en_cours = True
        self.status_var.set("Recherche des appareils Tuya sur le réseau…")

        def run():
            try:
                # La recherche a seulement besoin des annonces UDP ; ne pas
                # interroger en plus chaque appareil sur ses ports TCP.
                found = tinytuya.deviceScan(verbose=False, poll=False, maxretry=2)
                results = []
                if isinstance(found, dict):
                    values = found.items()
                else:
                    values = enumerate(found or [])
                for discovered_ip, d in values:
                    if isinstance(d, dict):
                        ip = d.get("ip") or d.get("address") or discovered_ip
                        if ip:
                            nom = d.get("name") or d.get("gwId") or "Appareil Tuya"
                            results.append("{} ({})".format(nom, ip))
                self.events.put(("scan", -1, sorted(set(results))))
            except Exception as exc:
                core.write_log("Recherche réseau : {}".format(exc))
                self.events.put(("scan_error", -1, exc))
            finally:
                self._scan_en_cours = False
        self.pool.submit(run)

    def _build(self):
        parent = interface.volet_defilant(self.root, fond=BG)
        outer = ttk.Frame(parent, padding=(30, 25))
        outer.pack(fill="both", expand=True)
        self.outer = outer

        hero = RoundedPanel(outer, fill="#f5f6ff", pad=22, radius=30)
        hero.pack(fill="x", pady=(0, 16))
        hero_body = hero.content
        top = tk.Frame(hero_body, bg=PANEL)
        top.pack(fill="x")
        emblem = tk.Canvas(top, width=76, height=76, bg=PANEL, highlightthickness=0, bd=0)
        emblem.pack(side="left", padx=(0, 17))
        emblem.create_oval(5, 5, 71, 71, fill="#f0edff", outline="")
        emblem.create_oval(12, 12, 64, 64, fill="#e2f2ff", outline="")
        emblem.create_oval(20, 20, 56, 56, fill="#5968f5", outline="")
        emblem.create_oval(31, 27, 45, 43, fill="#fff2bd", outline="")
        emblem.create_polygon(32, 40, 44, 40, 42, 48, 34, 48, fill="#fff2bd", outline="")
        emblem.create_line(35, 51, 41, 51, fill="#fff2bd", width=2)
        emblem.create_line(36, 54, 40, 54, fill="#fff2bd", width=2)
        title_block = tk.Frame(top, bg=PANEL)
        title_block.pack(side="left", fill="x", expand=True)
        tk.Label(title_block, text="Lumières", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 34)).pack(anchor="w", pady=(1, 0))
        self.count_label = tk.Label(title_block, text="{} lampe(s) configurée(s)".format(len(self.items)),
                                    bg=PANEL, fg=MUTED, font=("Segoe UI", 10))
        self.count_label.pack(anchor="w", pady=(1, 0))
        tools = tk.Frame(top, bg=PANEL)
        tools.pack(side="right", anchor="n", padx=(12, 0))
        PillButton(tools, "＋  Lumière", self._ajouter_lumiere, variant="accent", width=124).pack(anchor="e", pady=(0, 8))
        PillButton(tools, "⌕  Rechercher", self._scan_network, variant="quiet", width=124).pack(anchor="e", pady=(0, 8))
        PillButton(tools, "↻  Actualiser", self.refresh_all, variant="quiet", width=124).pack(anchor="e")
        self.palette_button = PillButton(tools, "◉  Palette", self._open_palette, variant="accent", width=124)
        PillButton(tools, "⌨  Interrupteurs", self._gerer_boutons, variant="quiet", width=124).pack(anchor="e", pady=(8, 0))

        action_panel = RoundedPanel(hero_body, fill="#252f4c", pad=11, radius=17, shadow=False)
        action_panel.pack(fill="x", pady=(20, 0))
        action_row = tk.Frame(action_panel.content, bg="#252f4c")
        action_row.pack(fill="x")
        tk.Label(action_row, text="TOUT LE LOGEMENT", bg="#252f4c", fg="#c4cce1",
                 font=("Consolas", 8, "bold")).pack(side="left", padx=(1, 12))
        PillButton(action_row, "✦  Allumer", lambda: self.apply_all("on"), variant="accent", width=112).pack(side="left", padx=(0, 8))
        PillButton(action_row, "Éteindre", lambda: self.apply_all("off"), variant="quiet", width=104).pack(side="left")

        presets = RoundedPanel(outer, fill="#fafaff", pad=13, radius=22, shadow=False)
        presets.pack(fill="x", pady=(0, 14))
        preset_body = presets.content
        tk.Label(preset_body, text="AMBIANCES", bg="#fafaff", fg=MUTED,
                 font=("Consolas", 8, "bold")).pack(side="left", padx=(1, 13))
        PillButton(preset_body, "☀  Travail", lambda: self.apply_all("travail"), variant="retro", width=108).pack(side="left", padx=(0, 7))
        PillButton(preset_body, "◉  Normal", lambda: self.apply_all("normal"), variant="quiet", width=108).pack(side="left", padx=(0, 7))
        PillButton(preset_body, "☾  Pause", lambda: self.apply_all("pause"), variant="quiet", width=102).pack(side="left")

        self._build_ambilight(outer)

        transitions = tk.Frame(outer, bg=BG)
        transitions.pack(fill="x", pady=(0, 10))
        tk.Label(transitions, text="INTERRUPTEURS · TRANSITIONS", bg=BG, fg=MUTED,
                 font=("Consolas", 8, "bold")).pack(side="left", padx=(2, 10))
        self.button_speed_label = tk.Label(
            transitions, text="{} s".format(self.button_transition_var.get()),
            bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.button_speed_label.pack(side="right")
        tk.Scale(transitions, from_=0.5, to=30, resolution=0.5, orient="horizontal",
                 variable=self.button_transition_var, showvalue=False,
                 bg=BG, fg=TEXT, troughcolor="#d8e1eb", highlightthickness=0,
                 command=self._vitesse_transition_change).pack(
                     side="left", fill="x", expand=True, padx=(12, 12))

        rooms = tk.Frame(outer, bg=BG)
        rooms.pack(fill="x", pady=(1, 12))
        tk.Label(rooms, text="PIÈCE", bg=BG, fg=MUTED, font=("Consolas", 8, "bold")).pack(side="left", padx=(2, 10))
        self.room_menu = ttk.Combobox(rooms, textvariable=self.current_room, state="readonly", width=20)
        self.room_menu.pack(side="left")
        self.room_menu.bind("<<ComboboxSelected>>", self._room_changed)
        PillButton(rooms, "Gérer les pièces", self._add_room, variant="quiet", width=138, height=34).pack(side="left", padx=(9, 0))
        linked = tk.Frame(rooms, bg="#e9ebff", padx=9, pady=4)
        linked.pack(side="right")
        ttk.Checkbutton(linked, text="Lier cette pièce", variable=self.linked, style="Link.TCheckbutton").pack()

        self.status_var = tk.StringVar(value="Chargement des lampes…")
        status = tk.Frame(outer, bg=BG)
        status.pack(fill="x", pady=(0, 8))
        tk.Label(status, text="●", bg=BG, fg=PIXEL, font=("Consolas", 10, "bold")).pack(side="left", padx=(2, 6))
        tk.Label(status, textvariable=self.status_var, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        tk.Label(status, text="TUYA  ·  RÉSEAU LOCAL", bg=BG, fg="#8c98ab", font=("Consolas", 8)).pack(side="right")

        cards = ttk.Frame(outer)
        cards.pack(fill="both", expand=True)
        self.cards_frame = cards
        if self.load_error:
            ttk.Label(cards, text="Impossible de lire la configuration Tuya : " + self.load_error, style="Sub.TLabel").pack(anchor="w")
        elif not self.items:
            ttk.Label(cards, text="Aucune lumière configurée. Ajoute une lampe Tuya (bouton « Rechercher ») ou une sortie RVB du PC via « ＋ Lumière ».",
                      style="Sub.TLabel").pack(anchor="w")
        else:
            self._refresh_room_menu()

        self.color_section = self._build_color_wheel(outer)

        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(10, 0))
        tk.Label(footer, text="CONTRÔLE LOCAL  /  TUYA", bg=BG, fg="#9aa5b7",
                 font=("Consolas", 8)).pack(anchor="w")
        self.footer = footer

    def _vitesse_transition_change(self, *_):
        """Mémorise la durée des rampes sans rouvrir le dialogue des boutons."""
        valeur = button_actions.duree_valide(self.button_transition_var.get())
        self.ui_config["button_transition_seconds"] = valeur
        self._save_ui_config()
        if hasattr(self, "button_speed_label"):
            self.button_speed_label.configure(text="{} s".format(valeur))
        if hasattr(self, "status_var"):
            self.status_var.set("Vitesse des transitions : {} s.".format(valeur))

    def _build_ambilight(self, parent):
        panneau = RoundedPanel(parent, fill="#f4f7ff", pad=13, radius=22, shadow=False)
        panneau.pack(fill="x", pady=(0, 14))
        corps = panneau.content

        tk.Label(corps, text="AMBILIGHT", bg="#f4f7ff", fg=MUTED,
                 font=("Consolas", 8, "bold")).pack(side="left", padx=(1, 13))
        self.ambilight_bouton = PillButton(corps, "▶  Ambilight", self._basculer_ambilight,
                                           variant="accent", width=118, height=34)
        self.ambilight_bouton.pack(side="left")
        PillButton(corps, "⚙  Réglages", self._reglages_ambilight, variant="quiet",
                   width=104, height=34).pack(side="left", padx=(8, 0))

        placements_ligne = tk.Frame(corps, bg="#f4f7ff")
        placements_ligne.pack(side="left", padx=(16, 0))
        config = self._ambilight_config()
        for item in self.items:
            nom = item["lamp"]["name"]
            cadre = tk.Frame(placements_ligne, bg="#f4f7ff")
            cadre.pack(side="left", padx=(0, 12))
            tk.Label(cadre, text=self._lamp_display_name(item["lamp"]), bg="#f4f7ff", fg=MUTED,
                     font=("Segoe UI", 8)).pack(side="left", padx=(0, 4))
            var = tk.StringVar()
            var.set({"gauche": "Gauche", "droite": "Droite"}.get(
                config.get("placements", {}).get(nom, "tout"), "Tout l'écran"))
            menu = ttk.Combobox(cadre, textvariable=var, state="readonly", width=11,
                                values=("Gauche", "Droite", "Tout l'écran"))
            menu.pack(side="left")
            menu.bind("<<ComboboxSelected>>", lambda _e, n=nom, v=var: self._ambilight_placement_change(n, v))
            self.ambilight_placeurs[nom] = var

        # choix de l'écran analysé (1 = principal)
        nb = 1
        try:
            if hasattr(ctypes, "windll"):
                nb = max(1, int(ctypes.windll.user32.GetSystemMetrics(80)))  # SM_CMONITORS
        except Exception:
            nb = 2
        self.ambilight_ecrans = ["Écran {}{}".format(i + 1, " (principal)" if i == 0 else "")
                                 for i in range(max(2, nb))]
        ecran_sauve = int(config.get("ecran", 1) or 1)
        self.ambilight_ecran_var.set(
            self.ambilight_ecrans[ecran_sauve - 1] if 1 <= ecran_sauve <= len(self.ambilight_ecrans)
            else self.ambilight_ecrans[0])
        ligne_ecran = tk.Frame(corps, bg="#f4f7ff")
        ligne_ecran.pack(side="left", padx=(16, 0))
        tk.Label(ligne_ecran, text="Écran :", bg="#f4f7ff", fg=MUTED,
                 font=("Segoe UI", 8)).pack(side="left", padx=(0, 4))
        menu_ecran = ttk.Combobox(ligne_ecran, textvariable=self.ambilight_ecran_var,
                                  state="readonly", width=15, values=self.ambilight_ecrans)
        menu_ecran.pack(side="left")
        menu_ecran.bind("<<ComboboxSelected>>", self._ambilight_ecran_change)

        self.ambilight_statut = tk.Label(corps, text="Les lampes suivent les couleurs de l'écran.",
                                         bg="#f4f7ff", fg=MUTED, font=("Segoe UI", 8))
        self.ambilight_statut.pack(side="right", padx=(12, 1))
        self.root.after(600, self._ambilight_surveiller)

    def _ambilight_config(self):
        self._ambilight_importer()
        if self.ambilight_module:
            return self.ambilight_module.charger_config()
        return {"placements": {}}

    def _ambilight_importer(self):
        if self.ambilight_module is not None or self.ambilight_erreur is not None:
            return
        try:
            import ambilight as module
            self.ambilight_module = module
        except Exception as exc:
            self.ambilight_erreur = erreurs.court(exc)

    def _ambilight_placement_change(self, nom, variable):
        if not self.ambilight_module:
            return
        config = self.ambilight_module.charger_config()
        placements = config.setdefault("placements", {})
        placements[nom] = {"Gauche": "gauche", "Droite": "droite"}.get(variable.get(), "tout")
        self.ambilight_module.enregistrer_config(config)
        if self.ambilight is not None and self.ambilight.actif:
            self.ambilight.placements.update(placements)
            self.ambilight._dire("Placement mis à jour : {} -> {}".format(nom, placements[nom]))

    def _ambilight_ecran_change(self, _event=None):
        try:
            numero = self.ambilight_ecrans.index(self.ambilight_ecran_var.get()) + 1
        except ValueError:
            return
        if not self.ambilight_module:
            return
        config = self.ambilight_module.charger_config()
        config["ecran"] = numero
        self.ambilight_module.enregistrer_config(config)
        if self.ambilight is not None and self.ambilight.actif:
            self.ambilight.ecran = numero
            self.ambilight._dire("Écran analysé : {}".format(numero))

    def _reglages_ambilight(self):
        """Boite de reglage des curseurs ambilight, appliques a chaud."""
        self._ambilight_importer()
        if self.ambilight_module is None:
            self.ambilight_statut.config(
                text="Module ambilight indisponible : {}".format(self.ambilight_erreur), fg=DANGER)
            return
        config = self.ambilight_module.charger_config()
        dialog = tk.Toplevel(self.root)
        dialog.title("Ziskbit · Réglages ambilight")
        dialog.configure(bg=BG)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("520x430")
        dialog.minsize(480, 400)
        box = tk.Frame(dialog, bg=PANEL, padx=22, pady=18, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(box, text="Réglages ambilight", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 18)).pack(anchor="w")
        tk.Label(box, text="Appliqués immédiatement, y compris pendant une session en cours.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 10))

        def bloc(texte, de, vers, valeur, suffixe="%"):
            ligne = tk.Frame(box, bg=PANEL)
            ligne.pack(fill="x", pady=(8, 0))
            tk.Label(ligne, text=texte, bg=PANEL, fg=MUTED, font=("Segoe UI", 9),
                     width=15, anchor="w").pack(side="left")
            val = tk.IntVar(value=int(round(valeur)))
            etiquette = tk.Label(ligne, bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 9),
                                 width=7, anchor="e")
            etiquette.configure(text="{} {}".format(val.get(), suffixe))
            etiquette.pack(side="right")

            def maj(_v):
                etiquette.configure(text="{} {}".format(val.get(), suffixe))
            tk.Scale(ligne, from_=de, to=vers, orient="horizontal", variable=val,
                     showvalue=False, bg=PANEL, fg=TEXT, troughcolor="#e8edf5",
                     highlightthickness=0, bd=0, relief="flat", command=maj).pack(fill="x", pady=(2, 0))
            return val

        v_couleurs = bloc("Couleurs", 5, 100, config.get("luminosite", 0.65) * 100)
        v_blanc = bloc("Blanc max", 1, 30, config.get("blanc_max", 5))
        v_reactivite = bloc("Réactivité", 0, 100, config.get("lissage", 0.3) * 100)
        v_fps = bloc("Images/s", 5, 60, config.get("fps", 12), suffixe="")
        v_blanches = tk.BooleanVar(value=bool(config.get("lumieres_blanches", False)))
        ttk.Checkbutton(box, text="Activer lumière blanches (attention, risque de flashs)",
                        variable=v_blanches).pack(anchor="w", pady=(12, 0))

        def enregistrer():
            config["luminosite"] = max(0.05, min(1.0, v_couleurs.get() / 100))
            config["blanc_max"] = max(1, min(100, v_blanc.get()))
            config["lumieres_blanches"] = bool(v_blanches.get())
            config["lissage"] = max(0.0, min(1.0, v_reactivite.get() / 100))
            config["fps"] = max(1.0, float(v_fps.get()))
            self.ambilight_module.enregistrer_config(config)
            if self.ambilight is not None:
                self.ambilight.luminosite = config["luminosite"]
                self.ambilight.blanc_max = config["blanc_max"]
                self.ambilight.lumieres_blanches = config["lumieres_blanches"]
                self.ambilight.lissage = config["lissage"]
                self.ambilight.fps = config["fps"]
                self.ambilight._dire("Réglages ambilight mis à jour.")
            dialog.destroy()

        actions = tk.Frame(box, bg=PANEL)
        actions.pack(fill="x", pady=(16, 0))
        PillButton(actions, "Enregistrer", enregistrer, variant="accent", width=118).pack(side="right")
        PillButton(actions, "Annuler", dialog.destroy, variant="quiet", width=96).pack(side="right", padx=(0, 8))

    def _basculer_ambilight(self):
        self._ambilight_importer()
        if self.ambilight_module is None:
            self.ambilight_statut.config(
                text="Module ambilight indisponible : {}".format(self.ambilight_erreur), fg=DANGER)
            return
        if self.ambilight is not None:
            # Arreter l'instance precedente meme si sa capture s'est
            # interrompue : ses diffuseurs continueraient sinon a parasiter
            # la nouvelle session (deux flux de commandes sur les lampes).
            etait_actif = self.ambilight.actif
            if etait_actif:
                self.ambilight_bouton.set_text("▶  Ambilight")
                self.ambilight_statut.config(text="Arrêt en cours…", fg=MUTED)
            self.pool.submit(self.ambilight.arreter)
            self.ambilight = None
            if etait_actif:
                return
        try:
            config = self.ambilight_module.charger_config()
            placements = {nom: {"Gauche": "gauche", "Droite": "droite"}.get(var.get(), "tout")
                          for nom, var in self.ambilight_placeurs.items()}
            config["placements"] = placements
            self.ambilight_module.enregistrer_config(config)
            self.ambilight = self.ambilight_module.AmbilightMoteur(
                placements=placements,
                journal=lambda m: self.events.put(("ambilight", -1, m)))
            self.ambilight.demarrer()
            self.ambilight_bouton.set_text("■  Arrêter")
            self.ambilight_statut.config(text="Ambilight démarré.", fg=MUTED)
        except Exception as exc:
            self.ambilight = None
            self.ambilight_bouton.set_text("▶  Ambilight")
            self.ambilight_statut.config(text="Ambilight impossible : {}".format(erreurs.court(exc)), fg=DANGER)

    def _ambilight_surveiller(self):
        try:
            if self.ambilight is not None and self.ambilight.actif:
                message = self.ambilight.dernier_message
                if message:
                    self.ambilight_statut.config(text=message[:110], fg=MUTED)
        except Exception:
            pass
        self.root.after(600, self._ambilight_surveiller)

    def _on_root_resize(self, event):
        if event.widget is self.root:
            if getattr(self, "_layout_after", None):
                try:
                    self.root.after_cancel(self._layout_after)
                except tk.TclError:
                    pass
            self._layout_after = self.root.after(100, self._adapt_layout)

    def _adapt_layout(self):
        self._layout_after = None
        if not hasattr(self, "cards_frame"):
            return
        width, height = self.root.winfo_width(), self.root.winfo_height()
        compact = height < 900 or width < 1040
        columns = 2 if len(self.items) > 1 and width >= 760 else 1
        for column in range(4):
            self.cards_frame.grid_columnconfigure(column, weight=1 if column < columns else 0)
        for card in self.cards.values():
            card.grid_forget()
        for row in range(max(1, (len(self.cards) + columns - 1) // columns)):
            self.cards_frame.grid_rowconfigure(row, weight=0)
        for position, index in enumerate(self.visible_indices):
            card = self.cards.get(index)
            if card is None:
                continue
            column = position % columns
            card.grid(row=position // columns, column=column, sticky="nsew",
                      padx=(0, 9) if columns == 2 and column == 0 else (9, 0) if columns == 2 else (0, 0),
                      pady=(0, 12))
        if compact:
            self.outer.configure(padding=(18, 12))
            self.palette_button.pack(anchor="e", pady=(8, 0))
            self.color_section.pack_forget()
            self.footer.pack_forget()
        else:
            self.outer.configure(padding=(30, 25))
            self.palette_button.pack_forget()
            self.footer.pack(fill="x", pady=(10, 0))
            self.color_section.pack(fill="x", pady=(2, 0), before=self.footer)

    def _open_palette(self):
        if getattr(self, "palette_window", None) and self.palette_window.winfo_exists():
            self.palette_window.lift()
            return
        self.palette_window = tk.Toplevel(self.root)
        self.palette_window.title("Ziskbit · Palette couleur")
        self.palette_window.configure(bg=BG)
        self.palette_window.transient(self.root)
        self.palette_window.geometry("680x330")
        self.palette_window.minsize(620, 320)
        self._build_color_wheel(self.palette_window, popup=True)

    def _ensure_device(self, item):
        if item["device"] is not None:
            return item["device"]
        lamp = item["lamp"]
        lamp_type = lamp.get("type")
        if lamp_type in ("openrgb", "cloud"):
            device = core.new_device(lamp, 0, lamp_type)
            item["device"] = device
            return device
        device, proto = core.find_protocol(lamp)
        if not proto:
            raise RuntimeError("Lampe introuvable sur le réseau local. Vérifie le Wi-Fi et l'adresse IP.")
        with self.protocol_lock:
            self.protocols[self._cle_protocole(lamp)] = proto
            core.save_protocols(self.protocols)
        item["device"] = device
        return device

    def _read_state(self, item):
        device = self._ensure_device(item)
        status = device.status()
        if not core.status_ok(status):
            raise RuntimeError(status.get("Error", status) if isinstance(status, dict) else str(status))
        dps = status.get("dps", {})
        on = bool(dps.get("20", dps.get("1", False)))
        mode = str(dps.get("21", "unknown"))
        try:
            brightness = int(round(device.get_brightness_percentage(state=status)))
        except Exception:
            brightness = item["brightness"]
        try:
            temperature = int(round(device.get_colourtemp_percentage(state=status)))
        except Exception:
            temperature = item["temperature"]
        item["brightness"] = max(0, min(100, brightness))
        item["temperature"] = max(0, min(100, temperature))
        return {"on": on, "mode": mode, "brightness": item["brightness"], "temperature": item["temperature"]}

    def _execute(self, item, command, args=()):
        device = self._ensure_device(item)
        debut = time.monotonic()
        resultat = self._executer(device, item, command, args)
        duree = time.monotonic() - debut
        # Lampe dont les reponses depassent 0,8 s : on desactive le fondu
        # (10 etapes = 10 aller-retours) pour ne pas multiplier la latence.
        if duree > 0.8:
            item["lent"] = True
        elif duree < 0.4:
            item["lent"] = False
        return resultat

    def _verifier_capacite(self, item, fonction):
        """Refuse une transition si l'appareil ne l'expose pas réellement."""
        device = self._ensure_device(item)
        label = "luminosité" if fonction == "brightness" else "couleur"
        if item["lamp"].get("type") == "cloud":
            try:
                codes = device.capabilities()
            except Exception as exc:
                raise RuntimeError("Impossible de lire les capacités de cette ampoule cloud.") from exc
            requis = "bright_value_v2" if fonction == "brightness" else "colour_data_v2"
            if requis not in codes:
                raise RuntimeError(
                    "Cette ampoule Zigbee n’expose pas la {} via le cloud Tuya. "
                    "Une commande locale de la passerelle est nécessaire.".format(label))
        elif hasattr(device, "bulb_has_capability"):
            try:
                supporte = device.bulb_has_capability(fonction)
            except Exception as exc:
                raise RuntimeError("Impossible de vérifier les capacités de cette lampe.") from exc
            if not supporte:
                raise RuntimeError("Cette lampe ne prend pas en charge la {}.".format(label))
        return device

    def _executer(self, device, item, command, args=()):
        if command == "status":
            return self._read_state(item)
        if command == "on":
            return self._fade_power(device, item, True)
        elif command == "off":
            return self._fade_power(device, item, False)
        elif command == "onoff_toggle":
            state = self._read_state(item)
            return self._fade_power(device, item, not state["on"])
        elif command == "toggle":
            # Toggle direct des boutons : pas de fondu qui retarde le retour d'état.
            state = self._read_state(item)
            if state["on"]:
                device.turn_off()
            else:
                device.turn_on()
            return self._read_state(item)
        elif command == "transition_brightness":
            self._verifier_capacite(item, "brightness")
            etapes = 6 if item["lamp"].get("type") == "cloud" else 24
            niveau = button_actions.rampe_luminosite(
                device, args[0], args[1], etapes=etapes)
            item["brightness"] = niveau
            return self._read_state(item)
        elif command == "transition_colour":
            self._verifier_capacite(item, "colour")
            etapes = 6 if item["lamp"].get("type") == "cloud" else 36
            luminosite = self._read_state(item)["brightness"]
            button_actions.degrade_couleur(
                device, args[0], etapes=etapes, luminosite=luminosite)
            return self._read_state(item)
        elif command in ("travail", "normal", "pause"):
            core.do_action(device, command, ())
        elif command == "brightness":
            device.turn_on()
            device.set_brightness_percentage(int(args[0]))
            item["brightness"] = int(args[0])
        elif command == "temperature":
            device.turn_on()
            item["temperature"] = int(args[0])
            device.set_white_percentage(item["brightness"], item["temperature"])
        elif command == "colour":
            device.turn_on()
            device.set_colour(*args)
        elif command == "timer":
            device.set_timer(int(args[0]))
        elif command == "music":
            device.set_musicmode(tinytuya.BulbDevice.MUSIC_TRANSITION_JUMP)
        return self._read_state(item)

    def _fade_power(self, device, item, turn_on):
        """Fait varier la luminosité avant de couper ou après avoir rallumé la lampe."""
        if item.get("lent"):
            # Lampe lente : commande directe, sans les 10 etapes du fondu.
            if turn_on:
                device.turn_on()
                if item["brightness"] <= 0:
                    device.set_brightness_percentage(70)
                    item["brightness"] = 70
            else:
                device.turn_off()
            return self._read_state(item)
        state = self._read_state(item)
        mode = str(state.get("mode", "")).casefold()
        if mode not in ("white", "colour", "color"):
            if turn_on:
                device.turn_on()
            else:
                device.turn_off()
            return self._read_state(item)
        if turn_on and state["on"]:
            device.turn_on()
            return state
        if not turn_on and not state["on"]:
            device.turn_off()
            return state

        saved_brightness = max(FADE_FLOOR, min(100, int(state["brightness"])))
        if turn_on:
            target = saved_brightness if state["brightness"] > 0 else 70
            # Prépare une faible intensité, puis rallume dans le même mode couleur/blanc.
            device.set_brightness_percentage(FADE_FLOOR, nowait=True)
            device.turn_on(nowait=True)
            start_level, end_level = FADE_FLOOR, max(FADE_FLOOR, target)
        else:
            target = saved_brightness
            start_level, end_level = target, FADE_FLOOR

        started = time.monotonic()
        for step in range(1, FADE_STEPS + 1):
            fraction = step / FADE_STEPS
            level = round(start_level + (end_level - start_level) * fraction)
            due = started + FADE_DURATION * step / FADE_STEPS
            delay = due - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            device.set_brightness_percentage(level, nowait=True)

        if not turn_on:
            device.turn_off()
        item["brightness"] = target
        result = self._read_state(item)
        item["brightness"] = target
        result["brightness"] = target
        return result

    def submit(self, index, command, args=()):
        indices = range(len(self.items)) if index is None else (index,)
        for item_index in indices:
            item = self.items[item_index]
            self.events.put(("busy", item_index, command))
            def run(i=item_index, target=item, cmd=command, values=tuple(args)):
                try:
                    with target["lock"]:
                        result = self._execute(target, cmd, values)
                    self.events.put(("done", i, (result, cmd)))
                except Exception as exc:
                    core.write_log("{} : {}".format(target["lamp"]["name"], exc))
                    self.events.put(("error", i, erreurs.court(exc)))
            self.pool.submit(run)

    def apply_all(self, command, args=()):
        if command == "off":
            self.status_var.set("Extinction en cours…")
        else:
            self.status_var.set("Commande en cours…")
        self.submit(None, command, args)

    def refresh_all(self):
        if not self.items:
            return
        self.status_var.set("Actualisation…")
        self.submit(None, "status")

    def _build_color_wheel(self, parent, popup=False):
        section = RoundedPanel(parent, fill=PANEL, pad=16, radius=26)
        section.pack(fill="both" if popup else "x", expand=popup, padx=10 if popup else 0,
                     pady=(10, 10) if popup else (2, 0))
        content = section.content
        wheel = tk.Canvas(content, width=212, height=212, bg=PANEL, highlightthickness=0, bd=0)
        wheel.pack(side="left")
        self.wheel_canvas = wheel
        self.wheel_center = (106, 106)
        self.wheel_radius = 92
        self.wheel_hue = 0.02
        self.wheel_saturation = 0.85
        self.wheel_image = self._make_wheel_image(192, 90)
        wheel.create_image(*self.wheel_center, image=self.wheel_image)
        self.wheel_marker = wheel.create_oval(0, 0, 0, 0, outline="white", width=2)
        self.wheel_dot = wheel.create_oval(0, 0, 0, 0, outline=TEXT, width=1)
        self._move_wheel_marker()
        wheel.bind("<ButtonPress-1>", self._wheel_pick)
        wheel.bind("<B1-Motion>", self._wheel_pick)
        wheel.bind("<ButtonRelease-1>", self._apply_wheel_color)

        details = tk.Frame(content, bg=PANEL)
        details.pack(side="left", fill="both", expand=True, padx=(24, 0))
        tk.Label(details, text="SPECTRUM  /  01", bg=PANEL, fg=ACCENT, font=("Consolas", 8, "bold")).pack(anchor="w", pady=(6, 5))
        tk.Label(details, text="Couleur", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 18)).pack(anchor="w", pady=(0, 7))
        tk.Label(details, text="Clique ou fais glisser dans la roue. La couleur est appliquée au relâchement.", bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=550, justify="left").pack(anchor="w")
        target_row = tk.Frame(details, bg=PANEL)
        target_row.pack(anchor="w", fill="x", pady=(14, 8))
        tk.Label(target_row, text="Appliquer à", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 10))
        choices = ["Toutes les lampes", "Cette pièce"] + [self._lamp_display_name(item["lamp"]) for item in self.items]
        self.color_target = tk.StringVar(value=choices[0])
        self.color_menu = ttk.Combobox(target_row, textvariable=self.color_target, values=choices, state="readonly", width=34)
        self.color_menu.pack(side="left")
        preview_row = tk.Frame(details, bg=PANEL)
        preview_row.pack(anchor="w", pady=(6, 0))
        self.color_preview = tk.Canvas(preview_row, width=34, height=34, bg=PANEL, highlightthickness=0)
        self.color_preview.pack(side="left", padx=(0, 10))
        self.color_preview_id = self.color_preview.create_oval(3, 3, 31, 31, fill="#ff552d", outline="#f8fafc", width=2)
        self.color_hex = tk.StringVar(value="#FF552D")
        tk.Label(preview_row, textvariable=self.color_hex, bg=PANEL, fg=TEXT, font=("Consolas", 11)).pack(side="left")
        tk.Label(details, text="Ajuste ensuite la luminosité avec le curseur de chaque lampe.", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
        self._update_wheel_preview()
        return section

    def _make_wheel_image(self, size, radius):
        image = tk.PhotoImage(width=size, height=size)
        center = (size - 1) / 2.0
        background = PANEL
        for y in range(size):
            row = []
            for x in range(size):
                dx = x - center
                dy = center - y
                distance = math.sqrt(dx * dx + dy * dy)
                if distance <= radius:
                    hue = (math.atan2(dy, dx) / (2 * math.pi)) % 1.0
                    saturation = min(1.0, distance / radius)
                    rgb = tuple(int(round(channel * 255)) for channel in colorsys.hsv_to_rgb(hue, saturation, 1.0))
                    row.append("#%02x%02x%02x" % rgb)
                else:
                    row.append(background)
            image.put("{" + " ".join(row) + "}", to=(0, y))
        return image

    def _wheel_pick(self, event):
        cx, cy = self.wheel_center
        x = event.x - cx
        y = cy - event.y
        distance = math.sqrt(x * x + y * y)
        if distance > self.wheel_radius:
            return
        self.wheel_hue = (math.atan2(y, x) / (2 * math.pi)) % 1.0
        self.wheel_saturation = min(1.0, distance / self.wheel_radius)
        self._move_wheel_marker()
        self._update_wheel_preview()

    def _move_wheel_marker(self):
        cx, cy = self.wheel_center
        radius = self.wheel_saturation * self.wheel_radius
        x = cx + radius * math.cos(self.wheel_hue * 2 * math.pi)
        y = cy - radius * math.sin(self.wheel_hue * 2 * math.pi)
        self.wheel_canvas.coords(self.wheel_marker, x - 7, y - 7, x + 7, y + 7)
        self.wheel_canvas.coords(self.wheel_dot, x - 3, y - 3, x + 3, y + 3)

    def _update_wheel_preview(self):
        channels = colorsys.hsv_to_rgb(self.wheel_hue, self.wheel_saturation, 1.0)
        self.wheel_rgb = tuple(int(round(channel * 255)) for channel in channels)
        color = "#%02X%02X%02X" % self.wheel_rgb
        self.color_preview.itemconfigure(self.color_preview_id, fill=color)
        self.color_hex.set(color)

    def _apply_wheel_color(self, event):
        cx, cy = self.wheel_center
        x, y = event.x - cx, cy - event.y
        if x * x + y * y > self.wheel_radius * self.wheel_radius:
            return
        target = self.color_target.get()
        if target == "Toutes les lampes":
            self.submit(None, "colour", self.wheel_rgb)
        elif target == "Cette pièce":
            self.submit_room("colour", self.wheel_rgb)
        else:
            for index, item in enumerate(self.items):
                if self._lamp_display_name(item["lamp"]) == target:
                    self.submit(index, "colour", self.wheel_rgb)
                    break

    # -----------------------------------------------------------------
    #  Interrupteurs sans fil Tuya (cloud, category « wxkg »)
    # -----------------------------------------------------------------
    def _cloud_button_inventory(self):
        """Liste les interrupteurs Tuya cloud (category « wxkg »)."""
        devices = core.cloud_devices(("wxkg",))
        return [{"name": d["name"], "device_id": d["id"], "type": "wxkg"}
                for d in devices]

    def _charger_boutons_configures(self):
        """Boutons actives dans la config UI (cle = device_id)."""
        return set(self.ui_config.get("enabled_buttons", []))

    @staticmethod
    def _normaliser_piece(nom):
        """Extrait la piece d'un nom (« interrupteur salon » -> « salon »)."""
        import re
        texte = str(nom or "").strip().lower()
        for mot in ("interrupteur", "ampoule", "lumiere", "lumière", "lantern"):
            texte = re.sub(r"\b" + mot + r"\b", "", texte)
        return re.sub(r"\s+", " ", texte).strip()

    def _demarrer_button_monitor(self):
        try:
            disponibles = self._cloud_button_inventory()
        except Exception as exc:
            self.events.put(("button_error", -1, erreurs.court(exc)))
            return
        boutons = [b for b in disponibles
                   if b["device_id"] in self._boutons_configures]
        if not boutons:
            return
        if self.button_monitor is not None:
            self.button_monitor.arreter()
        self.button_monitor = tuya_buttons.ButtonMonitor(
            boutons,
            on_event=lambda nom, did, action: self.events.put(("button", nom, (did, action))),
            on_error=lambda msg: self.events.put(("button_error", -1, msg)),
        )
        self.button_monitor.demarrer()

    def _actions_bouton(self, device_id):
        """Actions configurées, avec des valeurs sûres pour les anciens fichiers."""
        config = self.ui_config.get("button_actions", {}).get(device_id, {})
        actions = {}
        for event, _label in button_actions.EVENT_DEFINITIONS:
            valeur = config.get(event, button_actions.DEFAULT_ACTIONS[event])
            actions[event] = valeur if valeur in button_actions.ACTION_LABELS else "none"
        return actions

    def _indices_cible_bouton(self, bouton):
        """Trouve les lampes de la pièce choisie ou déduite du nom du bouton."""
        cible = self.ui_config.get("button_targets", {}).get(bouton["device_id"], "auto")
        if str(cible).casefold() not in ("", "auto"):
            return [index for index in range(len(self.items))
                    if str(self._room_for(index)).casefold() == str(cible).casefold()]
        piece = self._normaliser_piece(bouton["name"])
        indices = [index for index in range(len(self.items))
                   if self._normaliser_piece(self.items[index]["lamp"].get("name", "")) == piece]
        if not indices:
            indices = [index for index in range(len(self.items))
                       if self._normaliser_piece(self._room_for(index)) == piece]
        return indices

    def _executer_action_bouton(self, bouton, event):
        action = self._actions_bouton(bouton["device_id"]).get(event, "none")
        if action == "none":
            self.status_var.set("Action non configurée pour cet événement.")
            return
        if action == "off_all":
            self.apply_all("off")
            self.status_var.set("Extinction générale demandée.")
            return
        indices = self._indices_cible_bouton(bouton)
        if not indices:
            self.status_var.set("Aucune lampe trouvée pour la cible de cet interrupteur.")
            return
        duree = button_actions.duree_valide(self.ui_config.get("button_transition_seconds", 4.0))
        for index in indices:
            if action in ("on", "off", "toggle"):
                self.submit(index, action)
            elif action == "brightness_up":
                self.submit(index, "transition_brightness", ("up", duree))
            elif action == "brightness_down":
                self.submit(index, "transition_brightness", ("down", duree))
            elif action == "colour_gradient":
                self.submit(index, "transition_colour", (duree,))
        event_label = dict(button_actions.EVENT_DEFINITIONS).get(event, event)
        self.status_var.set("{} : {}".format(event_label, button_actions.label_action(action)))

    def _on_button_action(self, device_id, action, nom=None):
        """Applique la configuration de l'interrupteur dans le thread UI."""
        if action == "press":
            action = "long_press"
        if action not in dict(button_actions.EVENT_DEFINITIONS):
            return
        if nom is None:
            try:
                bouton = next((b for b in self._cloud_button_inventory()
                               if b["device_id"] == device_id), None)
            except Exception as exc:
                self.status_var.set("Interrupteur : {}".format(erreurs.court(exc)))
                return
        else:
            bouton = {"device_id": device_id, "name": nom}
        if bouton is not None:
            self._executer_action_bouton(bouton, action)

    def _drain_events(self):
        try:
            while True:
                kind, index, payload = self.events.get_nowait()
                if kind == "busy":
                    if index in self.cards:
                        self.cards[index].set_message("Commande en cours…")
                elif kind == "done":
                    result, command = payload
                    if index in self.cards:
                        self.cards[index].show_state(result)
                    if command == "status":
                        self.status_var.set("État actualisé")
                    elif command == "timer":
                        self.status_var.set("Minuteur envoyé")
                    else:
                        self.status_var.set("Commande envoyée")
                elif kind == "error":
                    detail = " ".join(str(payload).split()) or "erreur inconnue"
                    if index in self.cards:
                        self.cards[index].set_message(detail[:100])
                    self.status_var.set(detail)
                elif kind == "scan":
                    self.status_var.set("Recherche terminée · {} appareil(s) Tuya détecté(s)".format(len(payload)))
                    details = "\n".join(payload) if payload else "Aucun appareil Tuya annoncé sur le réseau local."
                    details += "\n\nLa recherche détecte les appareils présents; l’ajout au contrôle nécessite leur configuration locale Tuya."
                    messagebox.showinfo("Recherche Tuya", details, parent=self.root)
                elif kind == "scan_error":
                    self.status_var.set("Recherche réseau impossible : {}".format(erreurs.court(payload)))
                    messagebox.showerror("Recherche Tuya", erreurs.court(payload), parent=self.root)
                elif kind == "button":
                    nom, (device_id, action) = index, payload
                    self._on_button_action(device_id, action, nom)
                elif kind == "button_error":
                    self.status_var.set("Interrupteur : {}".format(payload))
        except queue.Empty:
            pass
        self.root.after(120, self._drain_events)

    def submit_room(self, command, args=()):
        indices = self.visible_indices if self.current_room.get() != "Toutes les pièces" else list(range(len(self.items)))
        for index in indices:
            self.submit(index, command, args)


class LightCard(tk.Frame):
    def __init__(self, app, parent, index, item):
        super().__init__(parent, bg=BG, bd=0, highlightthickness=0)
        self.app = app
        self.index = index
        self.item = item
        self.brightness = tk.IntVar(value=item["brightness"])
        self.temperature = tk.IntVar(value=item["temperature"])
        self._updating = False
        self._brightness_after = None
        self._temperature_after = None

        self.surface = RoundedPanel(self, fill=PANEL, pad=20, radius=25)
        self.surface.pack(fill="x")
        body = self.surface.content

        header = tk.Frame(body, bg=PANEL)
        header.pack(fill="x")
        self.header = header
        accents = (("#e7eaff", "#6571f5"), ("#def4ef", "#39a997"), ("#fff0d6", "#e3a842"))
        halo, bulb = accents[index % len(accents)]
        lamp_icon = tk.Canvas(header, width=42, height=42, bg=PANEL, highlightthickness=0, bd=0)
        lamp_icon.pack(side="left", padx=(0, 12))
        lamp_icon.create_oval(2, 2, 40, 40, fill=halo, outline="")
        lamp_icon.create_oval(13, 9, 29, 26, fill=bulb, outline="")
        lamp_icon.create_polygon(14, 21, 28, 21, 25, 30, 17, 30, fill=bulb, outline="")
        lamp_icon.create_line(18, 33, 24, 33, fill=bulb, width=2)
        lamp_icon.create_line(19, 36, 23, 36, fill=bulb, width=2)
        title_block = tk.Frame(header, bg=PANEL)
        title_block.pack(side="left", fill="x", expand=True)
        tk.Label(title_block, text="LUMINAIRE  /  {:02d}".format(index + 1), bg=PANEL, fg=ACCENT,
                 font=("Consolas", 8, "bold")).pack(anchor="w")
        self.title_label = tk.Label(title_block, text=app._lamp_display_name(item["lamp"]), bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 14), justify="left", anchor="w")
        self.title_label.pack(anchor="w", pady=(2, 0))
        self.state_label = tk.Label(title_block, text="●  Connexion…", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.state_label.pack(anchor="w", pady=(3, 0))
        self.power_button = PillButton(header, "Allumer", self.toggle, variant="accent", width=104)
        self.power_button.pack(side="right")

        controls = tk.Frame(body, bg=PANEL)
        controls.pack(fill="x", pady=(15, 6))
        self._slider(controls, "Luminosité", self.brightness, 0, self._brightness_changed, 0)
        self._slider(controls, "Température", self.temperature, 1, self._temperature_changed, 1)

        actions = tk.Frame(body, bg=PANEL)
        actions.pack(fill="x", pady=(10, 0))
        self.preset_row = tk.Frame(actions, bg=PANEL)
        for text, command, width in (("Travail", "travail", 72), ("Normal", "normal", 70), ("Pause", "pause", 64)):
            PillButton(self.preset_row, text, lambda c=command: self._send(c), variant="quiet", width=width).pack(side="left", padx=(0, 6))

        self.mode_button = ttk.Menubutton(actions, text="Modes  ▾")
        mode_menu = tk.Menu(self.mode_button, tearoff=False, bg=PANEL, fg=TEXT, activebackground=ACCENT_DARK, activeforeground=TEXT)
        for label, command in (("Travail", "travail"), ("Normal", "normal"), ("Pause", "pause")):
            mode_menu.add_command(label=label, command=lambda c=command: self._send(c))
        self.mode_button.configure(menu=mode_menu)

        self.more_button = ttk.Menubutton(actions, text="Plus  ▾")
        more_menu = tk.Menu(self.more_button, tearoff=False, bg=PANEL, fg=TEXT, activebackground=ACCENT_DARK, activeforeground=TEXT)
        more_menu.add_command(label="Mode musique", command=lambda: self._send("music"))
        timer_menu = tk.Menu(more_menu, tearoff=False, bg=PANEL, fg=TEXT, activebackground=ACCENT_DARK, activeforeground=TEXT)
        for label, seconds in (("30 minutes", 1800), ("1 heure", 3600), ("2 heures", 7200), ("4 heures", 14400)):
            timer_menu.add_command(label=label, command=lambda value=seconds: self._send("timer", (value,)))
        more_menu.add_cascade(label="Minuteur", menu=timer_menu)
        more_menu.add_separator()
        more_menu.add_command(label="Supprimer cette lumière", command=self._supprimer)
        self.more_button.configure(menu=more_menu)
        self.more_button.pack(side="right")
        self.preset_row.pack(side="left")
        self.bind("<Configure>", self._adapt_card_actions)

    def _adapt_card_actions(self, event):
        if event.widget is not self or not hasattr(self, "preset_row"):
            return
        self.title_label.configure(wraplength=max(140, event.width - 160))
        narrow = event.width < 440
        if narrow:
            self.preset_row.pack_forget()
            self.mode_button.pack(side="left")
        else:
            self.mode_button.pack_forget()
            self.preset_row.pack(side="left")

    def _slider(self, parent, label, variable, row, callback, kind):
        block = tk.Frame(parent, bg=PANEL)
        block.grid(row=0, column=row, sticky="ew", padx=(0 if row == 0 else 20, 0))
        parent.grid_columnconfigure(row, weight=1)
        line = tk.Frame(block, bg=PANEL)
        line.pack(fill="x")
        tk.Label(line, text=label, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        value_label = tk.Label(line, text="{}%".format(variable.get()), bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 9))
        value_label.pack(side="right")
        scale = tk.Scale(block, from_=0, to=100, orient="horizontal", variable=variable, showvalue=False,
                         bg=PANEL, fg=TEXT, troughcolor="#e8edf5", activebackground="#80b7aa",
                         highlightthickness=0, bd=0, relief="flat", sliderrelief="flat", sliderlength=22, width=12,
                         command=lambda value: self._scale_changed(kind, value, value_label, callback))
        scale.pack(fill="x", pady=(3, 0))

    def _scale_changed(self, kind, value, label, callback):
        label.configure(text="{}%".format(int(float(value))))
        if self._updating:
            return
        attr = "_brightness_after" if kind == 0 else "_temperature_after"
        old = getattr(self, attr)
        if old:
            self.after_cancel(old)
        setattr(self, attr, self.after(500, callback))

    def _brightness_changed(self):
        self._send("brightness", (self.brightness.get(),))

    def _temperature_changed(self):
        self._send("temperature", (self.temperature.get(),))

    def _send(self, command, args=()):
        if self.app.linked.get():
            self.app.submit_room(command, args)
        else:
            self.app.submit(self.index, command, args)

    def _supprimer(self):
        self.app.supprimer_lumiere(self.index)

    def toggle(self):
        command = "off" if "Allumée" in self.state_label.cget("text") else "on"
        self._send(command)

    def show_state(self, state):
        self._updating = True
        self.brightness.set(state["brightness"])
        self.temperature.set(state["temperature"])
        self._updating = False
        if state["on"]:
            self.state_label.configure(text="●  Allumée · {}".format(state["mode"]), fg=ACCENT)
            self.power_button.set_text("Éteindre")
        else:
            self.state_label.configure(text="○  Éteinte", fg=MUTED)
            self.power_button.set_text("Allumer")

    def set_message(self, message):
        self.state_label.configure(text=message, fg=DANGER if "erreur" in message.lower() or "ligne" in message.lower() else MUTED)


if __name__ == "__main__":
    LightController()
