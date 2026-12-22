import type { Hass } from './hass.ts';
import { stringsFor, type Strings } from './i18n.ts';
import { places, type Place } from './model.ts';
import { STYLES } from './styles.ts';
import { hexView, languageOf, missingView, platformView } from './view.ts';

interface CardConfig {
  type: string;
  /** Device id of the hex; without it the first one is shown. */
  device?: string;
}

// The card picker asks before any card has a hass object.
function pageStrings(): Strings {
  return stringsFor(document.documentElement.lang || navigator.language);
}

declare global {
  interface Window {
    customCards?: { type: string; name: string; description: string; preview: boolean }[];
  }
}

function register(type: string, card: CustomElementConstructor, name: string, description: string) {
  if (customElements.get(type)) return;
  customElements.define(type, card);
  (window.customCards ??= []).push({ type, name, description, preview: true });
}

/** Defines the cards. The base class is resolved here and not at load time,
 * see the end of the file. */
function defineCards(): void {
  abstract class WabenwattCard extends HTMLElement {
    private config: CardConfig | null = null;
    private current: Hass | null = null;
    private shown = '';
    private readonly root = this.attachShadow({ mode: 'open' });

    protected abstract view(hass: Hass, place: Place): string;

    constructor() {
      super();
      this.root.innerHTML = `<style>${STYLES}</style><ha-card></ha-card>`;
      this.root.addEventListener('click', (event) => {
        const target = event.target as Element;
        const entityId = target.closest<HTMLElement>('[data-entity]')?.dataset['entity'];
        if (!entityId) return;
        this.dispatchEvent(
          new CustomEvent('hass-more-info', { detail: { entityId }, bubbles: true, composed: true }),
        );
      });
    }

    setConfig(config: CardConfig): void {
      if (config.device !== undefined && typeof config.device !== 'string') {
        throw new Error('device must be a device id');
      }
      this.config = config;
      this.render();
    }

    set hass(hass: Hass) {
      this.current = hass;
      this.render();
    }

    getCardSize(): number {
      return 3;
    }

    getGridOptions() {
      return { columns: 12, min_columns: 6, rows: 'auto' };
    }

    private render(): void {
      if (!this.config || !this.current) return;
      const hass = this.current;
      const { device } = this.config;
      const all = places(hass);
      const place = device ? all.find((p) => p.deviceId === device) : all[0];
      const html = place ? this.view(hass, place) : missingView(stringsFor(languageOf(hass)));
      // Home Assistant sets hass on every state change in the house.
      if (html === this.shown) return;
      this.shown = html;
      this.root.querySelector('ha-card')!.innerHTML = html;
    }
  }

  class WabenwattHexCard extends WabenwattCard {
    protected view(hass: Hass, place: Place): string {
      return hexView(hass, place);
    }

    static getStubConfig(): Partial<CardConfig> {
      return {};
    }

    static getConfigForm() {
      return {
        schema: [
          {
            name: 'device',
            selector: { device: { filter: { integration: 'wabenwatt', model: 'Wabe' } } },
          },
        ],
        computeLabel: () => pageStrings().hexField,
      };
    }
  }

  class WabenwattPlatformCard extends WabenwattCard {
    protected view(hass: Hass, place: Place): string {
      return platformView(hass, place);
    }

    static getStubConfig(): Partial<CardConfig> {
      return {};
    }

    static getConfigForm() {
      return { schema: [] };
    }
  }

  const t = pageStrings();
  register('wabenwatt-hex-card', WabenwattHexCard, t.hexCard, t.hexCardAbout);
  register('wabenwatt-platform-card', WabenwattPlatformCard, t.platformCard, t.platformCardAbout);
}

// Home Assistant loads this file next to its own app, in no fixed order. The app
// replaces both window.customElements and HTMLElement with a polyfill; cards
// defined before that are lost ("Custom element doesn't exist"). Once its root
// element exists, the final registry is in place.
void customElements.whenDefined('home-assistant').then(defineCards);
