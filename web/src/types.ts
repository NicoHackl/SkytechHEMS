/* Datenverträge zum Add-on. Sie spiegeln docs/api-referenz.md und
   docs/datenmodell.md wider — weicht der Server ab, wird hier nachgezogen und
   nicht mit `any` umgangen. Die deutschen Feldnamen sind Absicht (D-034): sie
   sind Datenvertrag zu bestehenden Anlagen und zum Energy Pilot. */

/** Gemeinsame Felder beider Gerätetypen. */
interface DeviceBase {
  id: string
  label: string | null
  priority: number
  eligible: boolean
  /** Woher die wirksamen Werte stammen: aus, Nutzer-Helfer oder Energy Pilot. */
  source: 'aus' | 'user' | 'ep'
  /** Je gelesener Entität: welcher Wert wirkt gerade, und warum nicht der aus HA. */
  entity_diagnostics: Record<string, EntityDiagnostic>
  /** false heißt „technisch nicht regelbar" — nicht dasselbe wie eligible: false. */
  runtime_active: boolean
  inactive_reasons: string[]
  /** Bereinigte Meldung des letzten fehlgeschlagenen Schreibversuchs. */
  write_error: string | null
}

/** Zwang (D-053): eine eigene Achse neben `eligible`. Ein Zwangsgerät läuft
    außerhalb des Pools — `force_active: true` bei `eligible: false` ist kein
    Widerspruch, sondern der Normalfall bei gesperrter Freigabe. */
interface ForceStatus {
  /** Roher Zustand des Helfers `ems_<prefix>_force`. */
  force_requested: boolean
  /** Wirksame Entscheidung: angefordert UND kein Sperrgrund. */
  force_active: boolean
  /** Warum ein angeforderter Zwang nicht wirkt; null, wenn er wirkt oder nicht angefordert ist. */
  force_blocked_reason: 'technische_freigabe' | 'runtime' | 'keine_leistung' | null
  /** D-060: Helfer `ems_<prefix>_aus_speicher_decken` — ein freigegebener
      Speicher darf die vom HEMS angeforderte Last überbrücken. */
  aus_speicher_decken: boolean
}

/** Ursache und Quelle eines gelesenen HA-States.
    `hems` (D-061): der Wert wurde im HEMS selbst eingegeben, weil der Helfer
    fehlt, ausgefallen oder ungültig ist. `internal` ist der Sicherheitsdefault. */
export interface EntityDiagnostic {
  role: string
  state: 'valid' | 'missing' | 'unavailable' | 'invalid' | 'write_failed'
  source: 'ha' | 'hems' | 'addon' | 'internal'
  /** Wirksamer Wert (D-061); fehlt bei Schreibzielen. */
  value?: boolean | number | string | null
}

export interface ControllableDevice extends DeviceBase, ForceStatus {
  charging_backend?: string
  charging_measurement_valid?: boolean
  type: 'controllable'
  /** Effektive, geklemmte Zwangsleistung in Watt; null, solange kein Zwang wirkt. */
  force_w: number | null
  actual_w: number
  /** Aktuell in HA stehender Sollwert, immer in Watt. */
  anforderung_current_w: number
  alloc_w: number
  new_w: number
  /** Effektiver Schutz = Sockel + Reserve + globaler Puffer, geklemmt. */
  schutz_w: number
  /** Roher Sockel, wie der Nutzer ihn gepflegt hat — nicht schutz_w. */
  geschuetzte_mindestleistung_w: number
  output_unit: 'watt' | 'ampere'
  /** Sperrgrund aus sensor.wallbox_provider_schnittstelle (D-070), sonst null. */
  geraet_sperrgrund?: string | null
  /* Nur bei output_unit === 'ampere' vorhanden: */
  current_phases?: number
  allowed_phases?: number[]
  voltage_l1?: number
  voltage_l2?: number
  voltage_l3?: number
  new_a?: number
  schutz_a?: number
  geschuetzte_mindestleistung_a?: number
  /** Nur solange die Phasenwechsel-Sperre läuft. */
  phase_lock_remaining_s?: number
}

