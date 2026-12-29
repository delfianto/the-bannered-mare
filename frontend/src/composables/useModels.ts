import type { components } from "@/api/schema";
import { client } from "@/api/client";
import { usePaginatedList } from "@/composables/usePaginatedList";

export type ModelListItem = components["schemas"]["ModelListResponse"];

interface ModelFilters {
  name?: string;
  provider_id?: string;
  enabled?: boolean;
}

interface UseModelsOptions {
  pageSize?: number;
  initialFilters?: ModelFilters;
  initialPage?: number;
  autoLoad?: boolean;
  append?: boolean;
}

export function useModels(options: UseModelsOptions = {}) {
  const {
    pageSize = 12,
    initialFilters = {},
    initialPage = 1,
    autoLoad = true,
    append = false,
  } = options;

  const list = usePaginatedList<ModelListItem, ModelFilters>(
    (page, limit, f) =>
      client.GET("/api/models", {
        params: {
          query: {
            page,
            limit,
            name__ilike: f.name || undefined,
            provider_id: f.provider_id || undefined,
            enabled: f.enabled,
          },
        },
      }),
    {
      pageSize,
      initialFilters,
      initialPage,
      autoLoad,
      append,
      errorContext: "Failed to load models",
    },
  );

  const filter = (patch: Partial<ModelFilters>) =>
    list.loadPage(1, { ...list.currentFilters.value, ...patch });

  return {
    models: list.items,
    loading: list.loading,
    error: list.error,
    page: list.page,
    hasMore: list.hasMore,
    total: list.total,
    totalPages: list.totalPages,
    loadPage: list.loadPage,
    search: (name: string) => filter({ name: name || undefined }),
    filterByProvider: (providerId: string | undefined) => filter({ provider_id: providerId }),
    filterByStatus: (enabled: boolean | undefined) => filter({ enabled }),
  };
}
