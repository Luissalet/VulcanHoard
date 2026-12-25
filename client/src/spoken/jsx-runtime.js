import { Fragment, jsx as make, jsxs as makeAll } from "react/jsx-runtime";
import { spoken } from "./say.js";

export { Fragment };
export const jsx = (type, props, key) => make(type, spoken(props, type), key);
export const jsxs = (type, props, key) => makeAll(type, spoken(props, type), key);