export interface BinaryDevice extends DeviceBase, ForceStatus {
  type: 'binary'
  power_w: number
  /** Nur vorhanden, wenn `power_actual_entity` konfiguriert ist und der Sensor
      einen gültigen Wert liefert. Reine Datenquelle, keine Regelgröße. */
  power_actual_w?: number
  actual_on: boolean
  /** Vom EMS geschriebene Anforderung. Schalter an ohne Anforderung = Fremdsteuerung. */
  anforderung_an: boolean
  desired_on: boolean
  candidate_on: boolean
  final_on: boolean
  in_min_runtime: boolean
  switch_age_s: number
  min_runtime_s: number
  min_offtime_s: number
  /** null heißt „keine Abschaltverzögerung aktiv" — 0 heißt „läuft gerade ab". */
  off_delay_remaining_s: number | null
  on_delay_s: number
  /** null heißt „keine Einschaltverzögerung aktiv" — 0 heißt „läuft gerade ab". */
  on_delay_remaining_s: number | null
}

/** AC-gekoppelter Speicher. Einziges Gerät, das Leistung auch abgeben kann. */
export interface BatteryDevice extends DeviceBase {
  type: 'battery'
  /** Reihenfolge beim Entladen, unabhängig von priority (= Reihenfolge beim Laden). */
  entlade_prioritat: number
  /** false heißt: SoC- oder Leistungssensor liefert nichts — Speicher fällt aus der Regelung. */
  sensoren_gueltig: boolean
  /** false heißt: Die globale Hausleistungsbilanz liefert keinen brauchbaren Wert. */
  battery_residual_sensor_valid: boolean
  soc_prozent: number
  /** 0 heißt „nicht konfiguriert"; dann fehlt auch energie_kwh. */
  capacity_kwh: number
  energie_kwh?: number
  /** Vom Nutzer bzw. Energy Pilot gewünscht. */
  betriebsart: 'auto' | 'nur_laden' | 'nur_entladen' | 'standby'
  /** Was das HEMS diesen Zyklus tatsächlich schreibt. */
  betriebsart_effektiv: 'laden' | 'entladen' | 'standby'
  lade_ist_w: number
  entlade_ist_w: number
  /** Lade- und Entladeanteil des EINEN signierten Sollwerts, der in HA steht. */
  lade_anforderung_w: number
  entlade_anforderung_w: number
  new_lade_w: number
  new_entlade_w: number
  /** + laden / − entladen, so wie der Sollwert nach HA geschrieben wird. */
  netto_w: number
  /** Statischer available_*_w-Wert aus der Add-on-Konfiguration: die einzige
      physische Grenze. `0` sperrt die jeweilige Richtung bewusst. */
  max_ladeleistung_w: number
  max_entladeleistung_w: number
  lade_limit_gueltig: boolean
  entlade_limit_gueltig: boolean
  /** Derselbe Wert nach Freigaben und SoC-Grenzen. */
  lade_limit_w: number
  entlade_limit_w: number
  /** Optionale Ladestufen (D-056), gelesen bis zur ersten Lücke. */
  ladestufen: Ladestufe[]
  /** Nummer der Stufe, die gerade die Ladeleistung begrenzt; null = keine. */
  ladestufe_aktiv: number | null
  ladestufe_max_w: number | null
  /** Unvollständige Stufe, an der die Liste endete — spätere Stufen wirken nicht. */
  ladestufen_abbruch: LadestufenAbbruch | null
  /** Vom Controller zugeteilter Anteil am Hausdefizit. */
  hausdefizit_anteil_w: number
  /** Davon zur Überbrückung von Überschussverbrauchern (D-060). */
  verbraucher_anteil_w: number
  schutz_w: number
  geschuetzte_mindestleistung_w: number
  laden_erlaubt: boolean
  entladen_erlaubt: boolean
  /** D-060: darf freigegebene Überschussverbraucher überbrücken. */
  uberschussverbraucher_versorgen: boolean
  soc_min_prozent: number
  soc_max_prozent: number
  /** Ersetzen die entfallenen HA-Helfer; stehen in der Add-on-Konfiguration. */
  soc_max_hysteresis_percent: number
  direction_switch_delay_s: number
  umschaltsperre_rest_s: number
  /** Warum gerade nicht geladen wird. */
  lade_blockiert_grund: string | null
  /** Warum gerade nicht entladen wird. */
  entlade_blockiert_grund: string | null
  /** Grund auf Auflösungsebene: umschaltsperre oder totzone. */
  blockiert_grund: string | null
  /** Freigaben aus sensor.battery_provider_schnittstelle (D-069); ohne Provider immer true. */
  geraet_laden_freigegeben?: boolean
  geraet_entladen_freigegeben?: boolean
  geraet_sperrgruende?: string[]
}

