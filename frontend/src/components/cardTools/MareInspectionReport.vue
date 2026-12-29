<script setup lang="ts">
import { computed } from "vue";
import type { MareInspectionReport } from "@/composables/useCardTools";

const props = defineProps<{
  report: MareInspectionReport;
}>();

function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const compressionLabel = computed(() => {
  const c = props.report.container;
  if (!c?.card_json_bytes || !c?.card_compressed_bytes) return null;
  const pct = ((c.compression_ratio ?? 0) * 100).toFixed(1);
  return `${formatBytes(c.card_json_bytes)} → ${formatBytes(c.card_compressed_bytes)} (${pct}%)`;
});

const tokenRows = computed(() => {
  const t = props.report.tokens;
  return [
    { key: "description", value: t.description },
    { key: "personality", value: t.personality },
    { key: "backstory", value: t.backstory },
    { key: "behavior_rules", value: t.behavior_rules },
    { key: "cast", value: t.cast },
    { key: "scenario", value: t.scenario },
    { key: "greetings", value: t.greetings },
    { key: "dialogue_examples", value: t.dialogue_examples },
    { key: "prompt", value: t.prompt },
    { key: "lore", value: t.lore },
  ].filter((r) => r.value > 0);
});

const prettyCard = computed(() => JSON.stringify(props.report.card, null, 2));
const prettyRaw = computed(() =>
  props.report.raw_source ? JSON.stringify(props.report.raw_source, null, 2) : null,
);
</script>

