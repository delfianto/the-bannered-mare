import { afterEach, describe, it, expect, vi } from "vite-plus/test";
import { nextTick } from "vue";
import { flushPromises, mount } from "@vue/test-utils";
import MessageBubble from "../MessageBubble.vue";
import i18n from "@/i18n";
import { DEFAULT_PERSONA_PORTRAIT } from "@/utils/avatar";
import { useTypography } from "@/composables/useTypography";
import type { Message } from "@/types/chat";

// Resolve labels through the same i18n instance the component uses, so selectors
// stay correct regardless of the active locale / exact wording.
const t = (key: string) => i18n.global.t(key);

afterEach(() => {
  useTypography().setNarrativeItalics(false);
});

function makeMessage(overrides: Partial<Message> = {}): Message {
  return {
    id: "m1",
    chat_id: "c1",
    role: "assistant",
    content: "Hail, traveler.",
    active_index: 0,
    is_bookmarked: false,
    created_at: "2026-07-16T12:00:00Z",
    ...overrides,
  };
}

// Smoke tests on a real risk-surface component. Proves the mount harness
// carries i18n + the global primitives (AppIcon), and pins the emit contract
// ChatView depends on (action / swipe).
describe("MessageBubble", () => {
  it("renders an assistant message's content, name, and action buttons", () => {
    const wrapper = mount(MessageBubble, {
      props: { message: makeMessage(), characterName: "Lydia", canRegenerate: true },
    });
    expect(wrapper.text()).toContain("Hail, traveler.");
    expect(wrapper.text()).toContain("Lydia");
    expect(wrapper.find(`button[title="${t("chat.actions.regenerate")}"]`).exists()).toBe(true);
  });

  it("emits `action` with the message id + key when a character action is clicked", async () => {
    const wrapper = mount(MessageBubble, {
      props: { message: makeMessage({ id: "abc" }), characterName: "Lydia", canRegenerate: true },
    });
    await wrapper.get(`button[title="${t("chat.actions.regenerate")}"]`).trigger("click");
    expect(wrapper.emitted("action")?.[0]).toEqual(["abc", "regen"]);
  });

  it("keeps the draft after a rejected save and closes only after a successful retry", async () => {
    const savePassage = vi
      .fn<(id: string, content: string) => Promise<void>>()
      .mockRejectedValueOnce(new Error("Passage rejected"))
      .mockResolvedValueOnce(undefined);
    const wrapper = mount(MessageBubble, {
      props: { message: makeMessage({ id: "u1", role: "user", content: "old" }), savePassage },
    });
    await wrapper.get(`button[title="${t("chat.actions.edit")}"]`).trigger("click");
    await wrapper.get("textarea").setValue("new tale");
    const save = () => wrapper.findAll("button").find((b) => b.text() === t("common.save"))!;
    await save().trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("Passage rejected");
    expect(wrapper.get("textarea").element.value).toBe("new tale");
    await save().trigger("click");
    await flushPromises();
    expect(savePassage.mock.calls).toEqual([
      ["u1", "new tale"],
      ["u1", "new tale"],
    ]);
    expect(wrapper.find("textarea").exists()).toBe(false);
  });

  it("keeps action markup upright in long-form chat", () => {
    const wrapper = mount(MessageBubble, {
      props: {
        message: makeMessage({ content: "*She opens the old journal.*" }),
      },
    });

    expect(wrapper.text()).toContain("She opens the old journal.");
    expect(wrapper.find(".italic").exists()).toBe(false);
  });

  it("can render model narration in italics when the preference is enabled", async () => {
    const typography = useTypography();
    typography.setNarrativeItalics(true);
    await nextTick();

    const wrapper = mount(MessageBubble, {
      props: {
        message: makeMessage({ content: "*She opens the old journal.*" }),
      },
    });

    expect(wrapper.get(".italic").text()).toBe("She opens the old journal.");
  });

  it("puts older Chronicle swipes in the passage menu and restores focus on Escape", async () => {
    const wrapper = mount(MessageBubble, {
      attachTo: document.body,
      props: {
        message: makeMessage({ id: "older", role: "assistant" }),
        characterName: "Lydia",
        alternativeCount: 2,
        chronicle: true,
        editorial: true,
        current: false,
      },
    });
    expect(wrapper.get("article").attributes("aria-label")).toBe("Lydia");
    expect(wrapper.text()).not.toContain("Lydia");

    const menu = wrapper.get("details");
    const summary = menu.get("summary");
    await summary.trigger("keydown", { key: "Escape" });
    expect(menu.element.open).toBe(false);
    menu.element.open = true;
    await menu.trigger("toggle");
    const previous = menu.get(`button[aria-label="${t("chat.swipe.previous")}"]`);
    const next = menu.get(`button[aria-label="${t("chat.swipe.next")}"]`);
    await previous.trigger("click");
    await next.trigger("click");
    expect(wrapper.emitted("swipe")).toEqual([
      ["older", "left"],
      ["older", "right"],
    ]);
    await next.trigger("keydown", { key: "Escape" });
    expect(menu.element.open).toBe(false);
    expect(document.activeElement).toBe(summary.element);

    await wrapper.setProps({ current: true, openingReply: true, canRegenerate: true });
    expect(wrapper.text()).toContain("Lydia");
    expect(wrapper.get(`button[aria-label="${t("chat.actions.regenerate")}"]`).text()).toBe(
      t("chat.actions.regenerate"),
    );
    expect(menu.find(`button[aria-label="${t("chat.swipe.next")}"]`).exists()).toBe(false);
  });

  it("keeps illustrated Dialogue portraits in the panel and retains author labels when art fails", async () => {
    const wrapper = mount(MessageBubble, {
      props: {
        message: makeMessage({ role: "user", is_bookmarked: true }),
        turnPortrait: "/player.webp",
        playerName: "Iona",
      },
    });
    expect(wrapper.text()).toContain(t("chat.you"));
    expect(wrapper.text()).toContain("Writing as Iona");
    const image = wrapper.get("img");
    expect(image.attributes("src")).toBe("/player.webp");
    expect(wrapper.get(".font-chat .dialogue-portrait").classes()).toContain("float-start");
    await image.trigger("error");
    expect(image.attributes("src")).toBe(DEFAULT_PERSONA_PORTRAIT);
    await image.trigger("error");
    expect(image.element.style.visibility).toBe("hidden");
    expect(wrapper.text()).toContain(t("chat.you"));

    await wrapper.setProps({
      message: makeMessage(),
      turnPortrait: "/character.webp",
      characterName: "Lydia",
    });
    expect(wrapper.text()).toContain("Lydia");
    expect(wrapper.text()).not.toContain("Writing as Iona");
    const characterImage = wrapper.get(".font-chat").get("img");
    expect(wrapper.get(".font-chat .dialogue-portrait").classes()).toContain("float-end");
    await characterImage.trigger("error");
    expect(characterImage.element.style.visibility).toBe("hidden");
  });

  it("shows swipe arrows and emits `swipe` when alternatives exist", async () => {
    const wrapper = mount(MessageBubble, {
      props: {
        message: makeMessage({ id: "a2" }),
        characterName: "Lydia",
        alternativeCount: 3,
        currentAltIndex: 0,
      },
    });
    await wrapper.get(`button[aria-label="${t("chat.swipe.next")}"]`).trigger("click");
    expect(wrapper.emitted("swipe")?.[0]).toEqual(["a2", "right"]);
  });

  it("cancels inline edits on Escape, ignores unchanged saves, and handles non-Error rejections", async () => {
    const savePassage = vi
      .fn<(id: string, content: string) => Promise<void>>()
      .mockRejectedValueOnce("String failure");
    const wrapper = mount(MessageBubble, {
      attachTo: document.body,
      props: { message: makeMessage({ id: "u2", role: "user", content: "old" }), savePassage },
    });
    const openEdit = () =>
      wrapper.get(`button[title="${t("chat.actions.edit")}"]`).trigger("click");
    const save = () => wrapper.findAll("button").find((b) => b.text() === t("common.save"))!;

    await openEdit();
    await wrapper.get("textarea").setValue("  old  ");
    await save().trigger("click");
    expect(savePassage).not.toHaveBeenCalled();
    expect(wrapper.find("textarea").exists()).toBe(false);

    await openEdit();
    await wrapper.get("textarea").setValue("changed");
    await wrapper.get("textarea").trigger("keydown", { key: "Escape" });
    expect(savePassage).not.toHaveBeenCalled();
    expect(wrapper.find("textarea").exists()).toBe(false);

    await openEdit();
    await wrapper.get("textarea").setValue("retry me");
    await save().trigger("click");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("String failure");
  });
});
