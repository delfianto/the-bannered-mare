<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import PageContainer from "@/components/layout/PageContainer.vue";
import MareInspectionReportView from "@/components/cardTools/MareInspectionReport.vue";
import MareBuilderPanel from "@/components/cardTools/MareBuilderPanel.vue";
import { useCardTools, type MareInspectionReport } from "@/composables/useCardTools";
import { useAppToast } from "@/composables/useToast";
import { downloadBlob } from "@/utils/download";

const { t } = useI18n();
const { success, error: toastError } = useAppToast();
const { inspectFile, inspectFolder, compileArchive, compileFolder, importFile, importFolder } =
  useCardTools();

const activeTab = ref<"inspect" | "builder">("inspect");
const folderInputRef = ref<HTMLInputElement | null>(null);
const selectedFile = ref<File | null>(null);
const selectedFolder = ref<File[]>([]);

onMounted(() => {
  folderInputRef.value?.setAttribute("webkitdirectory", "");
});
const publicKey = ref("");
const slim = ref(false);
const allowErrors = ref(false);
const busy = ref(false);
const report = ref<MareInspectionReport | null>(null);

const canCompile = computed(
  () =>
    selectedFolder.value.length > 0 ||
    (selectedFile.value?.name.toLowerCase().endsWith(".zip") ?? false),
);

async function onFileSelected(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  selectedFile.value = file;
  selectedFolder.value = [];
  await runInspect();
}

async function onFolderSelected(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = input.files ? [...input.files] : [];
  if (files.length === 0) return;
  selectedFolder.value = files;
  selectedFile.value = null;
  await runInspect();
}

async function runInspect() {
  if (!selectedFile.value && selectedFolder.value.length === 0) return;
  busy.value = true;
  try {
    report.value = selectedFile.value
      ? await inspectFile(selectedFile.value, publicKey.value)
      : await inspectFolder(selectedFolder.value, publicKey.value);
  } catch (err) {
    report.value = null;
    toastError(t("cardTools.toast.inspectFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}

async function runCompile() {
  if (!canCompile.value) return;
  busy.value = true;
  try {
    const opts = { slim: slim.value, allowErrors: allowErrors.value };
    const result = selectedFile.value
      ? await compileArchive(selectedFile.value, opts)
      : await compileFolder(selectedFolder.value, opts);
    downloadBlob(result.filename, result.blob);
    success(t("cardTools.toast.compiled"), result.filename);
  } catch (err) {
    toastError(t("cardTools.toast.compileFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}

async function runImport() {
  if (!selectedFile.value && selectedFolder.value.length === 0) return;
  busy.value = true;
  try {
    const created = selectedFile.value
      ? await importFile(selectedFile.value, allowErrors.value)
      : await importFolder(selectedFolder.value, allowErrors.value);
    success(t("characters.imported"), t("characters.importSuccess", { name: created.name }));
  } catch (err) {
    toastError(t("characters.importFailed"), err instanceof Error ? err.message : undefined);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <PageContainer :title="$t('cardTools.title')">
    <div class="space-y-6">
      <div role="tablist" class="tabs tabs-border">
        <button
          role="tab"
          class="tab gap-1.5"
          :class="{ 'tab-active': activeTab === 'inspect' }"
          @click="activeTab = 'inspect'"
        >
          <AppIcon name="i-lucide-search" class="size-4" />
          {{ $t("cardTools.tabs.inspect") }}
        </button>
        <button
          role="tab"
          class="tab gap-1.5"
          :class="{ 'tab-active': activeTab === 'builder' }"
          @click="activeTab = 'builder'"
        >
          <AppIcon name="i-lucide-layers" class="size-4" />
          {{ $t("cardTools.tabs.builder") }}
        </button>
      </div>

      <div v-if="activeTab === 'inspect'" class="space-y-5">
        <section class="app-card space-y-4">
          <div class="flex flex-wrap items-center gap-3">
            <label class="btn btn-sm btn-outline cursor-pointer gap-1.5">
              <AppIcon name="i-lucide-upload" class="size-4" />
              {{ $t("cardTools.inspect.pickFile") }}
              <input
                type="file"
                accept=".avif,.aicc,.png,.json,.yaml,.yml,.zip"
                class="hidden"
                @change="onFileSelected"
              />
            </label>
            <label class="btn btn-sm btn-outline cursor-pointer gap-1.5">
              <AppIcon name="i-lucide-folder-open" class="size-4" />
              {{ $t("cardTools.inspect.pickFolder") }}
              <input
                ref="folderInputRef"
                type="file"
                multiple
                class="hidden"
                @change="onFolderSelected"
              />
            </label>
            <span v-if="selectedFile" class="font-mono text-xs text-muted-foreground">
              {{ selectedFile.name }}
            </span>
            <span
              v-else-if="selectedFolder.length > 0"
              class="font-mono text-xs text-muted-foreground"
            >
              {{ selectedFolder.length }} file(s)
            </span>
          </div>

          <div class="flex flex-wrap items-center gap-4">
            <input
              v-model="publicKey"
              type="text"
              :placeholder="$t('cardTools.inspect.publicKeyPlaceholder')"
              class="h-9 min-w-56 flex-1 rounded-lg border bg-base-300/40 px-3 text-xs font-mono"
            />
            <label class="flex items-center gap-2 text-xs">
              <AppToggle v-model="slim" />
              <span>{{ $t("cardTools.compile.slim") }}</span>
            </label>
            <label class="flex items-center gap-2 text-xs">
              <AppToggle v-model="allowErrors" />
              <span>{{ $t("cardTools.compile.allowErrors") }}</span>
            </label>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              class="btn btn-sm btn-outline"
              :disabled="busy || (!selectedFile && selectedFolder.length === 0)"
              @click="runInspect"
            >
              <AppIcon name="i-lucide-search" class="size-4" />
              {{ $t("cardTools.inspect.reanalyze") }}
            </button>
            <button
              type="button"
              class="btn btn-sm btn-outline"
              :disabled="busy || !canCompile"
              @click="runCompile"
            >
              <AppIcon name="i-lucide-download" class="size-4" />
              {{ $t("cardTools.compile.button") }}
            </button>
            <button
              type="button"
              class="btn btn-sm btn-primary"
              :disabled="busy || (!selectedFile && selectedFolder.length === 0)"
              @click="runImport"
            >
              <AppIcon name="i-lucide-plus" class="size-4" />
              {{ $t("cardTools.inspect.importBtn") }}
            </button>
            <AppIcon
              v-if="busy"
              name="i-lucide-loader-2"
              class="ml-1 size-4 animate-spin text-primary"
            />
          </div>
        </section>

        <MareInspectionReportView v-if="report" :report="report" />
      </div>

      <MareBuilderPanel v-else />
    </div>
  </PageContainer>
</template>
