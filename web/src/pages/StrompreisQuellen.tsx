import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { ConfigActions, RestartOverlay } from '../components/ConfigActions'
import { useConfigDraft } from '../components/ConfigDraft'
import { EntityField, NumberField, SelectField, TextField } from '../components/ConfigFields'
import { INTERVAL_LABELS, TariffPage } from '../components/TariffShared'
import type { ConfigDevice } from '../types'

/* Quellen des dynamischen Strompreises (D-065): Preis, PV-Prognose und Wirkungsgrade
   der Speicher. Zähler und Grundlast stehen im Bereich „Energie“ (D-075). Teil des gemeinsamen
   Konfigurationsentwurfs – wirkt nach „Speichern und neu starten“. */

export function StrompreisQuellen() {
  const { data, draft, entities, loadError, fieldErrors, restarting, ensureLoaded, patch } = useConfigDraft()

  useEffect(ensureLoaded, [ensureLoaded])

  if (!data || !draft) {
    return (
      <TariffPage subtitle="Quellen">
        {loadError
          ? <div className="alert">Konfiguration nicht verfügbar: {loadError}</div>
          : <div className="center"><div className="spinner" /></div>}
      </TariffPage>
    )
  }

  const batteries = draft.devices
    .map((device, index) => ({ device, index }))
    .filter(({ device }) => device.class === 'battery')
  const setDeviceField = (index: number, changes: Partial<ConfigDevice>) => patch({
    devices: draft.devices.map((device: ConfigDevice, i) => (i === index ? { ...device, ...changes } : device)),
  })

  return (
    <TariffPage subtitle="Quellen – Preis, Prognosen und Speicher">
      {restarting ? <RestartOverlay /> : null}

      <section className="card">
        <div className="card-head"><h2>Quellen</h2></div>
        <div className="card-body">
          <label className="switch">
            <input
              type="checkbox"
              checked={draft.tariff_enabled}
              onChange={(event) => patch({ tariff_enabled: event.target.checked })}
            />
            <span className="track" />
            <span className="switch-label">Dynamischen Strompreis auswerten</span>
          </label>
          <p className="hint-box">
            Das Modul liest Preis und PV-Prognose im eigenen Minutentakt aus dem Zustand, den der
            Regelzyklus ohnehin holt, und schreibt die Anzeige-Sensoren{' '}
            <span className="mono">sensor.ems_dyn_preis</span> und{' '}
            <span className="mono">sensor.ems_dyn_pv_prognose</span>. Es schaltet kein Gerät.
          </p>
          <div className="form-grid">
            <EntityField
              label="Preissensor" wide required={draft.tariff_enabled}
              value={draft.tariff_price_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.tariff_price_entity}
              hint="Endpreis in €/kWh, Kurve im Attribut data – Format wie sensor.epex_spot_data_total_price_2."
              onChange={(next) => patch({ tariff_price_entity: next })}
            />
            <SelectField
              label="Preisraster" required
              value={draft.tariff_price_interval} options={['auto', '15', '60']} labels={INTERVAL_LABELS}
              error={fieldErrors.tariff_price_interval}
              hint="Weicht der Sensor von einem festen Raster ab, gilt die Kurve als ungültig."
              onChange={(next) => patch({ tariff_price_interval: next })}
            />
            <TextField
              label="Warnung ab" required mono
              value={draft.tariff_tomorrow_warning_time} placeholder="15:00"
              error={fieldErrors.tariff_tomorrow_warning_time}
              hint="Ab dieser Uhrzeit warnen, wenn die Preise für morgen noch fehlen."
              onChange={(next) => patch({ tariff_tomorrow_warning_time: next })}
            />
            <EntityField
              label="PV-Prognose heute"
              value={draft.pv_today_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.pv_today_entity} hint="kWh, z. B. sensor.helios_hausdach_energy_day_1"
              onChange={(next) => patch({ pv_today_entity: next })}
            />
            <EntityField
              label="PV-Prognose morgen"
              value={draft.pv_tomorrow_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.pv_tomorrow_entity} hint="kWh, z. B. sensor.helios_hausdach_energy_day_2"
              onChange={(next) => patch({ pv_tomorrow_entity: next })}
            />
            <EntityField
              label="PV-Prognose Rest heute"
              value={draft.pv_today_remaining_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.pv_today_remaining_entity}
              hint="kWh, z. B. sensor.helios_hausdach_energy_today_remaining"
              onChange={(next) => patch({ pv_today_remaining_entity: next })}
            />
            <EntityField
              label="PV-Prognosekurve"
              value={draft.pv_curve_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.pv_curve_entity}
              hint="Sensor mit der Kurve im Attribut, z. B. sensor.helios_hausdach_power_now"
              onChange={(next) => patch({ pv_curve_entity: next })}
            />
            <TextField
              label="Attribut der Kurve" required mono
              value={draft.pv_curve_attribute} placeholder="forecast"
              error={fieldErrors.pv_curve_attribute}
              hint="Liste von datetime, watts, p10, p90."
              onChange={(next) => patch({ pv_curve_attribute: next })}
            />
            <EntityField
              label="PV-Leistung (Ist)"
              value={draft.pv_actual_entity} entities={entities} domains={['sensor']}
              error={fieldErrors.pv_actual_entity}
              hint="Gemessene PV-Leistung in W – Vergleich mit der Prognose in Data Insight."
              onChange={(next) => patch({ pv_actual_entity: next })}
            />
          </div>

          <p className="hint-box">
            Hausverbrauch, Netz- und PV-Zähler sowie die Grundlast stehen jetzt im Bereich{' '}
            <Link to="/energie">Energie</Link>.
          </p>

          <div className="section-title">Wirkungsgrade der Speicher</div>
          <p className="hint-box">
            Für die Reichweite: Wie viel der gespeicherten Energie kommt im Haus an (Entladen) und wie viel
            Überschuss landet im Speicher (Laden). Startwert 0,92. Kapazität und SoC-Grenzen kommen aus den
            Speichereinstellungen.
          </p>
          {batteries.map(({ device, index }) => (
            <div className="form-grid" key={`eta-${device.name}`}>
              <NumberField
                label={`${device.label || device.name}: Laden`} min={0.5} max={1} step={0.01}
                value={device.tariff_efficiency_charge ?? 0.92}
                error={fieldErrors[`devices[${index}].tariff_efficiency_charge`]}
                onChange={(next) => setDeviceField(index, { tariff_efficiency_charge: next })}
              />
              <NumberField
                label={`${device.label || device.name}: Entladen`} min={0.5} max={1} step={0.01}
                value={device.tariff_efficiency_discharge ?? 0.92}
                error={fieldErrors[`devices[${index}].tariff_efficiency_discharge`]}
                onChange={(next) => setDeviceField(index, { tariff_efficiency_discharge: next })}
              />
            </div>
          ))}
        </div>
      </section>

      <ConfigActions />
    </TariffPage>
  )
}
