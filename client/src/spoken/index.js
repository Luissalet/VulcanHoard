// What the build uses when an element has a `key` after `{...props}`.
import { createElement as make } from "react";
import { spoken } from "./say.js";

export const createElement = (type, props, ...children) => make(type, spoken(props, type), ...children.map((one) => spoken({ children: one }).children));
