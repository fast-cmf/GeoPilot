<script lang="ts" setup>
import { computed, onMounted, ref } from 'vue';

import { Page } from '@vben/common-ui';
import { Button, Input, Table, message } from 'ant-design-vue';

import {
  listGeoBrandsApi,
  listGeoCompetitorsApi,
  listGeoPromptsApi,
  listGeoProvidersApi,
  listGeoRunsApi,
} from '#/modules/geo/api/geo';

type ListKind = 'brands' | 'competitors' | 'prompts' | 'providers' | 'runs' | 'reports';

const props = defineProps<{ kind: ListKind; title: string }>();
const rows = ref<Record<string, any>[]>([]);
const loading = ref(false);
const keyword = ref('');

const columns = computed(() => {
  const definitions: Record<ListKind, Array<{ title: string; dataIndex: string; key?: string }>> = {
    brands: [
      { title: '品牌名称', dataIndex: 'name' },
      { title: '所属行业', dataIndex: 'industry' },
      { title: '官网', dataIndex: 'website_url' },
      { title: '别名', dataIndex: 'aliases' },
    ],
    competitors: [
      { title: '竞品名称', dataIndex: 'name' },
      { title: '所属品牌 ID', dataIndex: 'brand_id' },
      { title: '官网', dataIndex: 'website_url' },
      { title: '状态', dataIndex: 'is_active' },
    ],
    prompts: [
      { title: '监测问题', dataIndex: 'prompt_text' },
      { title: '主题', dataIndex: 'topic' },
      { title: '意图', dataIndex: 'intent' },
      { title: '地区', dataIndex: 'country_code' },
      { title: '频率（小时）', dataIndex: 'frequency_hours' },
    ],
    providers: [
      { title: '连接名称', dataIndex: 'display_name' },
      { title: '模型服务商', dataIndex: 'provider_code' },
      { title: '模型', dataIndex: 'model_name' },
      { title: '密钥尾号', dataIndex: 'api_key_hint' },
      { title: '连接状态', dataIndex: 'is_enabled' },
    ],
    runs: [
      { title: '任务编号', dataIndex: 'id' },
      { title: '状态', dataIndex: 'status' },
      { title: '问题数', dataIndex: 'prompt_count' },
      { title: '模型数', dataIndex: 'provider_count' },
      { title: '查询总数', dataIndex: 'total_queries' },
      { title: '完成数', dataIndex: 'completed_queries' },
      { title: '失败数', dataIndex: 'failed_queries' },
      { title: '估算成本（USD）', dataIndex: 'estimated_cost_usd' },
    ],
    reports: [],
  };
  return definitions[props.kind];
});

async function load() {
  if (props.kind === 'reports') {
    rows.value = [];
    return;
  }
  loading.value = true;
  try {
    const params = { keyword: keyword.value.trim() || undefined, page: 1, page_size: 50 };
    let result;
    switch (props.kind) {
      case 'brands':
        result = await listGeoBrandsApi(params);
        break;
      case 'competitors':
        result = await listGeoCompetitorsApi(params);
        break;
      case 'prompts':
        result = await listGeoPromptsApi(params);
        break;
      case 'providers':
        result = await listGeoProvidersApi({ page: 1, page_size: 50 });
        break;
      case 'runs':
        result = await listGeoRunsApi({ page: 1, page_size: 50 });
        break;
    }
    rows.value = result?.items ?? [];
  } catch {
    message.error('加载 GEO 数据失败，请检查登录状态和模块权限');
  } finally {
    loading.value = false;
  }
}

onMounted(() => void load());
</script>

<template>
  <Page auto-content-height>
    <div class="flex h-full flex-col gap-4 p-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="text-lg font-semibold">{{ title }}</div>
        <div class="flex items-center gap-2">
          <Input
            v-model:value="keyword"
            allow-clear
            class="w-64"
            placeholder="输入关键词搜索"
            @press-enter="load"
          />
          <Button type="primary" :loading="loading" @click="load">搜索</Button>
          <Button :loading="loading" @click="load">刷新</Button>
        </div>
      </div>
      <div v-if="kind === 'reports'" class="rounded border border-dashed p-8 text-center text-gray-500">
        报告中心将在监测执行和分析指标完成后开放。
      </div>
      <Table
        v-else
        :columns="columns"
        :data-source="rows"
        :loading="loading"
        :pagination="{ pageSize: 20, showSizeChanger: true }"
        row-key="id"
        size="middle"
        :scroll="{ x: 900 }"
      />
      <div class="text-xs text-gray-500">
        当前页面为第一阶段数据浏览界面。新增、编辑和监测执行操作将在后续阶段接入。
      </div>
    </div>
  </Page>
</template>
