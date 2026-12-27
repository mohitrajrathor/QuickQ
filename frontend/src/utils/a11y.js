/**
 * PrimeVue Password sets aria-expanded/aria-haspopup on its <input type="password">, which ARIA
 * does not allow there (Lighthouse aria-allowed-attr). Spread into :input-props to drop them.
 */
export const NO_POPUP_ARIA = Object.freeze({ 'aria-expanded': null, 'aria-haspopup': null, 'aria-controls': null })
