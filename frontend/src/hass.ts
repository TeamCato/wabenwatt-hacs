// The small part of Home Assistant's frontend object the cards read.

export interface EntityState {
  state: string;
  attributes: Record<string, unknown>;
}

export interface Hass {
  states: Record<string, EntityState | undefined>;
  entities: Record<
    string,
    { entity_id: string; platform?: string; translation_key?: string; device_id?: string }
  >;
  devices: Record<
    string,
    { name?: string | null; name_by_user?: string | null; configuration_url?: string | null }
  >;
  locale?: { language?: string };
  language?: string;
  themes?: { darkMode?: boolean };
}
