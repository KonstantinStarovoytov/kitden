// Kits: the page where a Kit is made from this project's skills.
import { el } from "./dom.js";
import { CHOOSE_PROJECT, startProject } from "./kits.js";

export function renderKits(main) {
  main.append(el("h1", null, "Kits"));
  if (!startProject()) main.append(el("p", "muted", CHOOSE_PROJECT));
  return null;
}
