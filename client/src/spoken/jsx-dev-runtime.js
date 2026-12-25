import { Fragment, jsxDEV as make } from "react/jsx-dev-runtime";
import { spoken } from "./say.js";

export { Fragment };
export const jsxDEV = (type, props, ...rest) => make(type, spoken(props, type), ...rest);
