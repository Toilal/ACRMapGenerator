<script setup lang="ts">
import { ref } from "vue";

defineProps<{ name: string }>();
const clicks = ref(0);
</script>

<template>
  <v-btn @click="clicks++">{{ name }}: {{ clicks }}</v-btn>
</template>
