<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import BootScreen from './components/shell/BootScreen.vue';
import GlassScrollbar from './components/base/GlassScrollbar.vue';
import DesktopView from './views/DesktopView.vue';
import LoginView from './views/LoginView.vue';
import PendingView from './views/PendingView.vue';
import RegisterView from './views/RegisterView.vue';
import UpdatePasswordView from './views/UpdatePasswordView.vue';
import { routeForPhase } from './router';
import { useModulesStore } from './stores/modules';
import { useSessionStore } from './stores/session';
import { applyBrand, applyTheme, systemPrefersDark } from './utils/theme';

const session = useSessionStore();
const modules = useModulesStore();
const router = useRouter();

const isInvitationEntry =
  typeof window !== 'undefined' && window.location.pathname === '/update-password';
if (isInvitationEntry) {
  const key = new URLSearchParams(window.location.search).get('key') || '';
  session.enterUpdatePassword(key);
}

const mq = window.matchMedia('(max-width: 720px)');
const narrow = ref(mq.matches);
const onMq = (e: MediaQueryListEvent) => (narrow.value = e.matches);

const colorSchemeMq = window.matchMedia('(prefers-color-scheme: dark)');
const onColorSchemeChange = () => {
  systemPrefersDark.value = colorSchemeMq.matches;
  const current = modules.settings?.theme.value;
  if (!current || current === 'Automatic') {
    applyTheme('Automatic');
  }
};

onMounted(async () => {
  mq.addEventListener('change', onMq);
  colorSchemeMq.addEventListener('change', onColorSchemeChange);
  if (isInvitationEntry || session.phase === 'update-password') {
    return;
  }
  const initialRoute = router.currentRoute.value.name;
  await session.boot();
  if (initialRoute === 'register' && session.canRegister) {
    session.phase = 'register';
  }
});
onUnmounted(() => {
  mq.removeEventListener('change', onMq);
  colorSchemeMq.removeEventListener('change', onColorSchemeChange);
});

watch(
  () => session.phase,
  (phase) => {
    if (phase === 'register' && !session.canRegister) {
      session.phase = 'lock';
      return;
    }
    const target = routeForPhase(phase);
    if (target === 'update-password' && typeof window !== 'undefined' && window.location.pathname === '/update-password') {
      // Pertahankan query ?key=... pada URL undangan awal.
    } else if (router.currentRoute.value.name !== target) {
      void router.replace({ name: target });
    }
    if (phase === 'desktop' && !modules.settings && !modules.settingsLoading) {
      void modules.loadSettings();
    }
    if (phase === 'desktop' && !modules.brandSettings && !modules.brandSettingsLoading) {
      void modules.loadBrandSettings();
    }
  },
  { immediate: true },
);

watch(
  () => modules.settings?.theme.value,
  (themeValue) => {
    if (themeValue) applyTheme(themeValue);
  },
  { immediate: true },
);

watch(
  () => modules.brandSettings?.brand.value,
  (brandValue) => {
    if (brandValue) applyBrand(brandValue);
  },
  { immediate: true },
);
</script>

<template>
  <main class="os" :class="{ narrow }">
    <GlassScrollbar />
    <Transition name="t-screen">
      <BootScreen v-if="session.phase === 'boot'" />
      <DesktopView v-else-if="session.phase === 'desktop'" :narrow="narrow" />
      <RegisterView v-else-if="session.phase === 'register' && session.canRegister" />
      <PendingView v-else-if="session.phase === 'pending'" />
      <UpdatePasswordView v-else-if="session.phase === 'update-password'" />
      <LoginView v-else />
    </Transition>
  </main>
</template>
