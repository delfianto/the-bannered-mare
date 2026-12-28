import { computed, ref, watch } from "vue";
import { client } from "@/api/client";
import { useProviders } from "@/composables/useProviders";

export function useSetupProviderReadiness() {
  const { providers, loading: providersLoading } = useProviders();

  const localProviders = computed(() =>
    providers.value.filter((p) => p.provider_type === "ollama" || p.provider_type === "lmstudio"),
  );
  const cloudProviders = computed(() =>
    providers.value.filter(
      (p) => p.provider_type !== "ollama" && p.provider_type !== "lmstudio" && p.enabled,
    ),
  );

  interface LocalStatus {
    loading: boolean;
    modelCount: number;
    reachable: boolean;
  }
  const localStatus = ref<Record<string, LocalStatus>>({});

  async function checkLocalProvider(id: string) {
    localStatus.value[id] = { loading: true, modelCount: 0, reachable: false };
    try {
      const { data, error } = await client.GET("/api/providers/{provider_id}/models/available", {
        params: { path: { provider_id: id } },
      });
      if (error || !data) throw new Error("unreachable");
      localStatus.value[id] = { loading: false, modelCount: data.models.length, reachable: true };
    } catch {
      localStatus.value[id] = { loading: false, modelCount: 0, reachable: false };
    }
  }

  watch(
    localProviders,
    (list) => {
      for (const p of list) {
        if (!localStatus.value[p.id]) checkLocalProvider(p.id);
      }
    },
    { immediate: true },
  );

  return { localProviders, cloudProviders, providersLoading, localStatus };
}
