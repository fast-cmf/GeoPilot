<script lang="ts" setup>
import { onMounted, ref } from 'vue';

import { Page } from '@vben/common-ui';
import { Card, Col, Row, Statistic, Tag, message } from 'ant-design-vue';

import { readGeoDashboardApi, type GeoDashboard } from '#/modules/geo/api/geo';

const dashboard = ref<GeoDashboard>();
const loading = ref(false);

async function load() {
  loading.value = true;
  try {
    dashboard.value = await readGeoDashboardApi();
  } catch {
    message.error('GEO 总览加载失败，请检查当前租户是否已开通 GEO 模块');
  } finally {
    loading.value = false;
  }
}

onMounted(() => void load());
</script>

<template>
  <Page auto-content-height>
    <div class="flex h-full flex-col gap-4 overflow-auto p-4">
      <div class="flex items-center justify-between">
        <div>
          <div class="text-xl font-semibold">GEO 可见度总览</div>
          <div class="mt-1 text-sm text-gray-500">跨 AI 模型跟踪品牌提及、竞品表现和引用证据</div>
        </div>
        <Tag color="blue">多模型架构</Tag>
      </div>
      <Row :gutter="[16, 16]">
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="监测品牌" :value="dashboard?.brand_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="竞品数量" :value="dashboard?.competitor_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="监测问题" :value="dashboard?.active_prompt_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="已连接模型" :value="dashboard?.enabled_provider_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="监测任务" :value="dashboard?.run_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="回答证据" :value="dashboard?.answer_count ?? 0" /></Card>
        </Col>
        <Col :xs="24" :sm="12" :xl="6">
          <Card :loading="loading"><Statistic title="品牌提及率" :value="dashboard?.brand_mention_rate ?? 0" suffix="%" :precision="2" /></Card>
        </Col>
      </Row>
      <Card title="最近一次监测任务" :loading="loading">
        <template v-if="dashboard?.latest_run">
          <div class="flex flex-wrap items-center gap-3">
            <Tag color="processing">{{ dashboard.latest_run.status }}</Tag>
            <span>问题：{{ dashboard.latest_run.prompt_count }}</span>
            <span>模型：{{ dashboard.latest_run.provider_count }}</span>
            <span>完成：{{ dashboard.latest_run.completed_queries }}</span>
            <span>失败：{{ dashboard.latest_run.failed_queries }}</span>
          </div>
        </template>
        <span v-else class="text-gray-500">暂无监测任务。先配置品牌、监测问题和 AI 模型连接。</span>
      </Card>
      <Card>
        <div class="font-medium">当前版本说明</div>
        <p class="mt-2 text-sm text-gray-500">
          GEO 数据模型、租户隔离和管理 API 已进入第一阶段。下一阶段将接入 OpenAI、Anthropic、Gemini、Perplexity 和 DeepSeek 官方 API，并建立可重试、可计费的监测任务执行链路。
        </p>
      </Card>
    </div>
  </Page>
</template>
