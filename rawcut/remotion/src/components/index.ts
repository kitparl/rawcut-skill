import type {ElementComponent} from './contract';
import {Placeholder} from './Placeholder';
import TYPES from './registry_types.json';

/** type -> component. `registry_types.json` lists the types with real components; it must match REGISTRY. */
export const REGISTRY: Record<string, ElementComponent> = {};

export const register = (type: string, c: ElementComponent) => {
  REGISTRY[type] = c;
};

export const componentFor = (type: string): ElementComponent => REGISTRY[type] ?? Placeholder;

export const assertRegistry = () => {
  const missing = (TYPES as string[]).filter((t) => !REGISTRY[t]);
  if (missing.length) throw new Error(`components listed but not registered: ${missing.join(', ')}`);
};
