#!/usr/bin/env python3
"""
WiFi-Diagnose-Logger v2.0 — GUI Edition
Offline-Verbindungsanalyse für Denhof 2,4G / 5G
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import subprocess
import threading
import os
import signal
import time
from datetime import datetime
from pathlib import Path

# ============================================================
# Konfiguration
# ============================================================
LOGDIR = Path(__file__).parent / "logs"
LOGDIR.mkdir(exist_ok=True)
WIFI_INTERFACE = "wlo1"
TARGET_NETWORKS = ["Denhof 2,4G", "Denhof 5G"]

# ============================================================
# Dark Theme Farben
# ============================================================
BG = "#1a1a2e"
BG_DARK = "#16213e"
BG_CARD = "#0f3460"
FG = "#e0e0e0"
FG_DIM = "#8899aa"
ACCENT = "#00d4ff"
GREEN = "#00e676"
RED = "#ff5252"
YELLOW = "#ffd740"
ORANGE = "#ff9100"


class SudoDialog(tk.Toplevel):
    """Sudo-Passwort Dialog"""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Authentifizierung")
        self.password = None
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        # Zentrieren
        w, h = 380, 200
        x = parent.winfo_x() + (parent.winfo_width() - w) // 2
        y = parent.winfo_y() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

        # Icon
        lbl_icon = tk.Label(self, text="🔐", font=("Arial", 28), bg=BG, fg=ACCENT)
        lbl_icon.pack(pady=(15, 5))

        lbl = tk.Label(self, text="Sudo-Passwort fuer WiFi-Diagnose:",
                       font=("Arial", 11), bg=BG, fg=FG)
        lbl.pack(pady=(0, 8))

        self.entry = tk.Entry(self, show="●", font=("Arial", 13), width=28,
                              bg=BG_DARK, fg=FG, insertbackground=ACCENT,
                              relief="flat", borderwidth=2)
        self.entry.pack(pady=5, ipady=4)
        self.entry.focus_set()
        self.entry.bind("<Return>", self._on_ok)

        btn_frame = tk.Frame(self, bg=BG)
        btn_frame.pack(pady=12)

        btn_ok = tk.Button(btn_frame, text="OK", width=12, font=("Arial", 10, "bold"),
                           bg=ACCENT, fg=BG_DARK, activebackground="#00b0dd",
                           relief="flat", command=self._on_ok, cursor="hand2")
        btn_ok.pack(side="left", padx=6)

        btn_cancel = tk.Button(btn_frame, text="Abbrechen", width=12, font=("Arial", 10),
                               bg=BG_CARD, fg=FG, activebackground=BG_DARK,
                               relief="flat", command=self._on_cancel, cursor="hand2")
        btn_cancel.pack(side="left", padx=6)

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

    def _on_ok(self, event=None):
        self.password = self.entry.get()
        self.destroy()

    def _on_cancel(self):
        self.password = None
        self.destroy()


class WifiDiagnoseGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("WiFi-Diagnose-Logger v2.0")
        self.root.configure(bg=BG)
        self.root.geometry("900x700")
        self.root.minsize(750, 550)

        self.sudo_password = None
        self.bg_processes = []
        self.running = False
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.logfile = LOGDIR / f"wifi_diag_{self.timestamp}.log"

        self._build_gui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ============================================================
    # GUI aufbauen
    # ============================================================
    def _build_gui(self):
        # Header
        header = tk.Frame(self.root, bg=BG_DARK, height=60)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(header, text="📡  WiFi-Diagnose-Logger",
                 font=("Arial", 16, "bold"), bg=BG_DARK, fg=ACCENT).pack(side="left", padx=15, pady=12)

        self.status_label = tk.Label(header, text="● Bereit", font=("Arial", 11),
                                     bg=BG_DARK, fg=GREEN)
        self.status_label.pack(side="right", padx=15)

        # Netzwerk-Auswahl
        ctrl_frame = tk.Frame(self.root, bg=BG, pady=10)
        ctrl_frame.pack(fill="x", padx=15)

        tk.Label(ctrl_frame, text="Ziel-Netzwerk:", font=("Arial", 11, "bold"),
                 bg=BG, fg=FG).pack(side="left", padx=(0, 10))

        self.network_var = tk.StringVar(value="both")

        for text, val in [("Denhof 2,4G", "2.4"), ("Denhof 5G", "5"), ("Beide testen", "both")]:
            rb = tk.Radiobutton(ctrl_frame, text=text, variable=self.network_var, value=val,
                                font=("Arial", 10), bg=BG, fg=FG, selectcolor=BG_CARD,
                                activebackground=BG, activeforeground=ACCENT,
                                highlightthickness=0)
            rb.pack(side="left", padx=8)

        # Buttons
        btn_frame = tk.Frame(self.root, bg=BG)
        btn_frame.pack(fill="x", padx=15, pady=(0, 8))

        self.btn_start = tk.Button(btn_frame, text="▶  Diagnose starten", font=("Arial", 12, "bold"),
                                   bg=ACCENT, fg=BG_DARK, activebackground="#00b0dd",
                                   relief="flat", padx=20, pady=6, cursor="hand2",
                                   command=self._start_diagnose)
        self.btn_start.pack(side="left", padx=(0, 8))

        self.btn_scan = tk.Button(btn_frame, text="🔍 Netzwerke scannen", font=("Arial", 10),
                                  bg=BG_CARD, fg=FG, activebackground=BG_DARK,
                                  relief="flat", padx=14, pady=6, cursor="hand2",
                                  command=self._scan_networks)
        self.btn_scan.pack(side="left", padx=4)

        self.btn_stop = tk.Button(btn_frame, text="⏹  Stoppen", font=("Arial", 10),
                                  bg=RED, fg="white", activebackground="#cc0000",
                                  relief="flat", padx=14, pady=6, cursor="hand2",
                                  command=self._stop_diagnose, state="disabled")
        self.btn_stop.pack(side="left", padx=4)

        self.btn_logs = tk.Button(btn_frame, text="📂 Logs oeffnen", font=("Arial", 10),
                                  bg=BG_CARD, fg=FG, activebackground=BG_DARK,
                                  relief="flat", padx=14, pady=6, cursor="hand2",
                                  command=lambda: subprocess.Popen(["xdg-open", str(LOGDIR)]))
        self.btn_logs.pack(side="right")

        # Progress
        self.progress = ttk.Progressbar(self.root, mode="determinate", length=400)
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TProgressbar", troughcolor=BG_DARK, background=ACCENT,
                         darkcolor=ACCENT, lightcolor=ACCENT, bordercolor=BG_DARK)
        self.progress.pack(fill="x", padx=15, pady=(0, 5))

        # Log-Ausgabe
        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self.log_text = scrolledtext.ScrolledText(
            log_frame, font=("Cascadia Code", 9), bg="#0a0a1a", fg=FG,
            insertbackground=ACCENT, relief="flat", borderwidth=0,
            wrap="word", state="disabled"
        )
        self.log_text.pack(fill="both", expand=True)

        # Tags fuer farbige Ausgabe
        self.log_text.tag_configure("info", foreground=ACCENT)
        self.log_text.tag_configure("ok", foreground=GREEN)
        self.log_text.tag_configure("error", foreground=RED)
        self.log_text.tag_configure("warn", foreground=YELLOW)
        self.log_text.tag_configure("section", foreground=ORANGE, font=("Cascadia Code", 10, "bold"))
        self.log_text.tag_configure("dim", foreground=FG_DIM)

        # Ergebnis-Leiste
        self.result_frame = tk.Frame(self.root, bg=BG_DARK, height=35)
        self.result_frame.pack(fill="x")
        self.result_frame.pack_propagate(False)
        self.result_label = tk.Label(self.result_frame, text="", font=("Arial", 10),
                                     bg=BG_DARK, fg=FG_DIM)
        self.result_label.pack(side="left", padx=15, pady=6)

    # ============================================================
    # Logging
    # ============================================================
    def log(self, msg, tag="info"):
        ts = datetime.now().strftime("%H:%M:%S.") + f"{datetime.now().microsecond // 1000:03d}"
        line = f"[{ts}] {msg}\n"
        # In Datei
        with open(self.logfile, "a") as f:
            f.write(line)
        # In GUI
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line, tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def log_section(self, title):
        sep = "═" * 60
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"\n{sep}\n", "dim")
        self.log_text.insert("end", f"  {title}\n", "section")
        self.log_text.insert("end", f"{sep}\n", "dim")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        with open(self.logfile, "a") as f:
            f.write(f"\n{'=' * 60}\n=== {title}\n{'=' * 60}\n")

    def set_status(self, text, color=GREEN):
        self.status_label.config(text=f"● {text}", fg=color)

    def set_result(self, text, color=FG):
        self.result_label.config(text=text, fg=color)

    # ============================================================
    # Sudo-Kommandos
    # ============================================================
    def _get_sudo(self):
        if self.sudo_password:
            return self.sudo_password
        dlg = SudoDialog(self.root)
        self.root.wait_window(dlg)
        if dlg.password is None:
            return None
        # Testen
        result = subprocess.run(
            ["sudo", "-S", "echo", "ok"],
            input=dlg.password + "\n", capture_output=True, text=True, timeout=5
        )
        if "ok" in result.stdout:
            self.sudo_password = dlg.password
            return self.sudo_password
        else:
            messagebox.showerror("Fehler", "Falsches Passwort!")
            return None

    def run_cmd(self, cmd, sudo=False, timeout=30):
        """Kommando ausfuehren, Ausgabe zurueckgeben"""
        try:
            if sudo and self.sudo_password:
                full_cmd = f"echo '{self.sudo_password}' | sudo -S {cmd}"
                result = subprocess.run(full_cmd, shell=True, capture_output=True,
                                        text=True, timeout=timeout)
            else:
                result = subprocess.run(cmd, shell=True, capture_output=True,
                                        text=True, timeout=timeout)
            output = result.stdout + result.stderr
            # Passwort aus Output filtern
            output = output.replace(self.sudo_password, "***") if self.sudo_password else output
            return output.strip()
        except subprocess.TimeoutExpired:
            return "[TIMEOUT]"
        except Exception as e:
            return f"[FEHLER: {e}]"

    # ============================================================
    # Netzwerk-Scan
    # ============================================================
    def _scan_networks(self):
        def do_scan():
            self.set_status("Scanne...", YELLOW)
            self.log_section("NETZWERK-SCAN")
            self.log("Scanne verfuegbare WiFi-Netzwerke...")

            output = self.run_cmd("nmcli device wifi rescan 2>/dev/null; sleep 2; nmcli device wifi list")
            for line in output.split("\n"):
                if "Denhof" in line:
                    self.log(line, "ok")
                else:
                    self.log(line, "dim")

            self.set_status("Bereit", GREEN)

        threading.Thread(target=do_scan, daemon=True).start()

    # ============================================================
    # Diagnose starten
    # ============================================================
    def _start_diagnose(self):
        pw = self._get_sudo()
        if not pw:
            return

        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.progress["value"] = 0

        choice = self.network_var.get()
        if choice == "2.4":
            targets = ["Denhof 2,4G"]
        elif choice == "5":
            targets = ["Denhof 5G"]
        else:
            targets = ["Denhof 2,4G", "Denhof 5G"]

        threading.Thread(target=self._run_diagnose, args=(targets,), daemon=True).start()

    def _stop_diagnose(self):
        self.running = False
        self.set_status("Gestoppt", RED)
        self._kill_bg_processes()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _kill_bg_processes(self):
        for p in self.bg_processes:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        self.bg_processes.clear()

    # ============================================================
    # Diagnose-Ablauf
    # ============================================================
    def _run_diagnose(self, targets):
        total_steps = 5 + len(targets) * 3
        step = 0

        def advance(label):
            nonlocal step
            step += 1
            pct = int(step / total_steps * 100)
            self.progress["value"] = pct
            self.set_status(label, YELLOW)

        try:
            # Phase 1: Baseline
            if not self.running:
                return
            advance("Baseline sammeln...")
            self._collect_baseline()

            # Phase 2: Hintergrund-Logger
            if not self.running:
                return
            advance("Logger starten...")
            self._start_bg_loggers()

            # Phase 3: Verbindungsversuche
            results = {}
            for ssid in targets:
                if not self.running:
                    return

                advance(f"Verbinde: {ssid}...")
                success, duration = self._try_connect(ssid)
                results[ssid] = (success, duration)

                if success and self.running:
                    advance(f"Post-Check: {ssid}...")
                    self._post_connect_check(ssid)
                elif self.running:
                    advance(f"Fehleranalyse: {ssid}...")
                    self._diagnose_failure(ssid)

                advance(f"{ssid} abgeschlossen")
                time.sleep(2)

            # Phase 4: Nachloggen
            if self.running:
                advance("Nachloggen (10s)...")
                self.log("Logger laufen noch 10 Sekunden weiter...", "dim")
                time.sleep(10)

            # Phase 5: Zusammenfassung
            advance("Zusammenfassung...")
            self._kill_bg_processes()
            self._generate_summary(results)

            # Fertig
            self.progress["value"] = 100
            self.set_status("Fertig!", GREEN)
            self.set_result(f"Log gespeichert: {self.logfile.name}", ACCENT)

        except Exception as e:
            self.log(f"Unerwarteter Fehler: {e}", "error")
            self.set_status("Fehler!", RED)
        finally:
            self.running = False
            self._kill_bg_processes()
            self.root.after(0, lambda: self.btn_start.config(state="normal"))
            self.root.after(0, lambda: self.btn_stop.config(state="disabled"))

    # ============================================================
    # Phase 1: System-Baseline
    # ============================================================
    def _collect_baseline(self):
        self.log_section("PHASE 1: SYSTEM-BASELINE")

        checks = [
            ("WiFi-Interface", "iw dev", False),
            ("Kernel WiFi-Treiber", "lspci -k 2>/dev/null | grep -A3 -i network", False),
            ("Geladene WiFi-Module", "lsmod | grep -iE 'iwl|ath|rtl|bcm|cfg80211|mac80211'", False),
            ("Aktueller Status", "nmcli device status", False),
            ("Gespeicherte Verbindungen", "nmcli connection show", False),
            ("Sichtbare Netzwerke", "nmcli device wifi list", False),
            ("Regulatory Domain", "iw reg get 2>/dev/null", True),
            ("IP-Konfiguration", "ip addr show", False),
            ("rfkill Status", "rfkill list", False),
        ]

        for label, cmd, sudo in checks:
            if not self.running:
                return
            self.log(f"--- {label} ---", "info")
            output = self.run_cmd(cmd, sudo=sudo)
            for line in output.split("\n"):
                if "Denhof" in line:
                    self.log(f"  {line}", "ok")
                elif "fehler" in line.lower() or "error" in line.lower():
                    self.log(f"  {line}", "error")
                else:
                    self.log(f"  {line}", "dim")

    # ============================================================
    # Phase 2: Hintergrund-Logger
    # ============================================================
    def _start_bg_loggers(self):
        self.log_section("PHASE 2: HINTERGRUND-LOGGER")

        loggers = [
            ("Journal", f"journalctl -f -u NetworkManager -u wpa_supplicant --no-pager "
                        f"> '{LOGDIR}/journal_{self.timestamp}.log' 2>&1"),
            ("dmesg", f"dmesg -w 2>/dev/null | grep -iE 'wlo1|iwl|wifi|wlan|assoc|auth|deauth' "
                      f"> '{LOGDIR}/dmesg_{self.timestamp}.log' 2>&1"),
            ("nmcli-Monitor", f"nmcli monitor > '{LOGDIR}/nmcli_monitor_{self.timestamp}.log' 2>&1"),
        ]

        for name, cmd in loggers:
            try:
                if "sudo" in cmd or name in ("Journal", "dmesg"):
                    full_cmd = f"echo '{self.sudo_password}' | sudo -S bash -c \"{cmd}\""
                else:
                    full_cmd = cmd
                p = subprocess.Popen(full_cmd, shell=True, preexec_fn=os.setsid)
                self.bg_processes.append(p)
                self.log(f"{name}-Logger gestartet (PID: {p.pid})", "ok")
            except Exception as e:
                self.log(f"{name}-Logger Fehler: {e}", "error")

        # Signal-Logger (in Thread statt Prozess)
        def signal_logger():
            siglog = LOGDIR / f"signal_{self.timestamp}.log"
            while self.running:
                try:
                    out = self.run_cmd(f"iwconfig {WIFI_INTERFACE} 2>/dev/null | grep -E 'Signal|Bit Rate|ESSID'")
                    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                    with open(siglog, "a") as f:
                        f.write(f"[{ts}] {out}\n")
                except Exception:
                    pass
                time.sleep(2)

        threading.Thread(target=signal_logger, daemon=True).start()
        self.log("Signal-Logger gestartet (Thread)", "ok")

    # ============================================================
    # Phase 3: Verbindungsversuch
    # ============================================================
    def _try_connect(self, ssid):
        self.log_section(f"PHASE 3: VERBINDUNGSVERSUCH → {ssid}")

        # Rescan
        self.log("Netzwerk-Rescan...", "info")
        self.run_cmd("nmcli device wifi rescan 2>/dev/null")
        time.sleep(2)

        # Ziel-Netzwerk Details
        self.log(f"Details fuer '{ssid}':", "info")
        output = self.run_cmd(f"nmcli -f ALL device wifi list 2>/dev/null | head -1; "
                              f"nmcli -f ALL device wifi list 2>/dev/null | grep -i '{ssid}'")
        self.log(output, "dim")

        # iw scan
        self.log("iw scan Details:", "info")
        output = self.run_cmd(f"iw dev {WIFI_INTERFACE} scan 2>/dev/null | grep -A20 'SSID: {ssid}'", sudo=True)
        if output and "[" not in output[:5]:
            self.log(output, "dim")

        # Trennen
        self.log("Aktuelle Verbindung trennen...", "warn")
        self.run_cmd(f"nmcli device disconnect {WIFI_INTERFACE} 2>/dev/null")
        time.sleep(3)

        # Verbinden
        self.log(f">>> VERBINDUNGSVERSUCH STARTET: {ssid} <<<", "section")
        start_time = time.time()

        output = self.run_cmd(f"nmcli --wait 30 device wifi connect '{ssid}'", timeout=45)
        duration = int((time.time() - start_time) * 1000)

        self.log(f"Ausgabe: {output}", "info")
        self.log(f"Dauer: {duration}ms", "info")

        if "erfolgreich" in output.lower() or "successfully" in output.lower():
            self.log(f"VERBINDUNG ERFOLGREICH in {duration}ms!", "ok")
            return True, duration
        else:
            self.log(f"VERBINDUNG FEHLGESCHLAGEN nach {duration}ms", "error")
            return False, duration

    # ============================================================
    # Phase 4: Post-Connect
    # ============================================================
    def _post_connect_check(self, ssid):
        self.log_section(f"POST-CONNECT CHECK: {ssid}")

        checks = [
            ("Verbindungsdetails", f"nmcli device show {WIFI_INTERFACE}"),
            ("IP-Adresse", f"ip addr show {WIFI_INTERFACE}"),
            ("Signal/Bitrate", f"iwconfig {WIFI_INTERFACE} 2>/dev/null"),
            ("DHCP/DNS", f"nmcli connection show '{ssid}' 2>/dev/null | grep -iE 'IP4|DHCP|DNS|GATEWAY'"),
        ]

        for label, cmd in checks:
            self.log(f"--- {label} ---", "info")
            output = self.run_cmd(cmd)
            self.log(output, "dim")

        # Gateway-Ping
        self.log("--- Gateway-Ping ---", "info")
        gw = self.run_cmd("ip route | grep default | awk '{print $3}' | head -1")
        if gw and gw[0].isdigit():
            output = self.run_cmd(f"ping -c 3 -W 2 {gw}")
            if "0% packet loss" in output or "0 % Paketverlust" in output:
                self.log(f"Gateway {gw}: OK", "ok")
            else:
                self.log(f"Gateway {gw}: Paketverlust!\n{output}", "error")
        else:
            self.log("Kein Gateway gefunden!", "error")

    # ============================================================
    # Phase 5: Fehlerdiagnose
    # ============================================================
    def _diagnose_failure(self, ssid):
        self.log_section(f"FEHLERDIAGNOSE: {ssid}")

        # Logs sammeln
        sources = [
            ("NetworkManager-Log (letzte 60 Zeilen)",
             "journalctl -u NetworkManager --no-pager -n 60 2>/dev/null"),
            ("wpa_supplicant-Log (letzte 40 Zeilen)",
             "journalctl -u wpa_supplicant --no-pager -n 40 2>/dev/null"),
            ("dmesg WiFi (letzte 30)",
             "dmesg 2>/dev/null | grep -iE 'wlo1|iwl|wifi|wlan|assoc|auth|deauth|disassoc' | tail -30"),
            ("Interface-Zustand",
             f"iw dev {WIFI_INTERFACE} info 2>/dev/null; iw dev {WIFI_INTERFACE} link 2>/dev/null"),
            ("rfkill",
             "rfkill list"),
            ("Verbindungsprofil",
             f"nmcli connection show '{ssid}' 2>/dev/null | head -50"),
        ]

        for label, cmd in sources:
            if not self.running:
                return
            self.log(f"--- {label} ---", "info")
            output = self.run_cmd(cmd, sudo=True)
            for line in output.split("\n"):
                if any(w in line.lower() for w in ["error", "fail", "denied", "reject", "timeout", "deauth"]):
                    self.log(f"  {line}", "error")
                elif any(w in line.lower() for w in ["warn", "retry"]):
                    self.log(f"  {line}", "warn")
                else:
                    self.log(f"  {line}", "dim")

        # Automatische Analyse
        self.log_section("AUTOMATISCHE ANALYSE")
        self._analyze(ssid)

    def _analyze(self, ssid):
        issues = 0

        nm_log = self.run_cmd("journalctl -u NetworkManager --no-pager -n 100 2>/dev/null")
        dmesg_log = self.run_cmd("dmesg 2>/dev/null | tail -80", sudo=True)
        rfkill_out = self.run_cmd("rfkill list")

        checks = [
            (nm_log, r"auth.*fail|wrong.*key|password.*wrong|4-way.*handshake.*fail|key.*handshake",
             "AUTHENTIFIZIERUNG: Passwort falsch oder WPA-Handshake fehlgeschlagen\n"
             "  → Loesung: Verbindung loeschen und neu mit richtigem Passwort anlegen:\n"
             "    nmcli connection delete '{ssid}' && nmcli device wifi connect '{ssid}' password 'PASSWORT'"),
            (nm_log, r"dhcp.*fail|no.?lease|dhcp.*timeout|no.*address",
             "DHCP: Keine IP-Adresse vom Router erhalten\n"
             "  → Loesung: Router-DHCP-Pool pruefen, MAC-Filter am Router checken"),
            (dmesg_log, r"deauth|disassoc",
             "DEAUTH/DISASSOC: Router weist die Verbindung aktiv ab\n"
             "  → Loesung: MAC-Filter am Router, max. Clients erreicht, oder Kanal-Konflikt"),
            (dmesg_log, r"firmware.*error|iwl.*error|microcode|iwlwifi.*fail",
             "TREIBER/FIRMWARE: WiFi-Treiber oder Firmware-Fehler\n"
             "  → Loesung: sudo dmesg | grep iwl, ggf. linux-firmware Paket aktualisieren"),
            (rfkill_out, r"Soft blocked: yes|Hard blocked: yes",
             "RFKILL: WiFi ist blockiert (Hardware-Schalter oder Software)\n"
             "  → Loesung: rfkill unblock wifi"),
            (nm_log, r"assoc.*denied|assoc.*reject|association.*refused",
             "ASSOZIATION VERWEIGERT: Router lehnt die Verbindung ab\n"
             "  → Loesung: MAC-Filter, Kanalbreite, oder Sicherheitseinstellung am Router pruefen"),
            (nm_log, r"no.*suitable.*connection|no.*networks|not.*found",
             "NETZWERK NICHT GEFUNDEN: SSID nicht in Reichweite oder versteckt\n"
             "  → Loesung: Naeher zum Router, oder Hidden-SSID manuell konfigurieren"),
        ]

        import re
        for log_text, pattern, message in checks:
            if re.search(pattern, log_text, re.IGNORECASE):
                self.log(f"⚠ PROBLEM: {message}", "error")
                issues += 1

        # DFS-Check fuer 5GHz
        if "5G" in ssid:
            reg = self.run_cmd("iw reg get 2>/dev/null", sudo=True)
            if "DFS" in reg:
                self.log("HINWEIS: DFS-Kanaele aktiv — 5GHz kann durch Radar-Erkennung gestoert werden", "warn")

        if issues == 0:
            self.log("Keine automatisch erkennbaren Fehler in den Logs.", "warn")
            self.log("Moegliche Ursachen: Timeout, Router-seitiges Problem, falscher Kanal", "warn")
        else:
            self.log(f"\n{issues} Problem(e) gefunden — siehe Details oben.", "error")

    # ============================================================
    # Zusammenfassung
    # ============================================================
    def _generate_summary(self, results):
        self.log_section("ZUSAMMENFASSUNG")

        summary_file = LOGDIR / f"ZUSAMMENFASSUNG_{self.timestamp}.txt"
        lines = [
            "=" * 60,
            f"WiFi-Diagnose Zusammenfassung — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 60, "",
        ]

        for ssid, (success, duration) in results.items():
            status = "VERBUNDEN" if success else "FEHLGESCHLAGEN"
            color = "ok" if success else "error"
            line = f"  {ssid}: {status} ({duration}ms)"
            self.log(line, color)
            lines.append(line)

        lines += [
            "", "LOG-DATEIEN:",
            f"  Haupt-Log:    {self.logfile}",
            f"  Journal:      {LOGDIR}/journal_{self.timestamp}.log",
            f"  dmesg:        {LOGDIR}/dmesg_{self.timestamp}.log",
            f"  nmcli-Events: {LOGDIR}/nmcli_monitor_{self.timestamp}.log",
            f"  Signal-Log:   {LOGDIR}/signal_{self.timestamp}.log",
            "", "=" * 60,
        ]

        summary = "\n".join(lines)
        with open(summary_file, "w") as f:
            f.write(summary)

        self.log(f"\nAlle Logs in: {LOGDIR}/", "ok")
        self.log(f"Zusammenfassung: {summary_file.name}", "ok")

    # ============================================================
    # Cleanup
    # ============================================================
    def _on_close(self):
        self.running = False
        self._kill_bg_processes()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ============================================================
# Start
# ============================================================
if __name__ == "__main__":
    app = WifiDiagnoseGUI()
    app.run()