/** Eine gültig gelesene Ladestufe; greift = aktiv und SoC ≥ Schwelle. */
export interface Ladestufe {
  n: number
  aktiv: boolean
  soc_prozent: number
  max_w: number
  greift: boolean
}

export interface LadestufenAbbruch {
  stufe: number
  entity: string
  state: 'missing' | 'unavailable' | 'invalid'
}

/** Geräteklasse Wallbox (D-073): Watt-Ladepunkt mit Ladeplan und Profil.
    Der Zwang entfällt; die Zwangsfelder stehen nur der Form halber auf false. */
export interface WallboxDevice extends Omit<ControllableDevice, 'type'> {
  type: 'wallbox'
  profil: 'ladepunkt' | 'fahrzeug'
  profil_gewaehlt: 'ladepunkt' | 'fahrzeug'
  /** null bei Anbindungen ohne EVMS. */
  zugang: 'nur_bekannte' | 'frei' | null
  ladeplan: 'ueberschuss' | 'schnell'
  /** Herkunft je Wert: helfer, hems, addon, intern oder evms. */
  quelle: Record<string, string>
  schnell_aus_speicher_decken: boolean
  zuordnung_art: 'fahrzeug' | 'gast' | 'keine' | null
  fahrzeugplatz: string | null
  fahrzeug_name: string | null
  mindestlaufzeit_s: number
  mindestauszeit_s: number
  /** null, solange der Schutz nicht läuft. */
  mindestlaufzeit_rest_s: number | null
  mindestauszeit_rest_s: number | null
  /** Warum gerade 0 W gelten; null bei positivem Sollwert. */
  grund: string | null
}

export type Device = ControllableDevice | BinaryDevice | BatteryDevice | WallboxDevice

export interface CycleStatus {
  timestamp: string
  ems_enabled: boolean
  global_mode: string
  hard_lockout: boolean
  residual_sensor_valid: boolean
  residual_w: number
  /** residual_w abzüglich der gemessenen Speicherentladung (netz_support_w). */
  residual_bereinigt_w: number
  /** Separate Hausleistungsbilanz für die Entladeplanung der AC-Speicher. */
  battery_residual_sensor_valid: boolean
  /** Negativ = Netzbezug/Unterdeckung, positiv = Einspeisung. */
  battery_residual_w: number
  /** battery_residual_w abzüglich der gemessenen AC-Entladung. */
  battery_residual_bereinigt_w: number
  /** "formula", wenn eine Formel (D-045) residual_w liefert, sonst "ha". */
  residual_source: 'ha' | 'formula'
  /** "formula", "ha", "addon" oder "internal" — siehe Resolve-Vertrag. */
  battery_residual_source: 'ha' | 'addon' | 'internal' | 'formula'
  /** Summe der gemessenen Entladeleistung aller Speicher. */
  netz_support_w: number
  /** Σ current_w — nur aus dem Pool angeforderte Last; Fremdsteuerung und Zwang gefiltert. */
  hems_last_w: number
  /** Σ gemessene_last_w — roher Messwert, Fremdsteuerung enthalten, Zwang gefiltert (D-053). */
  hems_last_gemessen_w: number
  /** Ungeklemmter Pool: positiv = Überschuss, negativ = Entladebedarf. */
  pool_roh_w: number
  pool_w: number
  /** Basis der Entladeplanung; weicht bei Fremdsteuerung von pool_roh_w ab. */
  entlade_basis_w: number
  /** Hausverbrauchs-Fehlbetrag, den die Speicher decken sollen. */
  hausdefizit_w: number
  /** Σ speicher_deckbare_last_w — HEMS-Last mit `aus_speicher_decken` (D-060). */
  speicher_deckbar_w: number
  /** Fehlbetrag der freigegebenen Überschussverbraucher; nur mit Speicher, sonst 0. */
  verbraucherdefizit_w: number
  current_deficit_w: number
  binary_immediate_off: boolean
  binary_total_w: number
  /** false: der gemeldete Modus ist global nicht aktiviert — Zyklus sicher inaktiv. */
  global_mode_configured: boolean
  available_modes: string[]
  /** Geltungsbereich der geschützten Mindestleistung im aktuellen Zyklus. */
  protected_minimum_scope: string
  devices: Device[]
  /** Beim Start übersprungene Einträge — ohne erfundene Ist-, SoC- oder Schaltwerte. */
  inactive_devices: InactiveDeviceIssue[]
  /** Geräte-IDs, die diesen Zyklus technisch nicht regelbar waren. */
  devices_inactive_runtime: string[]
  /** D-061: Ursache, Quelle und wirksamer Wert der globalen Helfer. */
  global_entity_diagnostics?: Record<string, EntityDiagnostic>
}

