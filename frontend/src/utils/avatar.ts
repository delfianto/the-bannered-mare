export const DEFAULT_PERSONA_PORTRAIT = "/portraits/default-persona.webp";

export function recoverPersonaPortrait(image: HTMLImageElement) {
  if (image.getAttribute("src") === DEFAULT_PERSONA_PORTRAIT) {
    image.style.visibility = "hidden";
  } else {
    image.src = DEFAULT_PERSONA_PORTRAIT;
  }
}
