import type {ElementComponent} from './contract';
import {Placeholder} from './Placeholder';
import TYPES from './registry_types.json';

/** type -> component. `registry_types.json` lists the types with real components; it must match REGISTRY. */
export const REGISTRY: Record<string, ElementComponent> = {};

export const register = (type: string, c: ElementComponent) => {
  if (typeof c !== 'function') {
    throw new Error(`component for '${type}' is not a function: a custom component must use \`export default\``);
  }
  REGISTRY[type] = c;
};

export const componentFor = (type: string): ElementComponent => {
  const c = REGISTRY[type];
  if (c) return c;
  // a custom component must never silently become a placeholder in a published video
  if (type.startsWith('custom:') || type === '') throw new Error(`custom component not registered: '${type}'`);
  return Placeholder;
};

export const assertRegistry = () => {
  const missing = (TYPES as string[]).filter((t) => !REGISTRY[t]);
  if (missing.length) throw new Error(`components listed but not registered: ${missing.join(', ')}`);
};