export interface StatusResponse {
  status: CycleStatus | Record<string, never>
  /** Bereits als TT.MM.JJJJ hh:mm:ss in Berliner Zeit (eiserne Regel 9). */
  last_cycle_at: string
  cycle_count: number
  error: string
  interval_s: number
  /** Je Prozessstart neu. Erst eine ANDERE Kennung heißt „Neustart fertig". */
  instance_id: string
  /** Notabschaltung (D-059). Neben `status`, weil bei aktiver Notabschaltung
      kein Regelzyklus läuft und `status` der letzte Stand davor bleibt. */
  emergency: EmergencyStatus
}

export type EmergencyConditionState = 'met' | 'not_met' | 'invalid'

/** Ergebnis einer Bedingungsprüfung — im Status und von POST api/emergency/test. */
export interface EmergencyCondition {
  state: EmergencyConditionState
  /** Roher State der Entität; null, wenn es sie nicht gibt oder HA nicht antwortet. */
  current: string | null
  reason: string
}

export interface EmergencyTrigger {
  entity: string
  operator: string
  operator_label: string
  value: string
  measured: string | null
}

export interface EmergencyStatus {
  configured: boolean
  /** Leer, wenn die gespeicherte Konfiguration gültig ist. */
  config_error: string
  condition_entity: string
  condition_operator: string
  condition_operator_label: string
  condition_value: string
  active: boolean
  /** Bereits als TT.MM.JJJJ hh:mm:ss in Berliner Zeit (eiserne Regel 9). */
  since: string
  since_iso: string
  trigger: EmergencyTrigger | null
  condition: EmergencyCondition | null
  can_acknowledge: boolean
  /** Warum gerade nicht quittiert werden kann; leer = erlaubt. */
  ack_block_reason: string
  /** Fehlgeschlagene Befehle, die je Zyklus wiederholt werden. */
  pending_ops: string[]
  file_error: string
  sensor_entity: string
}

/** Zustand einer HA-Entität, so wie /api/controls und /api/ep sie liefern. */
export interface HaEntity {
  state: string
  attributes: {
    unit_of_measurement?: string
    friendly_name?: string
    min?: number
    max?: number
    step?: number
    options?: string[]
    /* Attribute der Energy-Pilot-Sensoren: */
    label?: string
    valid_until?: string
    in_window?: boolean
    abweichungen?: string[]
    last_cycle_at?: string
    cycle_count?: number
    global_mode?: string
    error?: string
  }
  last_changed: string | null
}

export type HaEntities = Record<string, HaEntity>

export interface ControlItem {
  entity: string
  label: string
  /** Stabiler Schlüssel ohne Suffix-Raten. */
  key?: string
  kind?: 'bool' | 'number' | 'select' | 'auto'
  role?: string
  unit?: string
  planning_relevant?: boolean
  /** D-061: ohne HA-Helfer im HEMS einstellbar. Freigaben und Zwang nie. */
  internal_editable?: boolean
  /** Eingabegrenzen für den internen Wert — ohne Helfer fehlen dessen Attribute. */
  min?: number
  max?: number
  step?: number
  integer?: boolean
  options?: string[]
}

/** GET /api/internal_values (D-061). Schlüssel ist die entity_id. */
export interface InternalValues {
  values: Record<string, boolean | number | string>
  /** Leer, sonst warum die Datei unlesbar ist — dann wirken keine internen Werte. */
  file_error: string
}

export interface ControlGroup {
  /** Technische Geräte-ID; fehlt bei der Gruppe „Global". */
  name?: string
  label: string
  class?: DeviceClass
  entity_prefix?: string
  /** Vom HEMS geschriebene Anforderung. */
  request_entity?: string
  /** Nur beim Speicher: die zusätzlich geschriebene Betriebsart. */
  mode_entity?: string
  items: ControlItem[]
}

