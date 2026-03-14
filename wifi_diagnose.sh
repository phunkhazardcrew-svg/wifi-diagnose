#!/bin/bash
# ============================================================
# WiFi-Diagnose-Logger — Offline-Verbindungsdiagnose
# Loggt ALLES was bei einem WLAN-Verbindungsversuch passiert
# ============================================================

LOGDIR="$HOME/Schreibtisch/Coding/wifi-diagnose/logs"
mkdir -p "$LOGDIR"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOGFILE="$LOGDIR/wifi_diag_${TIMESTAMP}.log"
LIVE_LOG="$LOGDIR/wifi_live.log"

# Farben
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ============================================================
# Logging-Funktionen
# ============================================================
log() {
    local msg="[$(date '+%H:%M:%S.%3N')] $1"
    echo "$msg" >> "$LOGFILE"
    echo -e "${CYAN}${msg}${NC}"
}

log_section() {
    echo "" >> "$LOGFILE"
    echo "================================================================" >> "$LOGFILE"
    echo "=== $1" >> "$LOGFILE"
    echo "=== $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOGFILE"
    echo "================================================================" >> "$LOGFILE"
    echo ""
    echo -e "${BOLD}${YELLOW}━━━ $1 ━━━${NC}"
}

log_data() {
    echo "$1" >> "$LOGFILE"
}

log_error() {
    local msg="[$(date '+%H:%M:%S.%3N')] ❌ $1"
    echo "$msg" >> "$LOGFILE"
    echo -e "${RED}${msg}${NC}"
}

log_ok() {
    local msg="[$(date '+%H:%M:%S.%3N')] ✓ $1"
    echo "$msg" >> "$LOGFILE"
    echo -e "${GREEN}${msg}${NC}"
}

# ============================================================
# Phase 1: Systeminfo sammeln (VOR dem Verbindungsversuch)
# ============================================================
collect_baseline() {
    log_section "PHASE 1: SYSTEM-BASELINE"

    log "WiFi-Interface:"
    iw dev 2>&1 | tee -a "$LOGFILE"

    log "NetworkManager Version:"
    nmcli --version 2>&1 | tee -a "$LOGFILE"

    log "Kernel WiFi-Treiber:"
    lspci -k 2>/dev/null | grep -A3 -i network | tee -a "$LOGFILE"
    lsmod | grep -iE "iwl|ath|rtl|bcm|mt76|cfg80211|mac80211" | tee -a "$LOGFILE"

    log "Aktueller Verbindungsstatus:"
    nmcli device status 2>&1 | tee -a "$LOGFILE"

    log "Gespeicherte Verbindungen:"
    nmcli connection show 2>&1 | tee -a "$LOGFILE"

    log "Alle sichtbaren Netzwerke:"
    nmcli device wifi list 2>&1 | tee -a "$LOGFILE"

    log "WiFi-Regulatory Domain:"
    iw reg get 2>&1 | tee -a "$LOGFILE"

    log "Aktuelle IP-Konfiguration:"
    ip addr show 2>&1 | tee -a "$LOGFILE"

    log "DNS-Konfiguration:"
    cat /etc/resolv.conf 2>&1 | tee -a "$LOGFILE"
    resolvectl status 2>&1 | head -30 | tee -a "$LOGFILE"

    log "Systemd-Dienste (WiFi-relevant):"
    systemctl is-active NetworkManager wpa_supplicant 2>&1 | tee -a "$LOGFILE"
}

# ============================================================
# Phase 2: Hintergrund-Logger starten
# ============================================================
BG_PIDS=()

