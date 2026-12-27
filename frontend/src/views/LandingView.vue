<script setup>
import LandingNav from '@/components/landing/LandingNav.vue'
import HeroSection from '@/components/landing/HeroSection.vue'
import FeatureGrid from '@/components/landing/FeatureGrid.vue'
import HowItWorks from '@/components/landing/HowItWorks.vue'
import ArchitectureSection from '@/components/landing/ArchitectureSection.vue'
import MetricsSection from '@/components/landing/MetricsSection.vue'
import PricingSection from '@/components/landing/PricingSection.vue'
import FaqSection from '@/components/landing/FaqSection.vue'
import LandingFooter from '@/components/landing/LandingFooter.vue'
</script>

<template>
  <div class="min-h-screen bg-app">
    <LandingNav />
    <main id="main">
      <HeroSection />
      <FeatureGrid />
      <HowItWorks />
      <ArchitectureSection />
      <MetricsSection />
      <PricingSection />
      <FaqSection />
    </main>
    <LandingFooter />
  </div>
</template>
