import { useEffect } from 'react'
import { ConfigActions, RestartOverlay } from '../components/ConfigActions'
import { useConfigDraft } from '../components/ConfigDraft'
import { EntityField } from '../components/ConfigFields'
import { EnergieGeraete } from '../components/EnergieGeraete'
import { PageHeader } from '../components/Layout'

/* Bereich „Energie“ (D-075): alle Energiezähler an einer Stelle. Gesamtzähler des
   Hausverbrauchs, Netz und PV sowie je Gerät ein Zähler und das Kennzeichen, ob es im
   Gesamtzähler steckt. Daraus rechnet das HEMS die Grundlast je 15 Minuten. Teil des
   gemeinsamen Konfigurationsentwurfs – wirkt nach „Speichern und neu starten“. */

export function Energie() {
  const { data, draft, entities, loadError, fieldErrors, restarting, ensureLoaded, patch } = useConfigDraft()

  useEffect(ensureLoaded, [ensureLoaded])

  if (!data || !draft) {
    return (
      <>
        <PageHeader title="Energie" />
        <div className="content form-content">
          {loadError
            ? <div className="alert">Konfiguration nicht verfügbar: {loadError}</div>
            : <div className="center"><div className="spinner" /></div>}
        </div>
      </>
    )
  }

  return (
    <>
      <PageHeader title="Energie" subtitle="Zähler für Grundlast, Auswertung und Herkunft der Ladeenergie" />
      {restarting ? <RestartOverlay /> : null}
      <div className="content form-content">
        <section className="card">
          <div className="card-head"><h2>Haus, Netz und PV</h2></div>
          <div className="card-body">
            <p className="hint-box">
              Zähler in kWh oder Wh. Der Gesamtzähler des Hausverbrauchs ist die Grundlage der
              Grundlast: Grundlast = Gesamtzähler − Energie aller Geräte, die darin stecken. Es zählen
              nur echte Zähler; steckt ein Gerät ohne Zähler darin, gibt es keine Grundlast.
            </p>
            <div className="form-grid">
              <EntityField
                label="Hausverbrauch gesamt (Zähler)" wide
                value={draft.tariff_house_load_energy_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.tariff_house_load_energy_entity}
                hint="Gesamter Energieverbrauch des Hauses, z. B. sensor.e3dc_energie_hausverbrauch_gesamt."
                onChange={(next) => patch({ tariff_house_load_energy_entity: next })}
              />
              <EntityField
                label="Netzbezug (Zähler)"
                value={draft.tariff_grid_import_energy_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.tariff_grid_import_energy_entity} hint="z. B. sensor.e3dc_energie_netz_bezug."
                onChange={(next) => patch({ tariff_grid_import_energy_entity: next })}
              />
              <EntityField
                label="Netzeinspeisung (Zähler)"
                value={draft.tariff_grid_export_energy_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.tariff_grid_export_energy_entity} hint="z. B. sensor.e3dc_energie_netz_einspeisung."
                onChange={(next) => patch({ tariff_grid_export_energy_entity: next })}
              />
              <EntityField
                label="PV-Ertrag (Zähler)"
                value={draft.pv_actual_energy_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.pv_actual_energy_entity} hint="z. B. sensor.e3dc_energie_ertrag_gesamt."
                onChange={(next) => patch({ pv_actual_energy_entity: next })}
              />
              <EntityField
                label="Hausverbrauch (Leistung)"
                value={draft.tariff_house_load_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.tariff_house_load_entity}
                hint="Optional, nur Aufzeichnung in Data Insight (W)."
                onChange={(next) => patch({ tariff_house_load_entity: next })}
              />
              <EntityField
                label="Netzanschluss (Leistung)"
                value={draft.tariff_grid_power_entity} entities={entities} domains={['sensor']}
                error={fieldErrors.tariff_grid_power_entity} hint="Optional, in W, positiv = Bezug."
                onChange={(next) => patch({ tariff_grid_power_entity: next })}
              />
            </div>
          </div>
        </section>

        <EnergieGeraete draft={draft} entities={entities} fieldErrors={fieldErrors} patch={patch} />

        <ConfigActions />
      </div>
    </>
  )
}