start_background_loggers() {
    log_section "PHASE 2: HINTERGRUND-LOGGER STARTEN"

    # Journal/dmesg WiFi-Events live mitschneiden
    journalctl -f -u NetworkManager -u wpa_supplicant --no-pager \
        >> "$LOGDIR/journal_${TIMESTAMP}.log" 2>&1 &
    BG_PIDS+=($!)
    log_ok "Journal-Logger gestartet (PID: ${BG_PIDS[-1]})"

    # dmesg WiFi-Meldungen
    dmesg -w 2>/dev/null | grep -iE "wlo1|iwl|wifi|wlan|assoc|auth|deauth|disassoc|beacon|scan" \
        >> "$LOGDIR/dmesg_${TIMESTAMP}.log" 2>&1 &
    BG_PIDS+=($!)
    log_ok "dmesg-Logger gestartet (PID: ${BG_PIDS[-1]})"

    # nmcli monitor (Verbindungs-Events)
    nmcli monitor >> "$LOGDIR/nmcli_monitor_${TIMESTAMP}.log" 2>&1 &
    BG_PIDS+=($!)
    log_ok "nmcli-Monitor gestartet (PID: ${BG_PIDS[-1]})"

    # Periodischer Signal-Logger (alle 2 Sekunden)
    (
        while true; do
            echo "[$(date '+%H:%M:%S.%3N')] $(iwconfig wlo1 2>/dev/null | grep -E 'Signal|Bit Rate|Access Point|ESSID')" \
                >> "$LOGDIR/signal_${TIMESTAMP}.log"
            sleep 2
        done
    ) &
    BG_PIDS+=($!)
    log_ok "Signal-Logger gestartet (PID: ${BG_PIDS[-1]})"
}

stop_background_loggers() {
    log_section "HINTERGRUND-LOGGER STOPPEN"
    for pid in "${BG_PIDS[@]}"; do
        kill "$pid" 2>/dev/null
        log "Logger PID $pid gestoppt"
    done
}

# ============================================================
# Phase 3: Verbindungsversuch mit detailliertem Logging
# ============================================================
try_connect() {
    local SSID="$1"
    log_section "PHASE 3: VERBINDUNGSVERSUCH → '$SSID'"

    # Detaillierter Scan des Ziel-Netzwerks
    log "Detaillierter Scan fuer '$SSID':"
    nmcli device wifi rescan 2>&1 | tee -a "$LOGFILE"
    sleep 2
    nmcli -f ALL device wifi list 2>&1 | grep -i "$SSID" | tee -a "$LOGFILE"

    # iw scan Details
    log "iw scan Details:"
    sudo iw dev wlo1 scan 2>/dev/null | grep -A20 "SSID: $SSID" | tee -a "$LOGFILE"

    # Bestehende Verbindung trennen
    log "Aktuelle Verbindung trennen..."
    nmcli device disconnect wlo1 2>&1 | tee -a "$LOGFILE"
    sleep 2

    # Zeitstempel direkt vor Verbindungsversuch
    log ">>> VERBINDUNGSVERSUCH STARTET JETZT <<<"
    local CONNECT_START=$(date +%s%3N)

    # Verbindung aufbauen (mit Timeout)
    log "nmcli device wifi connect '$SSID' ..."
    CONNECT_OUTPUT=$(nmcli --wait 30 device wifi connect "$SSID" 2>&1)
    local CONNECT_END=$(date +%s%3N)
    local DURATION=$(( CONNECT_END - CONNECT_START ))

    echo "$CONNECT_OUTPUT" | tee -a "$LOGFILE"
    log "Verbindungsdauer: ${DURATION}ms"

    if echo "$CONNECT_OUTPUT" | grep -qi "erfolgreich\|successfully"; then
        log_ok "VERBINDUNG ERFOLGREICH in ${DURATION}ms"
        post_connect_check "$SSID"
    else
        log_error "VERBINDUNG FEHLGESCHLAGEN nach ${DURATION}ms"
        log_error "Ausgabe: $CONNECT_OUTPUT"
        diagnose_failure "$SSID"
    fi
}

# ============================================================
# Phase 4: Nach erfolgreicher Verbindung pruefen
# ============================================================
post_connect_check() {
    local SSID="$1"
    log_section "PHASE 4: POST-CONNECT CHECK"

    log "Verbindungsdetails:"
    nmcli device show wlo1 2>&1 | tee -a "$LOGFILE"

    log "IP-Adresse erhalten:"
    ip addr show wlo1 2>&1 | tee -a "$LOGFILE"

    log "DHCP-Lease:"
    nmcli connection show "$SSID" 2>/dev/null | grep -iE "IP4|DHCP|DNS|GATEWAY" | tee -a "$LOGFILE"

    log "Signal und Bitrate:"
    iwconfig wlo1 2>&1 | tee -a "$LOGFILE"

    log "Ping-Test (Gateway):"
    local GW=$(ip route | grep default | awk '{print $3}' | head -1)
    if [ -n "$GW" ]; then
        ping -c 3 -W 2 "$GW" 2>&1 | tee -a "$LOGFILE"
    else
        log_error "Kein Gateway gefunden!"
    fi

    log "DNS-Test:"
    host google.com 2>&1 | head -3 | tee -a "$LOGFILE"
}