/* ---------------------------------------------------------------------------
   Konfiguration der Add-on-Optionen

   Spiegelt die Endpunkte aus docs/api-referenz.md#konfigurations-endpunkte.
   Die Feldnamen sind die der Add-on-Optionen und bleiben deshalb unverändert —
   sie sind Datenvertrag zur nativen Add-on-Seite.
   --------------------------------------------------------------------------- */

export type DeviceClass = 'controllable' | 'binary' | 'battery' | 'wallbox'

/** Ein Geräteeintrag im Entwurf. Klassenspezifische Felder sind optional,
    weil eine Liste alle drei Klassen gemischt trägt — verpflichtend sind sie
    trotzdem, und zwar je nach `class` (siehe docs/device_classes/). */
export interface ConfigDevice {
  name: string
  class: DeviceClass | ''
  label: string
  entity_prefix: string
  /** Kommagetrennt. Leer heißt „nur Energy Pilot" und ist gültig. */
  allowed_modes: string

  /* controllable */
  actual_power_entity?: string
  output_unit?: 'watt' | 'ampere'
  charging_backend?: '' | 'evms' | 'wallbox_provider' | 'automation'
  charging_feedback_timeout_s?: number | null
  phases?: string
  phase_switch_delay_s?: number | null
  voltage_l1_entity?: string
  voltage_l2_entity?: string
  voltage_l3_entity?: string
  /** In der zu `output_unit` passenden Einheit, nicht in Watt. */
  technical_minimum?: number | null
  technical_maximum?: number | null
  increase_delay_s?: number | null
  decrease_delay_s?: number | null
  maximum_step_change?: number | null
  minimum_step_change?: number | null

  /* binary (min_runtime_s/min_offtime_s auch wallbox) */
  switch_entity?: string
  power_actual_entity?: string
  /* Bereich „Energie“ (D-075): controllable, binary (Zähler) und wallbox (Kennzeichen) */
  energy_entity?: string
  energy_in_house?: boolean
  power_w?: number | null
  on_reserve_w?: number | null
  min_runtime_s?: number | null
  min_offtime_s?: number | null
  off_delay_s?: number | null
  on_delay_s?: number | null

  /* battery */
  soc_entity?: string
  charge_power_entity?: string
  discharge_power_entity?: string
  power_entity?: string
  power_sign?: 'positiv_laden' | 'positiv_entladen'
  available_charge_power_w?: number | null
  available_discharge_power_w?: number | null
  capacity_kwh?: number | null
  soc_max_hysteresis_percent?: number | null
  direction_switch_delay_s?: number | null
  /** Steckt die Leistung im Hausverbrauch-Sensor? Nur für die Grundlast (D-065). */
  tariff_in_house_load?: boolean
  /** Wirkungsgrade 0,5–1,0 für die Reichweite (D-065, P5), Standard 0,92. */
  tariff_efficiency_charge?: number | null
  tariff_efficiency_discharge?: number | null
  /** Lade-/Entladezähler in kWh oder Wh für Data Insight (Vertrag 0.3), nur Datenerhebung. */
  tariff_charge_energy_entity?: string
  tariff_discharge_energy_entity?: string

  /* Flow Card (D-046): reine Anzeige, ohne Wirkung auf die Regelung. */
  flow_show?: boolean
  flow_icon?: string
  flow_color?: string
  /** Dashboard-Ansicht, auf die ein Klick auf den Knoten springt. */
  flow_navigation?: string
}

/** Eine Zielzeile der Notabschaltung (D-059). Der Wert ist immer Text:
    „on"/„off", eine Option oder eine Zahl — je nach Domain der Entität. */
export interface EmergencyTarget {
  entity: string
  value: string
}

export type EmergencyTargetKind = 'on_off' | 'option' | 'number' | 'press' | 'run'

/** Eine Formel-Zeile (D-045): benannte HA-Entität für den Code darunter. */
export interface FormulaVariable {
  name: string
  entity: string
}

