export const STYLES = `
:host { display: block; height: 100%; }
ha-card { height: 100%; box-sizing: border-box; padding: 16px; container-type: inline-size; overflow: hidden; }
h2, h3 { margin: 0; color: var(--primary-text-color); font-weight: 600; }
h2 { font-size: 1.15rem; line-height: 1.3; overflow-wrap: anywhere; }
h3 { font-size: 0.95rem; }
.hex-card { display: flex; align-items: center; gap: 16px; }
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.mark { flex: none; width: 26px; border-radius: 6px; }
.logo { display: block; width: 100%; height: auto; filter: drop-shadow(0 1px 1.5px rgb(90 60 16 / 0.28)); }
.total { margin-top: 2px; }
.tile { flex: none; width: 104px; border-radius: 12px; text-decoration: none; }
.hex { display: block; width: 100%; height: auto; font-family: inherit; filter: drop-shadow(0 1px 2px rgb(90 60 16 / 0.28)); }
.side { min-width: 0; flex: 1; }
.figures { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 12px; margin-top: 8px; }
.figure, .total { display: flex; flex-direction: column; align-items: flex-start; margin: 0; padding: 0; border: 0; border-radius: 6px; background: none; color: inherit; font: inherit; text-align: left; min-width: 0; }
button { cursor: pointer; }
button:focus-visible, a:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 3px; }
.label { max-width: 100%; color: var(--secondary-text-color); font-size: 0.8rem; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.value { color: var(--primary-text-color); font-size: 1rem; font-weight: 600; line-height: 1.35; white-space: nowrap; }
.big { color: var(--primary-text-color); font-size: 2.2rem; font-weight: 700; line-height: 1.15; white-space: nowrap; }
.big small { margin-left: 6px; color: var(--secondary-text-color); font-size: 1.1rem; font-weight: 600; }
.country { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); }
.missing { margin: 0; color: var(--secondary-text-color); }
@container (max-width: 270px) {
  .hex-card { flex-direction: column; text-align: center; }
  .side { width: 100%; }
  .mark { display: none; }
  .head { justify-content: center; }
}
`;
