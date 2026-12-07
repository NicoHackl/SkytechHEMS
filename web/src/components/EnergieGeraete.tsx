import { EntityField } from './ConfigFields'
import type { ConfigDevice, ConfigOptions, EntityOption } from '../types'

/* Geräte im Bereich „Energie“ (D-075): je Gerät der Energiezähler und das Kennzeichen,
   ob es im Gesamtzähler des Hausverbrauchs steckt. Wallboxen liefern ihre Energie über
   die Laderückmeldung (Zählerstand energie_wh), Speicher über Lade- und Entladezähler. */

const KLASSE: Record<string, string> = {
  controllable: 'Regelbar', binary: 'Binär', wallbox: 'Wallbox', battery: 'AC-Speicher',
}

export function EnergieGeraete({ draft, entities, fieldErrors, patch }: {
  draft: ConfigOptions
  entities: EntityOption[]
  fieldErrors: Record<string, string>
  patch: (partial: Partial<ConfigOptions>) => void
}) {
  const setDevice = (index: number, changes: Partial<ConfigDevice>) => patch({
    devices: draft.devices.map((device, i) => (i === index ? { ...device, ...changes } : device)),
  })
  const error = (index: number, field: string) => fieldErrors[`devices[${index}].${field}`]

  return (
    <section className="card section-card">
      <div className="card-head"><h2>Geräte</h2></div>
      <div className="card-body">
        {draft.devices.length === 0 ? <p className="hint-box">Noch keine Geräte konfiguriert.</p> : null}
        {draft.devices.map((device, index) => {
          const name = device.label || device.name || `Gerät ${index + 1}`
          const battery = device.class === 'battery'
          const inHouse = battery ? device.tariff_in_house_load ?? false : device.energy_in_house ?? true
          return (
            <div key={`${device.name}-${index}`}>
              <div className="section-title">{name} · {KLASSE[device.class] ?? device.class}</div>
              <div className="form-grid">
                {device.class === 'controllable' || device.class === 'binary' ? (
                  <EntityField
                    label="Energiezähler" wide
                    value={device.energy_entity ?? ''} entities={entities} domains={['sensor']}
                    error={error(index, 'energy_entity')}
                    hint="kWh oder Wh, z. B. der Zähler einer Messsteckdose. Ohne Zähler kann das Gerät nicht abgezogen werden."
                    onChange={(next) => setDevice(index, { energy_entity: next })}
                  />
                ) : null}
                {device.class === 'wallbox' ? (
                  <p className="hint-box wide">Energie kommt aus dem Zählerstand der Laderückmeldung (EVMS bzw. Wallbox-Provider).</p>
                ) : null}
                {battery ? (
                  <>
                    <EntityField
                      label="Laden (Zähler)" value={device.tariff_charge_energy_entity ?? ''} entities={entities}
                      domains={['sensor']} error={error(index, 'tariff_charge_energy_entity')}
                      onChange={(next) => setDevice(index, { tariff_charge_energy_entity: next })}
                    />
                    <EntityField
                      label="Entladen (Zähler)" value={device.tariff_discharge_energy_entity ?? ''} entities={entities}
                      domains={['sensor']} error={error(index, 'tariff_discharge_energy_entity')}
                      onChange={(next) => setDevice(index, { tariff_discharge_energy_entity: next })}
                    />
                  </>
                ) : null}
                <label className="switch wide">
                  <input
                    type="checkbox" checked={inHouse}
                    onChange={(event) => setDevice(index, battery
                      ? { tariff_in_house_load: event.target.checked }
                      : { energy_in_house: event.target.checked })}
                  />
                  <span className="track" />
                  <span className="switch-label">
                    Steckt im Gesamtzähler des Hausverbrauchs
                    <small>{battery
                      ? 'Laden erhöht den Gesamtzähler, Entladen senkt ihn; beide Zähler nötig.'
                      : 'Dann wird seine Energie von der Grundlast abgezogen.'}</small>
                  </span>
                </label>
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}