export interface ConfigOptions {
  interval_s: number
  log_level: string
  post_cycle_script: string
  residual_power_entity: string
  battery_residual_power_entity: string
  speicher_in_residual_enthalten: boolean
  /** Wo die geschützte Mindestleistung in der Leistungsverteilung wirkt. */
  protected_minimum_scope: string
  /** Kommagetrennte Teilmenge der normalen Regelmodi. */
  available_modes: string
  /** Formel-basierte Sensorwerte (D-045): liefert der Code einen gültigen Wert,
      ersetzt er die jeweilige Entität oben vollständig. Leer = keine Formel. */
  residual_formula_variables: FormulaVariable[]
  residual_formula_code: string
  battery_residual_formula_variables: FormulaVariable[]
  battery_residual_formula_code: string

  /* Notabschaltung (D-059). Leere Entität = aus. */
  emergency_condition_entity: string
  emergency_condition_operator: string
  emergency_condition_value: string
  emergency_targets: EmergencyTarget[]

  /* Flow Card (D-046): Anlagenwerte und Anzeigeoptionen der Lovelace-Karte.
     Die Geräteliste kennt die Karte bereits aus `devices`. */
  flow_publish: boolean
  flow_title: string
  flow_watt_threshold: number
  flow_animation: boolean
  flow_house_node: boolean
  /** CSS-Farbe des Rings um ein freigegebenes Gerät. Leer = weißer
      Standardwert der Karte. */
  flow_freigabe_ring_farbe: string
  flow_pv_power_entities: FlowEntityRow[]
  flow_pv_label: string
  flow_grid_power_entity: string
  flow_grid_power_sign: string
  flow_grid_import_entity: string
  flow_grid_export_entity: string
  flow_grid_label: string
  flow_house_power_entity: string
  flow_house_label: string
  flow_battery_label: string
  flow_battery_soc_entity: string
  flow_battery_power_entity: string
  flow_battery_power_sign: string
  flow_battery_charge_power_entity: string
  flow_battery_discharge_power_entity: string

  /* Navigationsziele je Knoten (D-049). Leer = More-Info-Dialog wie bisher. */
  flow_nav_pv: string
  flow_nav_grid: string
  flow_nav_house: string
  flow_nav_battery: string
  flow_nav_rest: string
  /** Dynamischer Strompreis (D-065): Datenerhebung und Anzeige, kein Regelpfad. */
  tariff_enabled: boolean
  tariff_price_entity: string
  /** `auto`, `15` oder `60`. */
  tariff_price_interval: string
  /** hh:mm, Berliner Zeit. */
  tariff_tomorrow_warning_time: string
  pv_today_entity: string
  pv_tomorrow_entity: string
  pv_today_remaining_entity: string
  pv_curve_entity: string
  pv_curve_attribute: string
  tariff_house_load_entity: string
  pv_actual_entity: string
  /* Netzanschluss und Energiezähler (Vertrag 0.3): nur Datenerhebung in Data Insight. */
  tariff_grid_power_entity: string
  tariff_grid_import_energy_entity: string
  tariff_grid_export_energy_entity: string
  pv_actual_energy_entity: string
  tariff_house_load_energy_entity: string
  /** `auto` oder Hostname des Add-ons Skytech Data Insight. */
  insight_host: string
  insight_port: number
  /** Secret: kommt immer leer. Leer senden = unverändert, `null` = entfernen. */
  insight_password: string | null

  devices: ConfigDevice[]
}

/** Eine PV-Zeile der Flow Card. Objektliste, weil das Add-on-Schema keine
    einfache Stringliste mit Formularunterstützung ausdrücken kann — und weil
    jede Zeile seit der Aufteilung ein zweites Feld trägt. */
export interface FlowEntityRow {
  entity: string
  /** Zählt die Zeile in die Erzeugungsleistung? Sonst erscheint sie nur als
      Aufschlüsselung am Knoten. Fehlt das Feld, gilt `true`. */
  in_summe?: boolean
}

/** Ein aufgelöster Verweis in der Vorschau: trägt er gerade oder nicht? */
export interface FlowReference {
  pfad: string
  entity: string
  state: string
  /** Bleibt bei unbrauchbarem Zustand `null` — nie `0`. */
  value: number | null
  valid: boolean
}

/** Eine Ansicht eines Dashboards, als Ziel wählbar. */
export interface FlowDashboardView {
  path: string
  title: string
}

export interface FlowDashboard {
  url_path: string
  title: string
  /** Leer bei Strategie- und YAML-Dashboards — dann sagt es eine Warnung. */
  views: FlowDashboardView[]
}

