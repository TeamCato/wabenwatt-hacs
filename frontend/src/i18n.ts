export interface Strings {
  hexCard: string;
  hexCardAbout: string;
  platformCard: string;
  platformCardAbout: string;
  hexField: string;
  power: string;
  plants: string;
  today: string;
  region: string;
  rank: string;
  rankOf: (rank: string, participants: string) => string;
  platform: string;
  openHex: string;
  openSite: string;
  missing: string;
}

const de: Strings = {
  hexCard: 'Wabenwatt Wabe',
  hexCardAbout: 'Leistung, Anlagen und Ertrag deiner Wabe',
  platformCard: 'Wabenwatt Plattform',
  platformCardAbout: 'Leistung aller Anlagen und deines Landes',
  hexField: 'Wabe',
  power: 'Leistung',
  plants: 'Anlagen',
  today: 'Heute',
  region: 'Region',
  rank: 'Rang Nachbarschaft',
  rankOf: (rank, participants) => `${rank} von ${participants}`,
  platform: 'Alle Anlagen',
  openHex: 'Wabe auf wabenwatt.de öffnen',
  openSite: 'wabenwatt.de öffnen',
  missing: 'Keine Wabe gefunden. Prüfe den Eintrag „Wabe“ der Wabenwatt-Integration oder wähle in den Einstellungen der Karte eine andere.',
};

const en: Strings = {
  hexCard: 'Wabenwatt hexagon',
  hexCardAbout: 'Power, plants and yield of your hexagon',
  platformCard: 'Wabenwatt platform',
  platformCardAbout: 'Power of all plants and of your country',
  hexField: 'Hexagon',
  power: 'Power',
  plants: 'Plants',
  today: 'Today',
  region: 'Region',
  rank: 'Neighbourhood rank',
  rankOf: (rank, participants) => `${rank} of ${participants}`,
  platform: 'All plants',
  openHex: 'Open the hexagon on wabenwatt.de',
  openSite: 'Open wabenwatt.de',
  missing: 'No hexagon found. Check the “Wabe” entry of the Wabenwatt integration or pick another one in the card settings.',
};

export const stringsFor = (lang: string): Strings => (lang.startsWith('de') ? de : en);
