import type { ComponentRecordType } from '@vben/types';

export const modulePageMap: ComponentRecordType = {
  ...import.meta.glob('../modules/geo_monitoring/views/**/*.vue'),
};