/** Antwort von `GET api/flow/dashboards`. Immer 200. */
export interface FlowDashboards {
  dashboards: FlowDashboard[]
  warnungen: string[]
}

/** Antwort von `GET api/flow/preview`. Immer 200, auch unvollständig. */
export interface FlowPreview {
  publish_enabled: boolean
  config_entity: string
  status_entity: string
  revision: string
  /** Leer, solange noch nie veröffentlicht wurde. */
  zuletzt_geschrieben: string
  config_payload: Record<string, unknown>
  status_payload: Record<string, unknown>
  aufgeloest: FlowReference[]
  warnungen: string[]
}

/** Ein Eintrag, der beim Start nicht instanziiert würde. */
export interface InactiveDeviceIssue {
  index: number
  name: string
  device_class: string
  label: string
  /** Feldname ohne Pfadpräfix → deutsche Meldung. */
  errors: Record<string, string>
}

/** Wertebereiche und Formular-Startwerte — eine Quelle für Server und UI. */
export interface ConfigSupported {
  modes: string[]
  special_modes: string[]
  device_classes: DeviceClass[]
  log_levels: string[]
  output_units: string[]
  charging_backends: string[]
  phases: string[]
  power_signs: string[]
  protected_minimum_scopes: string[]
  global_defaults: Record<string, string | number | boolean>
  /** Operatoren der Notabschaltung: gespeicherter Wert und Anzeige („>=" → „≥"). */
  emergency_operators: { value: string; label: string }[]
  /** Welche Art Wert eine Zielzeile je Domain trägt. */
  emergency_target_kinds: Record<string, EmergencyTargetKind>
  device_defaults: Record<DeviceClass, Record<string, number | null>>
}

export interface ConfigValidation {
  valid: boolean
  errors: string[]
  /** Feldpfad („devices[2].technical_maximum") → deutsche Meldung. */
  field_errors: Record<string, string>
  inactive_devices: InactiveDeviceIssue[]
}

export interface ConfigResponse extends ConfigValidation {
  options: ConfigOptions
  /** Hash der gespeicherten rohen Optionen — Schutz gegen Paralleländerung. */
  stored_revision: string
  /** Stand, mit dem der laufende Controller instanziiert wurde. */
  loaded_revision: string
  restart_required: boolean
  can_save: boolean
  can_restart: boolean
  supervisor_available: boolean
  supervisor_error: string
  instance_id: string
  supported: ConfigSupported
  /** Welche Secrets gespeichert sind; ihr Wert verlässt das Add-on nie. */
  secrets_set: Record<string, boolean>
}

/** Antwort auf Speichern, Neustart und Speichern-und-neu-starten. */
export interface ConfigSaveResult {
  stored_revision: string
  loaded_revision?: string
  restart_required?: boolean
  /** false bei „gespeichert, aber nicht neu gestartet". */
  restarting?: boolean
  instance_id?: string
  deactivation_failed?: string[]
  message?: string
}

/** Eintrag der Entitätssuche — bewusst ohne die vollständigen Attribute.
    Additiv nur, was ein Eingabefeld braucht, und nur, wenn die Entität es trägt. */
export interface EntityOption {
  entity_id: string
  domain: string
  state: string
  friendly_name: string
  options?: string[]
  min?: number
  max?: number
  step?: number
  unit?: string
}

/** Diagnose einer einzelnen Formel-Zeile im Testlauf (D-045). */
export interface FormulaVariableResult extends FormulaVariable {
  value: number | null
  valid: boolean
  state: 'valid' | 'missing' | 'unavailable' | 'invalid'
  source: 'ha' | 'addon' | 'internal'
}

/** Ergebnis von POST /api/config/sensors/test — immer 200, auch bei Fehler. */
export interface FormulaTestResult {
  valid: boolean
  value: number | null
  error: string | null
  error_line: number | null
  variables: FormulaVariableResult[]
}

/* Dynamischer Strompreis (D-065) – GET api/tariff/status */

export interface TariffSlot {
  /** TT.MM.JJJJ in Berliner Zeit. */
  tag: string
  /** hh:mm in Berliner Zeit. */
  von: string
  bis: string
  von_iso: string
  bis_iso: string
  /** €/kWh */
  preis: number
}