<template>
  <div class="space-y-4">
    <!-- Summary Header -->
    <div class="app-card flex flex-wrap items-start justify-between gap-4">
      <div class="space-y-1">
        <div class="flex flex-wrap items-center gap-2">
          <h3 class="font-story text-xl font-semibold text-foreground">
            {{ report.fields.display_name || report.source_label || "Card" }}
          </h3>
          <span class="badge badge-sm border bg-base-300/60 font-mono text-xs">
            {{ report.source_kind }}
          </span>
          <span class="badge badge-sm border bg-base-300/60 font-mono text-xs">
            {{ report.detected_spec }}
          </span>
        </div>
        <p class="text-xs text-muted-foreground">
          {{ $t("cardTools.inspect.tokenRef") }}:
          <span class="font-mono text-foreground">{{ report.fields.reference_token || "—" }}</span>
          · {{ formatBytes(report.raw_bytes) }}
          <template v-if="compressionLabel"> · {{ compressionLabel }}</template>
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2 text-xs font-medium">
        <span
          class="inline-flex items-center gap-1 rounded-full px-2.5 py-1"
          :class="
            report.lint.error_count === 0 ? 'bg-success/10 text-success' : 'bg-error/10 text-error'
          "
        >
          <AppIcon
            :name="
              report.lint.error_count === 0 ? 'i-lucide-check-circle' : 'i-lucide-alert-circle'
            "
            class="size-3.5"
          />
          {{ report.lint.error_count }} {{ $t("cardTools.inspect.errors") }}
        </span>
        <span
          class="inline-flex items-center gap-1 rounded-full px-2.5 py-1"
          :class="
            report.lint.warning_count === 0
              ? 'bg-base-300/60 text-muted-foreground'
              : 'bg-warning/10 text-warning'
          "
        >
          <AppIcon name="i-lucide-alert-triangle" class="size-3.5" />
          {{ report.lint.warning_count }} {{ $t("cardTools.inspect.warnings") }}
        </span>
        <span
          v-if="report.integrity.hash_present"
          class="inline-flex items-center gap-1 rounded-full px-2.5 py-1"
          :class="
            report.integrity.hash_valid ? 'bg-success/10 text-success' : 'bg-error/10 text-error'
          "
        >
          <AppIcon name="i-lucide-hash" class="size-3.5" />
          {{
            report.integrity.hash_valid
              ? $t("cardTools.inspect.hashValid")
              : $t("cardTools.inspect.hashInvalid")
          }}
        </span>
        <span
          v-if="report.integrity.signature_present"
          class="inline-flex items-center gap-1 rounded-full px-2.5 py-1"
          :class="
            report.integrity.signature_valid
              ? 'bg-success/10 text-success'
              : 'bg-warning/10 text-warning'
          "
        >
          <AppIcon name="i-lucide-key" class="size-3.5" />
          {{
            report.integrity.signature_valid
              ? $t("cardTools.inspect.sigValid")
              : $t("cardTools.inspect.sigUnverified")
          }}
        </span>
      </div>
    </div>

    <!-- Extraction & Token Overview -->
    <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <section class="app-card space-y-3">
        <h4
          class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
        >
          {{ $t("cardTools.inspect.fields") }}
        </h4>
        <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-3">
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.builder.species") }}:</span>
            <span class="ml-1 text-foreground">{{ report.fields.species || "—" }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.builder.gender") }}:</span>
            <span class="ml-1 text-foreground">{{ report.fields.gender || "—" }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.builder.age") }}:</span>
            <span class="ml-1 text-foreground">{{ report.fields.age || "—" }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.facets") }}:</span>
            <span class="ml-1 font-mono text-foreground">{{
              report.fields.personality_facet_count
            }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.rules") }}:</span>
            <span class="ml-1 font-mono text-foreground">{{
              report.fields.behavior_rule_count
            }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.cast") }}:</span>
            <span class="ml-1 font-mono text-foreground">{{ report.fields.cast_count }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.greetings") }}:</span>
            <span class="ml-1 font-mono text-foreground">{{ report.fields.greeting_count }}</span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.examples") }}:</span>
            <span class="ml-1 font-mono text-foreground">
              {{ report.fields.dialogue_example_count }} ({{ report.fields.dialogue_turn_count }})
            </span>
          </div>
          <div>
            <span class="text-muted-foreground">{{ $t("cardTools.inspect.lore") }}:</span>
            <span class="ml-1 font-mono text-foreground">{{ report.fields.lore_entry_count }}</span>
          </div>
        </div>
        <p v-if="report.fields.unparsed_html_detected" class="text-xs text-warning">
          {{ $t("cardTools.inspect.htmlDetected") }}
        </p>
        <div
          v-if="
            Object.keys(report.macros.mare_macros ?? {}).length > 0 ||
            Object.keys(report.macros.legacy_macros ?? {}).length > 0
          "
          class="flex flex-wrap gap-1.5 border-t pt-2.5 text-xs"
        >
          <span
            v-for="(count, macro) in report.macros.mare_macros"
            :key="`m-${macro}`"
            class="rounded bg-info/10 px-1.5 py-0.5 font-mono text-info"
          >
            {{ macro }} ×{{ count }}
          </span>
          <span
            v-for="(count, macro) in report.macros.legacy_macros"
            :key="`l-${macro}`"
            class="rounded bg-warning/10 px-1.5 py-0.5 font-mono text-warning"
          >
            {{ macro }} ×{{ count }}
          </span>
        </div>
      </section>

      <section class="app-card space-y-3">
        <div class="flex items-center justify-between">
          <h4
            class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
          >
            {{ $t("cardTools.inspect.tokens") }}
          </h4>
          <span class="font-mono text-xs text-foreground">
            ~{{ report.tokens.total_permanent }} perm / ~{{ report.tokens.total_all }} total
          </span>
        </div>
        <div v-if="tokenRows.length > 0" class="space-y-1.5">
          <div v-for="row in tokenRows" :key="row.key" class="flex items-center gap-2 text-xs">
            <span class="w-32 shrink-0 truncate font-mono text-muted-foreground">{{
              row.key
            }}</span>
            <div class="h-2 flex-1 overflow-hidden rounded-full bg-base-300/60">
              <div
                class="h-full rounded-full bg-primary/70"
                :style="{
                  width: `${Math.min(100, (row.value / Math.max(report.tokens.total_all, 1)) * 100)}%`,
                }"
              />
            </div>
            <span class="w-12 shrink-0 text-right font-mono text-foreground">{{ row.value }}</span>
          </div>
        </div>
        <p v-else class="text-xs text-muted-foreground">—</p>
      </section>
    </div>

    <!-- Diagnostics & Conversion Warnings -->
    <section
      v-if="report.lint.diagnostics.length > 0 || (report.conversion_warnings?.length ?? 0) > 0"
      class="app-card space-y-2"
    >
      <h4
        class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.inspect.diagnostics") }}
      </h4>
      <ul class="space-y-1.5 text-xs">
        <li
          v-for="(diag, idx) in report.lint.diagnostics"
          :key="`d-${idx}`"
          class="flex flex-wrap items-baseline gap-2 rounded-lg px-2.5 py-1.5"
          :class="
            diag.severity === 'error' ? 'bg-error/10 text-error' : 'bg-warning/10 text-warning'
          "
        >
          <span class="font-mono font-semibold">{{ diag.code }}</span>
          <span class="font-mono opacity-80">{{ diag.path }}</span>
          <span class="text-foreground">{{ diag.message }}</span>
        </li>
        <li
          v-for="(warn, idx) in report.conversion_warnings"
          :key="`w-${idx}`"
          class="flex items-baseline gap-2 rounded-lg bg-info/10 px-2.5 py-1.5 text-info"
        >
          <span class="font-mono font-semibold">convert</span>
          <span class="text-foreground">{{ warn }}</span>
        </li>
      </ul>
    </section>

    <!-- Container Items / Files / PNG Chunks -->
    <section
      v-if="
        report.container &&
        ((report.container.items?.length ?? 0) > 0 ||
          (report.container.files?.length ?? 0) > 0 ||
          (report.container.png_chunks?.length ?? 0) > 0)
      "
      class="app-card space-y-3"
    >
      <h4
        class="font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.inspect.container") }}
      </h4>
      <div v-if="report.container.items?.length" class="overflow-x-auto">
        <table class="table table-xs w-full font-mono text-xs">
          <thead>
            <tr>
              <th>ID</th>
              <th>Type</th>
              <th>Name</th>
              <th>MIME</th>
              <th>Dims</th>
              <th class="text-right">Size</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in report.container.items" :key="item.id">
              <td>{{ item.id }}<span v-if="item.is_primary" class="ml-1 text-primary">*</span></td>
              <td>{{ item.item_type }}</td>
              <td>{{ item.name }}</td>
              <td>{{ item.content_type || "—" }}</td>
              <td>{{ item.width && item.height ? `${item.width}×${item.height}` : "—" }}</td>
              <td class="text-right">{{ formatBytes(item.bytes) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="report.container.files?.length" class="overflow-x-auto">
        <table class="table table-xs w-full font-mono text-xs">
          <thead>
            <tr>
              <th>Path</th>
              <th>Role</th>
              <th>Formatted</th>
              <th>Hash</th>
              <th class="text-right">Size</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="file in report.container.files" :key="file.path">
              <td>{{ file.path }}</td>
              <td>{{ file.role }}</td>
              <td>
                <span v-if="file.formatted === true" class="text-success">yes</span>
                <span v-else-if="file.formatted === false" class="text-warning">no</span>
                <span v-else>—</span>
              </td>
              <td>{{ file.hash_status || "—" }}</td>
              <td class="text-right">{{ formatBytes(file.bytes) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div
        v-if="report.container.png_chunks?.length"
        class="flex flex-wrap gap-2 text-xs font-mono"
      >
        <span
          v-for="chunk in report.container.png_chunks"
          :key="chunk.keyword"
          class="rounded border bg-base-300/40 px-2 py-1"
        >
          tEXt:{{ chunk.keyword }} ({{ formatBytes(chunk.bytes) }})
        </span>
      </div>
    </section>

    <!-- Raw JSON Previews -->
    <details class="app-card">
      <summary
        class="cursor-pointer font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.inspect.mareJson") }}
      </summary>
      <pre
        class="mt-3 max-h-96 overflow-auto rounded-lg bg-base-300/50 p-3 font-mono text-xs text-foreground"
        >{{ prettyCard }}</pre>
    </details>

    <details v-if="prettyRaw" class="app-card">
      <summary
        class="cursor-pointer font-story text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground"
      >
        {{ $t("cardTools.inspect.rawSource") }}
      </summary>
      <pre
        class="mt-3 max-h-96 overflow-auto rounded-lg bg-base-300/50 p-3 font-mono text-xs text-foreground"
        >{{ prettyRaw }}</pre>
    </details>
  </div>
</template>
