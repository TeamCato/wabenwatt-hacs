import assert from 'node:assert/strict';
import { test } from 'node:test';
import { colorForPower } from './colors.ts';
import { formatEnergy, formatPower, toBase } from './format.ts';
import type { Hass } from './hass.ts';
import { places } from './model.ts';
import { hexView, platformView } from './view.ts';

interface Sensor {
  key: string;
  state: string;
  unit?: string;
  attributes?: Record<string, unknown>;
}

function hassWith(devices: Record<string, { name: string; url?: string; sensors: Sensor[] }>): Hass {
  const hass: Hass = { states: {}, entities: {}, devices: {}, locale: { language: 'de' } };
  for (const [id, { name, url, sensors }] of Object.entries(devices)) {
    hass.devices[id] = { name, configuration_url: url ?? null };
    for (const { key, state, unit, attributes } of sensors) {
      // Deliberately unrelated to the key: users rename entities.
      const entity_id = `sensor.${id}_${sensors.findIndex((s) => s.key === key)}`;
      hass.entities[entity_id] = {
        entity_id,
        platform: 'wabenwatt',
        translation_key: key,
        device_id: id,
      };
      hass.states[entity_id] = {
        state,
        attributes: { ...attributes, ...(unit && { unit_of_measurement: unit }) },
      };
    }
  }
  return hass;
}

const POWER: Sensor = { key: 'hex_power', state: '5.2', unit: 'kW' };

test('reads every unit a user can pick', () => {
  assert.equal(toBase('5.2', 'kW', 'W'), 5200);
  assert.equal(toBase('18', 'kWh', 'Wh'), 18000);
  assert.equal(toBase('1500', 'mW', 'W'), 1.5);
  assert.equal(toBase('5', 'kWh', 'W'), null);
  assert.equal(toBase('unavailable', 'W', 'W'), null);
  assert.equal(toBase('', 'W', 'W'), null);
});

test('formats like the website', () => {
  assert.equal(formatPower(5200, 'de'), '5,20\u00a0kW');
  assert.equal(formatPower(0, 'de'), '0\u00a0W');
  assert.equal(formatPower(null, 'de'), '–');
  assert.equal(formatEnergy(2_340_000, 'en'), '2.34\u00a0MWh');
});

test('uses the colours of the map', () => {
  assert.deepEqual(colorForPower(0, false), [225, 226, 222]);
  assert.deepEqual(colorForPower(null, true), [86, 83, 76]);
  assert.deepEqual(colorForPower(100, false), [200, 230, 201]);
  assert.deepEqual(colorForPower(10_000, false), [220, 231, 117]);
  assert.deepEqual(colorForPower(5e7, false), [251, 140, 0]);
});

test('finds the hexes and leaves the reporting devices out', () => {
  const hass = hassWith({
    b: { name: 'Wabe Süd', sensors: [POWER] },
    a: { name: 'Wabe Nord', sensors: [POWER] },
    plant: { name: 'Dach', sensors: [{ key: 'reported_power', state: '1', unit: 'W' }] },
  });
  assert.deepEqual(
    places(hass).map((p) => p.name),
    ['Wabe Nord', 'Wabe Süd'],
  );
});

test('shows the hex and hides what is not published', () => {
  const hass = hassWith({
    a: {
      name: 'Wabe Burghorst',
      url: 'https://wabenwatt.de/hex/861f154a7ffffff',
      sensors: [
        POWER,
        { key: 'hex_plants', state: '11' },
        { key: 'hex_energy_today', state: '18.4', unit: 'kWh' },
        { key: 'region_power', state: 'unavailable', unit: 'W' },
        { key: 'neighbourhood_rank', state: '2', attributes: { participants: 5 } },
      ],
    },
  });
  const html = hexView(hass, places(hass)[0]!);
  assert.match(html, /href="https:\/\/wabenwatt\.de\/hex\/861f154a7ffffff"/);
  assert.match(html, />5,20</);
  assert.match(html, /18,4\u00a0kWh/);
  assert.match(html, /2 von 5/);
  assert.doesNotMatch(html, /Region/);
});

test('escapes names and links nowhere else', () => {
  const hass = hassWith({
    a: { name: '<img src=x onerror=alert(1)>', url: 'javascript:alert(1)', sensors: [POWER] },
  });
  const html = hexView(hass, places(hass)[0]!);
  assert.doesNotMatch(html, /<img|javascript:/);
});

test('platform card drops the country when there is none', () => {
  const platform: Sensor[] = [
    { key: 'platform_power', state: '90000', unit: 'W' },
    { key: 'platform_plants', state: '1234' },
  ];
  const bare = hassWith({ a: { name: 'Wabe', sensors: platform } });
  const html = platformView(bare, places(bare)[0]!);
  assert.match(html, /1\.234/);
  assert.match(html, /href="https:\/\/wabenwatt\.de\/"/);
  assert.doesNotMatch(html, /class="country"/);

  const country = hassWith({
    a: {
      name: 'Wabe',
      sensors: [
        ...platform,
        { key: 'country_power', state: '80000', unit: 'W', attributes: { country: 'DE' } },
      ],
    },
  });
  assert.match(platformView(country, places(country)[0]!), /Deutschland/);
});