export interface TariffPrice {
  entity: string
  raster_einstellung: string
  raster_erkannt_min: number | null
  gueltig: boolean
  grund: string | null
  einheit: string | null
  raster_min?: number
  aktuell?: TariffSlot
  horizont_bis?: string
  horizont_bis_iso?: string
  stunden_voraus?: number
  morgen_vorhanden?: boolean
  warnung?: string | null
  guenstigster?: TariffSlot
  teuerster?: TariffSlot
  kommend?: TariffSlot[]
  kommend_gesamt?: number
}

export interface TariffEnergy {
  entity: string
  gueltig: boolean
  wert_kwh: number | null
  grund: string | null
}

export interface TariffPvCurve {
  entity: string
  attribut: string
  gueltig: boolean
  grund: string | null
  raster_min?: number | null
  bis?: string | null
  bis_iso?: string | null
  tage?: { tag: string; kwh: number }[]
}

export interface TariffStatus {
  aktiv: boolean
  /** TT.MM.JJJJ hh:mm:ss der letzten Auswertung. */
  stand: string | null
  grund: string | null
  preis: TariffPrice | null
  pv: { heute: TariffEnergy; morgen: TariffEnergy; rest_heute: TariffEnergy; kurve: TariffPvCurve } | null
  /** Abgleich mit Skytech Data Insight (P4); fehlt, solange keine Auswertung lief. */
  insight?: TariffInsight
  /** Phase P5 – reine Anzeige; fehlen, solange keine Auswertung lief. */
  verbrauch?: TariffLoad
  speicher?: TariffStorage
  kennzahlen?: TariffFigures
  netzladen?: TariffGridCharging
}

export interface TariffLoad {
  gueltig: boolean
  grund: string | null
  methode?: string
  historie_tage?: number
  erstellt?: string | null
  bis_ende_morgen_kwh?: number
  naechste_24h_kwh?: number
  naechste_24h_p10_kwh?: number
  naechste_24h_p90_kwh?: number
  aktuell_w?: number | null
}

export interface TariffReach {
  bis: string | null
  bis_iso: string | null
  ueber_horizont: boolean
  horizont_bis: string | null
}

export interface TariffStorage {
  grund: string | null
  nutzbar_kwh: number
  nutzbar_max_kwh: number
  je_speicher: {
    name: string
    label: string
    gueltig: boolean
    grund: string | null
    soc_prozent: number | null
    nutzbar_kwh: number | null
    ladeleistung_kw: number | null
  }[]
  median?: TariffReach | null
  vorsichtig?: TariffReach | null
  zuversichtlich?: TariffReach | null
}

export interface TariffWindow {
  von: string
  bis: string
  slots: number
  preis_mittel: number
}

export interface TariffFigures {
  reichweite_h?: number | null
  pv_im_fenster_kwh?: number
  defizit_bis_pv_kwh?: number
  naechster_ueberschuss_ab?: string | null
  ladeblock_slots?: number
  guenstigstes_fenster_reichweite?: TariffWindow | null
  guenstigstes_fenster_gesamt?: TariffWindow | null
  horizont_reicht?: boolean
  preis_rang_jetzt_prozent?: number
}

export interface TariffGridCharging {
  zulaessig: boolean
  grund: string
  freigabe: boolean
  freigabe_vorhanden: boolean
  freigabe_entity: string
  manuell: boolean
  manuell_vorhanden: boolean
  manuell_entity: string
  pv_zu_wenig: boolean | null
  je_speicher: { name: string; label: string; entity: string; erlaubt: boolean; vorhanden: boolean; zulaessig: boolean }[]
}

export interface TariffInsight {
  konfiguriert: boolean
  verbunden: boolean
  host: string | null
  grund: string | null
  letzter_abgleich: string | null
  rollen: { rolle: string; entity: string; sensor_id: number }[]
  hinweise: string[]
  letzter_preislauf: string | null
  letzter_pv_lauf: string | null
  letzter_verbrauchslauf?: string | null
  letzte_auswertung?: string | null
  grundlast_bis: string | null
  grundlast_grund: string | null
}

/** Antwort von `GET /api/addon` (D-067): Name und HA-Konfigurationsseite des
    Add-ons. `config_path` fehlt ohne Supervisor — dann gibt es keinen Link. */
export interface AddonInfo {
  name: string
  config_path: string | null
}
