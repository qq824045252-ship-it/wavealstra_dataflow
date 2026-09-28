# data-statistics/ - 数据统计

> 生产日报表生成与预览页面（与 PDF 导出保持一致）。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~1543 | 生产数据统计报表生成与预览 |

## 关键模块结构

| 行号 | 区块 | 用途 |
|------|------|------|
| `index.vue:1-9` | imports | 关键依赖：`#/api/production` / `#/config/production-lines` / `#/api/config` |
| `index.vue:10-50` | 状态变量 | `showApiInfo` / `activeRange` / `startDate` / `endDate` / `previewing` |
| `index.vue:55` | `thresholdCache` | **内存缓存** Map，避免重复请求阈值配置 |
| `index.vue:57-62` | `quickRanges` | 快捷日期范围（今日/昨日/本周/本月） |
| `index.vue:65-88` | `lineGroups` | 产线分组（太空包/纸袋/灌充） |
| `index.vue:91-100` | `defaultSelected` | 默认选中所有产线 |
| `index.vue:110-138` | `setQuickRange(type)` | 快捷日期范围设置 |
| `index.vue:141-160` | `checkApiConnection()` | **API 连接检测**（3秒超时） |
| `index.vue:163-166` | `onMounted` | 页面挂载时检测API + 设置今日 |
| `index.vue:168-175` | `getItemTimestamp()` | 时间戳提取（兼容 `日期时间` / `ts` / `timestamp`） |
| `index.vue:184-191` | `isInRange()` | 日期范围判断 |
| `index.vue:203-216` | `resolveLineInfo()` | 产线信息解析（从 `PRODUCTION_LINES` 配置） |
| `index.vue:237-247` | `parseNumber()` / `formatNumber()` | 数值解析与格式化 |
| `index.vue:256-270` | `getLineType()` | **产线类型判断**（pbp/thf/fibc） |
| `index.vue:272-305` | `findWeightColumn()` | **重量列自动发现**（不同产线字段名不同） |
| `index.vue:307-322` | `findBatchColumn()` | 批号列发现 |
| `index.vue:324-422` | `loadThresholdRules(device)` | **阈值规则加载**（带缓存） |
| `index.vue:457-` | `checkThresholdLevel()` | 阈值告警级别判断（支持固定/动态阈值） |
| `index.vue:539-717` | `calculateDailyStats()` | **核心统计函数**：包数/重量/不良率/标准差 |
| `index.vue:720-` | `handlePreview()` | **预览入口**（form submit 触发） |
| `index.vue:1388` | `<form @submit.prevent="handlePreview">` | 预览表单 |

## 数据流程

```
用户点击"预览" 
  → handlePreview() (index.vue:720)
    → 遍历选中的产线 selectedLines
      → getProductionData() API 调用
        → calculateDailyStats() 计算统计
          → loadThresholdRules() 加载阈值（带缓存）
    → 生成 HTML 报表（KPI 卡片 + 批号明细表）
    → previewData.html 渲染到模板
```

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 预览报"后端未连接" | `apiConnected = false` | `index.vue:141-160` `checkApiConnection()` |
| 重量列计算为 0 | `findWeightColumn` 没找到匹配字段 | `index.vue:272-305`，不同产线字段名不同（`bzzl` / `合计质量(kg)` / `bclz` 等） |
| 不良率始终 0 | 阈值规则未加载 | `index.vue:324-422`，检查 `thresholdCache` |
| PBP 产线没数据 | PBP 用 `合计质量(kg)` 而非 `合计重量(kg)` | `index.vue:280-285` |
| THF 灌充产线平均值为空 | THF 需查找 `gcjdz` / `灌冲静电值` | `index.vue:621-631` |
| 阈值不报警 | `rule.enabled === false` | `index.vue:466` |
| 动态阈值不生效 | `refField` 在数据中找不到 | `index.vue:474-480` |
| 报"暂无数据" | 日期范围不对 | `index.vue:766` `isInRange()` |

## 修改指南

| 任务 | 位置 | 注意 |
|------|------|------|
| 新增产线类型 | `getLineType()` `index.vue:256-270` + `findWeightColumn()` `index.vue:272-305` | 注意不同产线字段差异 |
| 添加新的统计指标 | `calculateDailyStats()` `index.vue:539-717` | 返回对象中加字段 |
| 修改 KPI 卡片 | 搜索 `kpiCards` `index.vue:857-861` | |
| 修改报表样式 | 搜索 `<style scoped>` 区块 | HTML 内联样式在 `index.vue:865-870` |
| 修默认选中产线 | `defaultSelected` `index.vue:91-100` | 改 key 值（`cp5_1` 等） |
| 添加新快捷范围 | `quickRanges` `index.vue:57-62` + `setQuickRange()` 117-138 | |

## 修改影响范围警告

| 修改 | 影响 |
|------|------|
| 改 `calculateDailyStats()` | 所有预览/导出报表的数字都会变 |
| 改 `findWeightColumn()` | 所有产线的重量统计 |
| 改 `getLineType()` | 影响统计函数对不同产线的字段选择 |
| 改 `lineGroups` | 前端显示的产线分组下拉 |
| 改 `thresholdCache` 缓存机制 | 阈值配置变更生效速度 |

## 阈值系统重要说明

本页面使用**前端**阈值检查（用于报表显示），但**生产环境的告警由后端统一处理**：
- 告警存储在 TDengine
- 告警中心（`dashboard/alert-center/`）从后端 API 获取
- 详情参考：`modbus_project/Monitor/` 后端监控服务
