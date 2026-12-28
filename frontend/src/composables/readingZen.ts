import type { InjectionKey, Ref } from "vue";

export const readingZenKey: InjectionKey<Ref<boolean>> = Symbol("readingZen");
