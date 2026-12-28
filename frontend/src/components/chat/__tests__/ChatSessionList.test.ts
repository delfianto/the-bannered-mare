import { describe, expect, it } from "vite-plus/test";
import { mount } from "@vue/test-utils";
import ChatSessionList from "../ChatSessionList.vue";
import { chats } from "@/mocks/data/chats";
import i18n from "@/i18n";

const t = (key: string) => i18n.global.t(key);

describe("ChatSessionList", () => {
  it("shows a loading spinner only while empty, then lists sessions with active marker", () => {
    const loadingWrapper = mount(ChatSessionList, {
      props: { sessions: [], activeSessionId: "", search: "", loading: true },
    });
    expect(loadingWrapper.find(".animate-spin").exists()).toBe(true);

    const sessions = [
      { ...structuredClone(chats[0]), title: "Night at the Inn" },
      { ...structuredClone(chats[1]), title: null },
    ];
    const wrapper = mount(ChatSessionList, {
      props: {
        sessions,
        activeSessionId: sessions[0].id,
        search: "",
        hasMore: true,
        loading: true,
      },
    });
    expect(wrapper.text()).toContain("Night at the Inn");
    expect(wrapper.text()).toContain(t("chat.untitled"));
    expect(wrapper.get(`button[aria-current="true"]`).text()).toContain("Night at the Inn");
    const more = wrapper.findAll("button").find((b) => b.text() === t("chat.loadEarlier"))!;
    expect(more.attributes("disabled")).toBeDefined();
  });

  it("filters sessions by title or character name and emits selection and pagination", async () => {
    const sessions = [
      { ...structuredClone(chats[0]), title: "Moonlit Oath" },
      { ...structuredClone(chats[1]), title: null },
    ];
    const wrapper = mount(ChatSessionList, {
      props: {
        sessions,
        activeSessionId: sessions[0].id,
        search: "",
        hasMore: true,
        loading: false,
      },
    });
    await wrapper.get("input").setValue(sessions[1].character.name.toLowerCase());
    expect(wrapper.text()).not.toContain("Moonlit Oath");
    expect(wrapper.text()).toContain(sessions[1].character.name);

    await wrapper.get("input").setValue("moonlit");
    expect(wrapper.text()).toContain("Moonlit Oath");
    expect(wrapper.text()).not.toContain(sessions[1].character.name);

    await wrapper.findAll("button")[0].trigger("click");
    expect(wrapper.emitted("select")).toEqual([[sessions[0].id]]);

    await wrapper
      .findAll("button")
      .find((b) => b.text() === t("chat.loadEarlier"))!
      .trigger("click");
    expect(wrapper.emitted("loadMore")).toHaveLength(1);
  });
});
