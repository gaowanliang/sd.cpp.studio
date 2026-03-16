<script setup lang="ts">
import { onMounted, ref } from "vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle
} from "@/components/ui/card";
import { fetchDownloadSettings, saveDownloadSettings, testAria2Connection } from "@/composables/useApi";
import { toast } from "vue-sonner";

const civitaiToken = ref("");
const hfToken = ref("");
const hasCivitaiToken = ref(false);
const hasHfToken = ref(false);
const aria2Url = ref("");
const aria2Secret = ref("");
const hasAria2 = ref(false);
const isSaving = ref(false);
const isTesting = ref(false);
const aria2TestStatus = ref<'idle' | 'success' | 'error'>('idle');
const aria2TestMessage = ref('');

async function loadSettings() {
  try {
    const data = await fetchDownloadSettings();
    civitaiToken.value = data.civitai_token || "";
    hfToken.value = data.hf_token || "";
    hasCivitaiToken.value = !!data.has_civitai_token;
    hasHfToken.value = !!data.has_hf_token;
    aria2Url.value = data.aria2_url || "";
    aria2Secret.value = data.aria2_secret || "";
    hasAria2.value = !!data.has_aria2;
  } catch (error) {
    toast.error("Failed to load download settings", {
      description: error instanceof Error ? error.message : String(error),
    });
  }
}

async function saveSettings() {
  isSaving.value = true;
  try {
    const payload = {
      civitai_token: civitaiToken.value.trim(),
      hf_token: hfToken.value.trim(),
      aria2_url: aria2Url.value.trim(),
      aria2_secret: aria2Secret.value.trim(),
    };
    const data = await saveDownloadSettings(payload);
    civitaiToken.value = data.civitai_token || "";
    hfToken.value = data.hf_token || "";
    hasCivitaiToken.value = !!data.has_civitai_token;
    hasHfToken.value = !!data.has_hf_token;
    aria2Url.value = data.aria2_url || "";
    aria2Secret.value = data.aria2_secret || "";
    hasAria2.value = !!data.has_aria2;
    toast("Settings saved", { description: "Download settings updated." });
  } catch (error) {
    toast.error("Save failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isSaving.value = false;
  }
}

async function clearTokens() {
  isSaving.value = true;
  try {
    const data = await saveDownloadSettings({ clear: true });
    civitaiToken.value = data.civitai_token || "";
    hfToken.value = data.hf_token || "";
    hasCivitaiToken.value = !!data.has_civitai_token;
    hasHfToken.value = !!data.has_hf_token;
    aria2Url.value = data.aria2_url || "";
    aria2Secret.value = data.aria2_secret || "";
    hasAria2.value = !!data.has_aria2;
    toast("Tokens cleared", { description: "Saved tokens removed." });
  } catch (error) {
    toast.error("Clear failed", {
      description: error instanceof Error ? error.message : String(error),
    });
  } finally {
    isSaving.value = false;
  }
}

async function runAria2Test() {
  const url = aria2Url.value.trim();
  if (!url) {
    toast.error("aria2 URL is required", {
      description: "Enter the RPC URL before testing.",
    });
    return;
  }
  isTesting.value = true;
  aria2TestStatus.value = 'idle';
  aria2TestMessage.value = '';
  try {
    const data = await testAria2Connection({
      aria2_url: url,
      aria2_secret: aria2Secret.value.trim(),
    });
    const version = data.version?.version;
    const features = data.version?.enabledFeatures || [];
    const description = [
      version ? `Version ${version}` : "",
      features.length ? `Features: ${features.join(", ")}` : "",
    ]
      .filter(Boolean)
      .join(" • ");
    aria2TestStatus.value = 'success';
    aria2TestMessage.value = description || 'Connection successful.';
    toast("aria2 connected", {
      description: aria2TestMessage.value,
    });
  } catch (error) {
    aria2TestStatus.value = 'error';
    aria2TestMessage.value = error instanceof Error ? error.message : String(error);
    toast.error("aria2 connection failed", {
      description: aria2TestMessage.value,
    });
  } finally {
    isTesting.value = false;
  }
}

onMounted(async () => {
  await loadSettings();
});
</script>

<template>
  <Card>
    <CardHeader class="space-y-2">
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="space-y-1">
          <CardTitle class="text-base">Download Settings</CardTitle>
          <CardDescription>
            Manage tokens and aria2 RPC configuration for download tasks.
          </CardDescription>
        </div>
        <div class="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            class="h-8 text-xs"
            :disabled="isSaving"
            @click="saveSettings"
          >
            Save Settings
          </Button>
          <Button
            variant="outline"
            size="sm"
            class="h-8 text-xs"
            :disabled="isSaving"
            @click="clearTokens"
          >
            Clear Tokens
          </Button>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <Badge variant="secondary" class="text-[10px]">
          {{ hasCivitaiToken ? "Civitai Token Saved" : "No Civitai Token" }}
        </Badge>
        <Badge variant="secondary" class="text-[10px]">
          {{ hasHfToken ? "HF Token Saved" : "No HF Token" }}
        </Badge>
        <Badge variant="secondary" class="text-[10px]">
          {{ hasAria2 ? "aria2 Ready" : "aria2 Not Set" }}
        </Badge>
      </div>
    </CardHeader>
    <CardContent class="grid gap-4">
      <div class="grid gap-3">
        <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Tokens
        </div>

        <div class="grid gap-1.5">
          <Label class="text-xs text-muted-foreground">Civitai Token</Label>
          <Input
            v-model="civitaiToken"
            type="password"
            placeholder="Paste Civitai token here"
            class="text-xs"
          />
        </div>

        <div class="grid gap-1.5">
          <Label class="text-xs text-muted-foreground">Hugging Face Token</Label>
          <Input
            v-model="hfToken"
            type="password"
            placeholder="Paste Hugging Face token here"
            class="text-xs"
          />
        </div>

        <p class="text-[10px] text-muted-foreground">
          Tokens are stored locally on the server and reused for downloads.
        </p>
      </div>

      <Separator />

      <div class="grid gap-3">
        <div class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          aria2
        </div>

        <div class="grid gap-1.5">
          <Label class="text-xs text-muted-foreground">aria2 RPC URL</Label>
          <Input
            v-model="aria2Url"
            placeholder="http://localhost:6800/jsonrpc"
            class="text-xs"
          />
        </div>

        <div class="grid gap-1.5">
          <Label class="text-xs text-muted-foreground">aria2 RPC Secret</Label>
          <Input
            v-model="aria2Secret"
            type="password"
            placeholder="Leave blank if not required"
            class="text-xs"
          />
        </div>

        <p class="text-[10px] text-muted-foreground">
          When configured, download panels will allow choosing aria2.
        </p>

        <div class="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            class="h-8 text-xs"
            :disabled="isTesting"
            @click="runAria2Test"
          >
            Test Connection
          </Button>
          <Badge
            v-if="aria2TestStatus !== 'idle'"
            :class="aria2TestStatus === 'success' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'"
            :title="aria2TestMessage"
          >
            {{ aria2TestStatus === 'success' ? 'Connected' : 'Failed' }}
          </Badge>
          <p class="text-[10px] text-muted-foreground">
            Uses the values above without saving.
          </p>
        </div>
      </div>
    </CardContent>
  </Card>
</template>
