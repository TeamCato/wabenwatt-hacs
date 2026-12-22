import type { Hass } from './hass.ts';
import type { Place, Value } from './model.ts';
import { hexagon } from './hexagon.ts';
import { LOGO } from './logo.ts';
import {
  countryName,
  escapeHtml,
  formatCount,
  formatEnergy,
  formatPower,
  splitPower,
} from './format.ts';
import { stringsFor, type Strings } from './i18n.ts';

export const languageOf = (hass: Hass) => hass.locale?.language ?? hass.language ?? 'en';

function figure(label: string, text: string, { entityId }: Value): string {
  const inner = `<span class="label">${escapeHtml(label)}</span><span class="value">${escapeHtml(text)}</span>`;
  return entityId
    ? `<button class="figure" type="button" data-entity="${escapeHtml(entityId)}">${inner}</button>`
    : `<div class="figure">${inner}</div>`;
}

const siteLink = (t: Strings, className: string, inner: string) =>
  `<a class="${className}" href="https://wabenwatt.de/" target="_blank" rel="noreferrer" aria-label="${escapeHtml(t.openSite)}">${inner}</a>`;

export function missingView(t: Strings): string {
  return `<p class="missing">${escapeHtml(t.missing)}</p>`;
}

export function hexView(hass: Hass, place: Place): string {
  const lang = languageOf(hass);
  const t = stringsFor(lang);
  const power = place.read('hex_power', 'W');
  const plants = place.read('hex_plants');
  const energy = place.read('hex_energy_today', 'Wh');
  const region = place.read('region_power', 'W');
  const rank = place.read('neighbourhood_rank');
  const participants = rank.attributes['participants'];
  const regionName = region.attributes['name'];

  const tile = hexagon(power.value, lang, hass.themes?.darkMode ?? false);
  const label = `${place.name}, ${formatPower(power.value, lang)}. ${t.openHex}`;
  const linked = place.url
    ? `<a class="tile" href="${escapeHtml(place.url)}" target="_blank" rel="noreferrer" aria-label="${escapeHtml(label)}">${tile}</a>`
    : `<div class="tile">${tile}</div>`;

  const rows = [
    figure(t.plants, formatCount(plants.value, lang), plants),
    figure(t.today, formatEnergy(energy.value, lang), energy),
  ];
  // Both are often not published; a dash would only take up space.
  if (region.value !== null) {
    const name = typeof regionName === 'string' ? regionName : t.region;
    rows.push(figure(name, formatPower(region.value, lang), region));
  }
  if (rank.value !== null) {
    const place = formatCount(rank.value, lang);
    const text =
      typeof participants === 'number' ? t.rankOf(place, formatCount(participants, lang)) : place;
    rows.push(figure(t.rank, text, rank));
  }
  return `<div class="hex-card">${linked}<div class="side"><div class="head"><h2>${escapeHtml(place.name)}</h2>${siteLink(t, 'mark', LOGO)}</div><div class="figures">${rows.join('')}</div></div></div>`;
}

export function platformView(hass: Hass, place: Place): string {
  const lang = languageOf(hass);
  const t = stringsFor(lang);
  const power = place.read('platform_power', 'W');
  const plants = place.read('platform_plants');
  const energy = place.read('platform_energy_today', 'Wh');
  const countryPower = place.read('country_power', 'W');
  const countryEnergy = place.read('country_energy_today', 'Wh');
  const code = countryPower.attributes['country'];

  const big = power.value === null ? { number: '–', unit: '' } : splitPower(power.value, lang);
  const total = `<button class="total" type="button" data-entity="${escapeHtml(power.entityId ?? '')}"><span class="label">${escapeHtml(t.platform)}</span><span class="big">${escapeHtml(big.number)}<small>${escapeHtml(big.unit)}</small></span></button>`;
  const country =
    countryPower.value !== null && typeof code === 'string'
      ? `<div class="country"><h3>${escapeHtml(countryName(code, lang))}</h3><div class="figures">${figure(t.power, formatPower(countryPower.value, lang), countryPower)}${figure(t.today, formatEnergy(countryEnergy.value, lang), countryEnergy)}</div></div>`
      : '';
  const figures = `<div class="figures">${figure(t.plants, formatCount(plants.value, lang), plants)}${figure(t.today, formatEnergy(energy.value, lang), energy)}</div>`;
  return `<div class="platform-card"><div class="hex-card">${siteLink(t, 'tile', LOGO)}<div class="side"><h2>wabenwatt</h2>${total}${figures}</div></div>${country}</div>`;
}