# ============================================================
# Phase 5: Fehlerdiagnose bei fehlgeschlagener Verbindung
# ============================================================
diagnose_failure() {
    local SSID="$1"
    log_section "PHASE 5: FEHLERDIAGNOSE"

    log "NetworkManager-Log (letzte 50 Zeilen):"
    journalctl -u NetworkManager --no-pager -n 50 2>&1 | tee -a "$LOGFILE"

    log "wpa_supplicant-Log (letzte 50 Zeilen):"
    journalctl -u wpa_supplicant --no-pager -n 50 2>&1 | tee -a "$LOGFILE"

    log "dmesg WiFi-Meldungen (letzte 30):"
    dmesg 2>/dev/null | grep -iE "wlo1|iwl|wifi|wlan|assoc|auth|deauth" | tail -30 | tee -a "$LOGFILE"

    log "Verbindungsprofil-Details:"
    nmcli connection show "$SSID" 2>/dev/null | tee -a "$LOGFILE"

    log "WiFi-Interface Zustand:"
    iw dev wlo1 info 2>&1 | tee -a "$LOGFILE"
    iw dev wlo1 link 2>&1 | tee -a "$LOGFILE"

    log "rfkill Status:"
    rfkill list 2>&1 | tee -a "$LOGFILE"

    log "MAC-Randomisierung:"
    nmcli connection show "$SSID" 2>/dev/null | grep -i mac | tee -a "$LOGFILE"

    # Automatische Fehleranalyse
    log_section "AUTOMATISCHE ANALYSE"
    analyze_logs
}

# ============================================================
# Automatische Log-Analyse
# ============================================================
analyze_logs() {
    local ISSUES=0

    # Auth-Fehler suchen
    if journalctl -u NetworkManager --no-pager -n 100 2>/dev/null | grep -qi "auth.*fail\|wrong.*key\|password.*wrong\|4-way.*handshake.*fail"; then
        log_error "GEFUNDEN: Authentifizierungsfehler — Passwort falsch oder WPA-Handshake fehlgeschlagen"
        ISSUES=$((ISSUES+1))
    fi

    # DHCP-Fehler
    if journalctl -u NetworkManager --no-pager -n 100 2>/dev/null | grep -qi "dhcp.*fail\|no lease\|dhcp.*timeout"; then
        log_error "GEFUNDEN: DHCP-Fehler — Keine IP-Adresse vom Router erhalten"
        ISSUES=$((ISSUES+1))
    fi

    # Deauth/Disassoc
    if dmesg 2>/dev/null | tail -50 | grep -qi "deauth\|disassoc"; then
        log_error "GEFUNDEN: Deauthentifizierung/Disassoziation — Router weist Verbindung ab"
        ISSUES=$((ISSUES+1))
    fi

    # Treiber-Fehler
    if dmesg 2>/dev/null | tail -50 | grep -qi "firmware.*error\|iwl.*error\|microcode"; then
        log_error "GEFUNDEN: Treiber/Firmware-Fehler"
        ISSUES=$((ISSUES+1))
    fi

    # rfkill
    if rfkill list 2>/dev/null | grep -A1 "Wireless" | grep -qi "yes"; then
        log_error "GEFUNDEN: WiFi ist per rfkill blockiert!"
        ISSUES=$((ISSUES+1))
    fi

    # MAC-Filter
    if journalctl -u NetworkManager --no-pager -n 100 2>/dev/null | grep -qi "assoc.*denied\|assoc.*reject"; then
        log_error "GEFUNDEN: Assoziation verweigert — moeglicherweise MAC-Filter am Router"
        ISSUES=$((ISSUES+1))
    fi

    # Kanal/Frequenz-Problem
    if iw reg get 2>/dev/null | grep -q "DFS"; then
        log "HINWEIS: DFS-Kanaele aktiv — 5GHz koennte durch Radar-Erkennung blockiert sein"
    fi

    if [ $ISSUES -eq 0 ]; then
        log "Keine offensichtlichen Fehler in den Logs gefunden."
        log "Moeglicherweise: Timeout, schwaches Signal, oder Router-seitiges Problem."
    else
        log "$ISSUES Problem(e) in den Logs gefunden — siehe Details oben."
    fi
}

