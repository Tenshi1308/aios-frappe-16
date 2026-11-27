<script setup lang="ts">
import { computed, ref } from 'vue';
import { useRoute } from 'vue-router';
import { useSessionStore } from '../stores/session';
import { currentBrand, isDarkEffective } from '../utils/theme';
import lockupLightImg from '../assets/branding/finto-logo-utama-nobg.png';
import lockupDarkImg from '../assets/branding/finto-logo-pill-blue.png';
import EkasaMark from '../components/base/EkasaMark.vue';

const session = useSessionStore();
const route = useRoute();
const isFintoBrand = computed(() => currentBrand.value === 'finto');
const lockupSrc = computed(() => (isDarkEffective() ? lockupDarkImg : lockupLightImg));

const password = ref('');
const confirmPassword = ref('');
const localError = ref('');

const resetKey = computed(() => {
  const fromQuery = typeof route.query.key === 'string' ? route.query.key.trim() : '';
  return fromQuery || session.invitationKey;
});

const displayError = computed(() => localError.value || session.updatePasswordError);

async function submit() {
  if (session.updatingPassword) return;
  localError.value = '';
  if (!resetKey.value) {
    localError.value = 'Tautan undangan tidak memuat kunci aktivasi yang valid.';
    return;
  }
  if (!password.value) {
    localError.value = 'Kata sandi baru wajib diisi.';
    return;
  }
  if (password.value !== confirmPassword.value) {
    localError.value = 'Konfirmasi kata sandi tidak cocok.';
    return;
  }
  try {
    await session.submitUpdatePassword(resetKey.value, password.value);
    password.value = '';
    confirmPassword.value = '';
  } catch {
    // pesan aman sudah di session.updatePasswordError
  }
}

function backToLogin() {
  if (typeof window !== 'undefined' && window.location.pathname === '/update-password') {
    window.history.replaceState({}, '', '/lock');
  }
  void session.boot();
}
</script>

<template>
  <section class="lock wall">
    <div class="lock-clock">
      <div class="d">Aktivasi akun</div>
    </div>
    <form class="lock-card" @submit.prevent="submit">
      <template v-if="isFintoBrand">
        <img class="lock-lockup" :src="lockupSrc" alt="Finto OS" />
      </template>
      <template v-else>
        <div class="avatar xl"><EkasaMark :size="34" accent="var(--on-accent)" /></div>
        <div class="lock-name">Ekasa Desk</div>
      </template>
      <div class="lock-mail">Atur kata sandi untuk mulai masuk ke desktop</div>
      <div v-if="resetKey" class="lock-fields">
        <div class="lock-field">
          <input
            id="new-pw"
            v-model="password"
            type="password"
            placeholder="Kata sandi baru"
            autocomplete="new-password"
            aria-label="Kata sandi baru"
            required
          />
        </div>
        <div class="lock-field">
          <input
            id="confirm-pw"
            v-model="confirmPassword"
            type="password"
            placeholder="Konfirmasi kata sandi"
            autocomplete="new-password"
            aria-label="Konfirmasi kata sandi"
            required
          />
        </div>
      </div>
      <div v-else class="lock-error" role="alert">
        Tautan undangan tidak valid atau kunci aktivasi tidak ditemukan.
      </div>
      <div v-if="displayError" class="lock-error" role="alert">{{ displayError }}</div>
      <div class="lock-actions">
        <button v-if="resetKey" class="btn agent wide" type="submit" :disabled="session.updatingPassword">
          {{ session.updatingPassword ? 'Menyimpan…' : 'Simpan Kata Sandi' }}
        </button>
        <button class="lock-link" type="button" @click="backToLogin">Kembali ke halaman masuk</button>
      </div>
    </form>
    <div class="lock-foot"><span class="dot ok" /> AIOS · server terhubung</div>
  </section>
</template>
