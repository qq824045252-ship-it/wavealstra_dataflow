# CP3# 产线导出功能阈值报警显示修复说明

## 问题描述

**现象**: 页面表格中同时显示警告(橙色)和严重告警(红色)，但导出Excel/PDF时只有严重告警显示红色，警告告警没有显示橙色。

**根本原因**: `exportToExcel` 和 `exportToPDF` 函数在调用 `getAlarmLevel` 判断报警等级时，**缺少第三个参数 `rowData`（整行数据）**。

## 影响范围

此问题影响以下功能：
- 历史记录导出Excel
- 历史记录导出PDF

## 问题分析

### 报警判断函数签名

```typescript
const getAlarmLevel = (
  field: string,
  value: number | string,
  rowData?: Record<string, any>,  // 可选参数，但动态阈值模式下必需
) => 'normal' | 'warning' | 'critical'
```

### 动态阈值模式依赖 rowData

```typescript
// getAlarmLevel 内部逻辑 (第201-238行)
if (isDynamic && config.refField && rowData) {
  // 动态阈值模式：基于基准字段值计算实际阈值
  const refValueRaw = rowData[refKey] ?? rowData[config.refField];
  if (refValueRaw !== undefined && refValueRaw !== null) {
    const refValue = Number(refValueRaw);
    if (!isNaN(refValue)) {
      // 计算实际阈值
      warningMin = refValue + config.warningOffsetMin;
      warningMax = refValue + config.warningOffsetMax;
      criticalMin = refValue + config.criticalOffsetMin;
      criticalMax = refValue + config.criticalOffsetMax;
    }
  }
}
```

### 调用方式对比

| 场景 | 调用代码 | rowData传递 | 动态阈值是否生效 |
|------|---------|------------|----------------|
| **页面表格显示** | `getAlarmLevel(col.prop, scope.row[col.prop], scope.row)` | ✅ 有 | ✅ 正常 |
| **Excel导出(修复前)** | `getAlarmLevel(colProp, value)` | ❌ 无 | ❌ 失效 |
| **PDF导出(修复前)** | `getAlarmLevel(colProp, value)` | ❌ 无 | ❌ 失效 |

### 为什么缺少 rowData 会导致警告不显示

1. **动态阈值模式下**：无法获取基准字段值，无法计算实际阈值边界
2. **字段匹配问题**：`rowData` 用于辅助字段名映射，缺失时可能导致配置匹配失败
3. **优先级判断错误**：阈值边界计算错误导致 `critical`/`warning` 判断错误

## 修复内容

### 修改文件

**文件**: `src/views/production/space-pouch/cp3/index.vue`

### 修改详情

#### 1. Excel导出函数 (exportToExcel)

**位置**: 第1155-1161行，第1178行

**修复前**:
```typescript
const getCellCss = (colProp: string, value: any) => {
  const level = getAlarmLevel(colProp, value);
  // ...
};

// 调用处
const css = col.isNumeric ? getCellCss(col.prop, cellValue) : '';
```

**修复后**:
```typescript
const getCellCss = (colProp: string, value: any, rowData?: any) => {
  const level = getAlarmLevel(colProp, value, rowData);
  // ...
};

// 调用处
const css = col.isNumeric ? getCellCss(col.prop, cellValue, item) : '';
```

#### 2. PDF导出函数 (exportToPDF)

**位置**: 第1230-1235行，第1320-1323行

**修复前**:
```typescript
const getCellStyle = (colProp: string, value: any) => {
  const level = getAlarmLevel(colProp, value);
  // ...
};

// 调用处
const style =
  col.prop !== 'timestamp' && col.isNumeric
    ? getCellStyle(col.prop, rawValue)
    : '';
```

**修复后**:
```typescript
const getCellStyle = (colProp: string, value: any, rowData?: any) => {
  const level = getAlarmLevel(colProp, value, rowData);
  // ...
};

// 调用处
const style =
  col.prop !== 'timestamp' && col.isNumeric
    ? getCellStyle(col.prop, rawValue, item)
    : '';
```

## 修复验证

### 测试场景

1. **固定阈值模式**：设置固定上下限，验证导出颜色与页面一致
2. **动态阈值模式**：设置基于其他字段偏移的动态阈值，验证导出颜色正确
3. **混合模式**：部分字段固定阈值、部分动态阈值，验证各字段独立生效

### 预期结果

- 严重告警(critical)：显示为 **红色** `#dc2626` + 粗体
- 警告告警(warning)：显示为 **橙色** `#f97316` + 粗体
- 正常(normal)：默认颜色

## 其他产线检查

此问题可能存在于其他产线页面，建议检查以下文件：

- `src/views/production/space-pouch/cp5-1/index.vue`
- `src/views/production/space-pouch/cp5-2/index.vue`
- `src/views/production/space-pouch/cp5-3/index.vue`
- `src/views/production/space-pouch/pbp/index.vue`
- `src/views/production/space-pouch/ssp1/index.vue`
- `src/views/production/space-pouch/ssp2/index.vue`
- `src/views/production/space-pouch/thf/index.vue`

**检查方法**:
```bash
grep -n "getAlarmLevel(colProp, value)" */index.vue
grep -n "getAlarmLevel(col.prop, cellValue)" */index.vue
```

如果存在缺少 `rowData` 参数的调用，需要同样修复。

## 相关代码位置

| 函数 | 行号范围 | 说明 |
|------|---------|------|
| `getAlarmLevel` | 176-263 | 报警等级判断核心函数 |
| `exportToExcel` | 1148-1221 | Excel导出函数 |
| `exportToPDF` | 1223-1350 | PDF导出函数 |
| 表格渲染 | 1465-1476 | 页面实时表格显示 |

---

**修复时间**: 2026-03-18
**修复人员**: Claude
**影响版本**: CP3# 产线页面 (vue-vben-admin-5.5.9)
