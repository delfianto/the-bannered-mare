import { afterEach, describe, expect, it, vi } from "vite-plus/test";
import { effectScope, ref } from "vue";
import { useAmbientSound } from "../useAmbientSound";

class FakeAudio extends EventTarget {
  static instances: FakeAudio[] = [];
  static rejection = false;
  loop = false;
  muted = false;
  volume = 1;
  pause = vi.fn();
  load = vi.fn();
  removeAttribute = vi.fn();
  constructor(public src: string) {
    super();
    FakeAudio.instances.push(this);
  }
  play() {
    if (FakeAudio.rejection) return Promise.reject(new Error("Playback blocked"));
    return Promise.resolve();
  }
}

afterEach(() => {
  FakeAudio.instances = [];
  FakeAudio.rejection = false;
  vi.unstubAllGlobals();
  for (const key of ["ambient-track", "ambient-volume", "ambient-muted"])
    localStorage.removeItem(key);
});

describe("session ambience", () => {
  it("starts only on request, mutes immediately, and stops before switching tales", async () => {
    vi.stubGlobal("Audio", FakeAudio);
    const id = ref("first");
    const scope = effectScope();
    const playback = scope.run(() => useAmbientSound(() => id.value))!;
    expect(FakeAudio.instances).toHaveLength(0);
    await playback.play();
    await playback.play();
    const [audio] = FakeAudio.instances;
    expect(audio.src).toContain("rain.mp3");
    expect(audio.loop).toBe(true);
    playback.muted.value = true;
    playback.volume.value = 15;
    expect(audio.muted).toBe(true);
    expect(audio.volume).toBe(0.15);
    id.value = "second";
    expect(audio.pause).toHaveBeenCalledOnce();
    expect(playback.playing.value).toBe(false);
    playback.track.value = "hearth";
    await playback.play();
    expect(FakeAudio.instances.at(-1)?.src).toContain("hearth.mp3");
    window.dispatchEvent(new Event("pagehide"));
    expect(playback.playing.value).toBe(false);
    scope.stop();
  });

  it("stays silent on playback rejection and stops if the file fails or the device pauses", async () => {
    vi.stubGlobal("Audio", FakeAudio);
    const scope = effectScope();
    const playback = scope.run(() => useAmbientSound(() => "test"))!;
    FakeAudio.rejection = true;
    await playback.play();
    expect(playback.failed.value).toBe(true);
    expect(playback.playing.value).toBe(false);
    FakeAudio.rejection = false;
    await playback.play();
    expect(playback.failed.value).toBe(false);
    FakeAudio.instances.at(-1)?.dispatchEvent(new Event("error"));
    expect(playback.failed.value).toBe(true);
    await playback.play();
    FakeAudio.instances.at(-1)?.dispatchEvent(new Event("pause"));
    expect(playback.playing.value).toBe(false);
    scope.stop();
  });

  it("clamps volume, falls back on unknown track, ignores empty chat, and stops when hidden", async () => {
    vi.stubGlobal("Audio", FakeAudio);
    localStorage.setItem("ambient-track", "thunder");
    const id = ref("");
    const scope = effectScope();
    const playback = scope.run(() => useAmbientSound(() => id.value))!;
    await playback.play();
    expect(FakeAudio.instances).toHaveLength(0);

    id.value = "chat-1";
    playback.volume.value = 250;
    await playback.play();
    const audio = FakeAudio.instances[0]!;
    expect(audio.src).toContain("rain.mp3");
    expect(audio.volume).toBe(1);
    playback.volume.value = -20;
    expect(audio.volume).toBe(0);

    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(playback.playing.value).toBe(false);
    hidden.mockRestore();
    scope.stop();
  });
});
