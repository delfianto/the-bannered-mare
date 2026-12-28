import { onScopeDispose, ref, watch } from "vue";
import { useEventListener, useLocalStorage } from "@vueuse/core";

export const ambientTracks = ["rain", "hearth"] as const;
export type AmbientTrack = (typeof ambientTracks)[number];

export function useAmbientSound(getChatId: () => string) {
  const track = useLocalStorage<AmbientTrack>("ambient-track", "rain");
  const volume = useLocalStorage("ambient-volume", 35);
  const muted = useLocalStorage("ambient-muted", false);
  const playing = ref(false);
  const loading = ref(false);
  const failed = ref(false);
  let audio: HTMLAudioElement | null = null;

  function applyVolume() {
    if (!audio) return;
    audio.volume = Math.max(0, Math.min(100, volume.value)) / 100;
    audio.muted = muted.value;
  }

  function stop() {
    const previous = audio;
    audio = null;
    playing.value = false;
    loading.value = false;
    if (!previous) return;
    previous.pause();
    previous.removeAttribute("src");
    previous.load();
  }

  async function play() {
    if (audio || !getChatId()) return;
    failed.value = false;
    loading.value = true;
    const selected = ambientTracks.includes(track.value) ? track.value : "rain";
    const player = new Audio(`${import.meta.env.BASE_URL}ambience/${selected}.mp3`);
    audio = player;
    player.loop = true;
    player.addEventListener("error", () => {
      if (audio !== player) return;
      stop();
      failed.value = true;
    });
    player.addEventListener("pause", () => {
      if (audio === player) stop();
    });
    applyVolume();
    try {
      await player.play();
      if (audio === player) {
        loading.value = false;
        playing.value = true;
      }
    } catch {
      if (audio !== player) return;
      stop();
      failed.value = true;
    }
  }

  watch([volume, muted], applyVolume, { flush: "sync" });
  watch([getChatId, track], stop, { flush: "sync" });
  useEventListener(document, "visibilitychange", () => {
    if (document.hidden) stop();
  });
  useEventListener(window, "pagehide", stop);
  onScopeDispose(stop);

  return { track, volume, muted, playing, loading, failed, play, stop };
}