# ============================================================
# Zusammenfassung generieren
# ============================================================
generate_summary() {
    log_section "ZUSAMMENFASSUNG"

    local SUMMARY="$LOGDIR/ZUSAMMENFASSUNG_${TIMESTAMP}.txt"
    cat > "$SUMMARY" << SUMEOF
================================================================
WiFi-Diagnose Zusammenfassung
Datum: $(date '+%Y-%m-%d %H:%M:%S')
================================================================

ZIEL-NETZWERK: $TARGET_SSID
ERGEBNIS: $(grep -c "ERFOLGREICH" "$LOGFILE" > /dev/null && echo "VERBUNDEN" || echo "FEHLGESCHLAGEN")

ERZEUGTE LOG-DATEIEN:
  Haupt-Log:    $LOGFILE
  Journal:      $LOGDIR/journal_${TIMESTAMP}.log
  dmesg:        $LOGDIR/dmesg_${TIMESTAMP}.log
  nmcli-Events: $LOGDIR/nmcli_monitor_${TIMESTAMP}.log
  Signal-Log:   $LOGDIR/signal_${TIMESTAMP}.log

GEFUNDENE PROBLEME:
$(grep "GEFUNDEN:" "$LOGFILE" 2>/dev/null || echo "  Keine automatisch erkannten Probleme")

NAECHSTE SCHRITTE:
  1. Log-Dateien oben pruefen fuer Details
  2. Bei Auth-Fehler: Passwort in NetworkManager pruefen
  3. Bei DHCP-Fehler: Router-DHCP-Pool pruefen
  4. Bei Deauth: MAC-Filter am Router pruefen
  5. Bei Treiber-Fehler: sudo dmesg | grep iwl

================================================================
SUMEOF

    cat "$SUMMARY" | tee -a "$LOGFILE"
    echo ""
    echo -e "${GREEN}${BOLD}Alle Logs gespeichert in: $LOGDIR/${NC}"
}

# ============================================================
# Cleanup bei Abbruch
# ============================================================
cleanup() {
    echo ""
    log "Abbruch erkannt — raeume auf..."
    stop_background_loggers
    generate_summary
    exit 0
}
trap cleanup SIGINT SIGTERM

# ============================================================
# HAUPTPROGRAMM
# ============================================================
clear
echo -e "${BOLD}${CYAN}"
echo "╔══════════════════════════════════════════════════╗"
echo "║       WiFi-Diagnose-Logger v1.0                 ║"
echo "║       Offline-Verbindungsanalyse                ║"
echo "╚══════════════════════════════════════════════════╝"
echo -e "${NC}"
echo ""
echo "Verfuegbare Ziel-Netzwerke:"
echo -e "  ${BOLD}1${NC}) Denhof 2,4G"
echo -e "  ${BOLD}2${NC}) Denhof 5G"
echo -e "  ${BOLD}3${NC}) Beide nacheinander testen"
echo ""
read -p "Auswahl [1/2/3]: " CHOICE

case "$CHOICE" in
    1) TARGETS=("Denhof 2,4G") ;;
    2) TARGETS=("Denhof 5G") ;;
    3) TARGETS=("Denhof 2,4G" "Denhof 5G") ;;
    *) echo "Ungueltige Auswahl"; exit 1 ;;
esac

TARGET_SSID="${TARGETS[*]}"

log "Diagnose gestartet fuer: ${TARGETS[*]}"
log "Log-Datei: $LOGFILE"
echo ""

# Ausfuehren
collect_baseline
start_background_loggers

for SSID in "${TARGETS[@]}"; do
    try_connect "$SSID"
    echo ""
    sleep 3
done

# Warten und weiter loggen
echo ""
echo -e "${YELLOW}Logger laufen noch 15 Sekunden weiter fuer Nachbeben...${NC}"
sleep 15

stop_background_loggers
generate_summary

echo ""
echo -e "${BOLD}Fertig! Druecke Enter zum Beenden.${NC}"
read
