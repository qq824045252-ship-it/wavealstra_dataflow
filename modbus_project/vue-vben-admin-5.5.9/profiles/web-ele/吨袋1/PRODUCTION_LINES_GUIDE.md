# 生产线数据 API 使用指南

## 概述

本项目已经统一了产线名称到数据库子表的映射关系。前端应优先使用**产线名称**(如 `'THF#'`)调用 API,而不是设备地址(如 `'d_127_0_0_1_5027'`)。

## 架构说明

### 后端映射机制

FastAPI 在 `db_query_config.json` 中维护了产线到子表的映射:

```json
{
  "line_to_sub_table_mapping": {
    "CP3#": "cp3",
    "CP5-1#": "cp5_1",
    "CP5-2#": "cp5_2",
    "CP5-3#": "cp5_3",
    "PBP#": "pbp",
    "SSP1#": "ssp1",
    "SSP2#": "ssp2",
    "THF#": "thf"
  }
}
```

### 前端映射机制

前端在 `@/config/production-lines.ts` 中维护了统一的产线配置:

```typescript
export const PRODUCTION_LINES: ProductionLineConfig[] = [
  {
    displayName: 'THF',
    lineName: 'THF#', // API 调用使用
    subTable: 'thf', // 数据库物理表名
    deviceAddress: 'd_127_0_0_1_5027', // 设备地址(兼容)
    devicePort: '5027', // 端口号(备用)
    order: 8,
  },
  // ... 其他产线
];
```

## API 调用方式

### ✅ 推荐用法: 使用产线名称

```typescript
import { getProductionData } from '@/api/production';

// 使用产线名称 (带#号)
const data = await getProductionData('THF#');

// 也可以指定返回条数和时间范围
const data2 = await getProductionData('THF#', 100, {
  startTime: '2026-01-01',
  endTime: '2026-01-31',
});
```

### ✅ 兼容用法: 其他格式

`getProductionData` 函数支持多种输入格式,会自动转换为产线名称:

```typescript
// 1. 使用显示名称
const data = await getProductionData('THF');

// 2. 使用设备地址(兼容旧代码)
const data = await getProductionData('d_127_0_0_1_5027');

// 3. 直接使用子表名
const data = await getProductionData('thf');
```

## 产线名称规范化

前端提供了 `normalizeLineName` 函数,可以将任意格式的产线标识转换为标准的产线名称:

```typescript
import { normalizeLineName } from '@/config/production-lines';

console.log(normalizeLineName('THF#')); // 'THF#'
console.log(normalizeLineName('THF')); // 'THF#'
console.log(normalizeLineName('d_127_0_0_1_5027')); // 'THF#'
console.log(normalizeLineName('thf')); // 'THF#'
```

## 数据流转过程

```
前端: getProductionData('THF#')
  ↓
normalizeLineName('THF#') → 'THF#'
  ↓
API 请求: /api/production/data?sub_table=THF#
  ↓
FastAPI 映射: line_to_sub_table_mapping['THF#'] → 'thf'
  ↓
查询数据库: SELECT * FROM modbusdb.thf
  ↓
返回数据给前端
```

## 所有产线的标识对照表

| 显示名称 | 产线名称(API调用) | 数据库子表 | 设备地址(旧)     |
| -------- | ----------------- | ---------- | ---------------- |
| CP5-1    | CP5-1#            | cp5_1      | d_127_0_0_1_5020 |
| CP5-2    | CP5-2#            | cp5_2      | d_127_0_0_1_5021 |
| CP5-3    | CP5-3#            | cp5_3      | d_127_0_0_1_5022 |
| CP3      | CP3#              | cp3        | d_127_0_0_1_5023 |
| SSP1     | SSP1#             | ssp1       | d_127_0_0_1_5024 |
| SSP2     | SSP2#             | ssp2       | d_127_0_0_1_5025 |
| PBP      | PBP#              | pbp        | d_127_0_0_1_5026 |
| THF      | THF#              | thf        | d_127_0_0_1_5027 |

## 迁移指南

### 旧代码(不推荐)

```typescript
// ❌ 使用设备地址
const data = await getProductionData('d_127_0_0_1_5027');
```

### 新代码(推荐)

```typescript
// ✅ 使用产线名称
const data = await getProductionData('THF#');
```

### 批量迁移

如果你的代码中有多处使用设备地址,可以全局替换:

1. 查找所有 `getProductionData('d_127_0_0_1_502`
2. 根据端口号替换为对应的产线名称:
   - `5020` → `CP5-1#`
   - `5021` → `CP5-2#`
   - `5022` → `CP5-3#`
   - `5023` → `CP3#`
   - `5024` → `SSP1#`
   - `5025` → `SSP2#`
   - `5026` → `PBP#`
   - `5027` → `THF#`

## 辅助函数

### 获取产线配置

```typescript
import { getLineConfig } from '@/config/production-lines';

const config = getLineConfig('THF#');
console.log(config);
// {
//   displayName: 'THF',
//   lineName: 'THF#',
//   subTable: 'thf',
//   deviceAddress: 'd_127_0_0_1_5027',
//   devicePort: '5027',
//   order: 8
// }
```

### 获取所有产线名称

```typescript
import { getAllLineNames } from '@/config/production-lines';

const names = getAllLineNames();
// ['CP5-1#', 'CP5-2#', 'CP5-3#', 'CP3#', 'SSP1#', 'SSP2#', 'PBP#', 'THF#']
```

## 最佳实践

1. **新代码**: 始终使用产线名称(如 `'THF#'`)
2. **旧代码**: 可以继续使用设备地址,`normalizeLineName` 会自动转换
3. **配置文件**: 需要添加新产线时,同时更新:
   - 后端: `db_query_config.json` 的 `line_to_sub_table_mapping`
   - 前端: `@/config/production-lines.ts` 的 `PRODUCTION_LINES`
4. **类型安全**: 使用 `ProductionLineConfig` 接口确保类型正确

## 常见问题

### Q: 为什么要使用产线名称而不是设备地址?

A:

- **语义清晰**: `'THF#'` 比 `'d_127_0_0_1_5027'` 更易读
- **解耦**: 设备地址可能变化,产线名称更稳定
- **统一管理**: 前后端使用统一的映射配置

### Q: 旧代码会受影响吗?

A: 不会。前端 API 函数会自动转换各种格式为产线名称,向后兼容。

### Q: 如何添加新产线?

A:

1. 在后端 `db_query_config.json` 添加映射
2. 在前端 `@/config/production-lines.ts` 添加配置
3. 使用新的产线名称调用 API

## 相关文件

- 前端配置: `@/config/production-lines.ts`
- 后端配置: `Fastapi/db_query_config.json`
- API 函数: `@/api/production.ts`
- 示例页面: `@/views/production/space-pouch/thf/index.vue`

## 更新日志

- **2026-03-19**: 更新 ProductionLineConfig 接口文档(新增 devicePort 字段)；更新 getProductionData API 文档(新增 options 参数支持时间范围查询)
- **2026-01-08**: 创建统一的产线映射机制,替代设备地址调用方式
