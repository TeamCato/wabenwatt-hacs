import type { EntityState, Hass } from './hass.ts';
import { toBase } from './format.ts';

// The cards need no entity ids in their config: they find the integration's
// sensors by translation key, so renamed entities keep working.

export interface Value {
  entityId: string | null;
  value: number | null;
  attributes: Record<string, unknown>;
}

export interface Place {
  deviceId: string;
  name: string;
  url: string | null;
  read: (key: string, base?: 'W' | 'Wh') => Value;
}

const MISSING: Value = { entityId: null, value: null, attributes: {} };

function toValue(entityId: string, state: EntityState | undefined, base?: 'W' | 'Wh'): Value {
  if (!state) return { ...MISSING, entityId };
  const unit = state.attributes['unit_of_measurement'];
  const plain = state.state.trim() === '' ? NaN : Number(state.state);
  const value = base ? toBase(state.state, unit, base) : Number.isFinite(plain) ? plain : null;
  return { entityId, value, attributes: state.attributes };
}

/** Only links to the website itself; the URL ends up in an href. */
function safeUrl(url: string | null | undefined): string | null {
  return url?.startsWith('https://wabenwatt.de/') ? url : null;
}

/** Every hex of the integration, by name. */
export function places(hass: Hass): Place[] {
  const byDevice = new Map<string, Map<string, string>>();
  for (const [id, entity] of Object.entries(hass.entities)) {
    const { platform, translation_key: key, device_id: device } = entity;
    if (platform !== 'wabenwatt' || !key || !device) continue;
    if (!byDevice.has(device)) byDevice.set(device, new Map());
    byDevice.get(device)!.set(key, id);
  }
  return [...byDevice]
    .filter(([, keys]) => keys.has('hex_power') || keys.has('platform_power'))
    .map(([deviceId, keys]) => {
      const device = hass.devices[deviceId];
      return {
        deviceId,
        name: device?.name_by_user || device?.name || 'Wabe',
        url: safeUrl(device?.configuration_url),
        read: (key: string, base?: 'W' | 'Wh') => {
          const id = keys.get(key);
          return id ? toValue(id, hass.states[id], base) : MISSING;
        },
      };
    })
    .sort((a, b) => a.name.localeCompare(b.name) || a.deviceId.localeCompare(b.deviceId));
}
