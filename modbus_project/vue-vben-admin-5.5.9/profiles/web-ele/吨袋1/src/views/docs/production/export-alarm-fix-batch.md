# 导出功能阈值报警显示批量修复汇总

## 修复概述

**问题**: 历史记录导出Excel/PDF时，只有严重告警显示红色，警告告警没有显示橙色。页面表格中两者都能正常显示。

**根本原因**: `exportToExcel` 和 `exportToPDF` 函数在调用 `getAlarmLevel` 判断报警等级时，缺少第三个参数 `rowData`（整行数据），导致动态阈值模式失效。

**修复时间**: 2026-03-18

---

## 受影响文件清单

### ModbusToWeb 目录 (7个文件)

| 序号 | 产线 | 文件路径 | 状态 |
|------|------|----------|------|
| 1 | CP3# | `production/space-pouch/cp3/index.vue` | ✅ 已修复 |
| 2 | CP5-1# | `production/space-pouch/cp5-1/index.vue` | ✅ 已修复 |
| 3 | CP5-2# | `production/space-pouch/cp5-2/index.vue` | ✅ 已修复 |
| 4 | CP5-3# | `production/space-pouch/cp5-3/index.vue` | ✅ 已修复 |
| 5 | PBP | `production/space-pouch/pbp/index.vue` | ✅ 已修复 |
| 6 | SSP1 | `production/space-pouch/ssp1/index.vue` | ✅ 已修复 |
| 7 | SSP2 | `production/space-pouch/ssp2/index.vue` | ✅ 已修复 |
| 8 | THF | `production/space-pouch/thf/index.vue` | ✅ 已修复 |

### ModbusToWeb_single 目录 (9个文件)

| 序号 | 产线 | 文件路径 | 状态 |
|------|------|----------|------|
| 1 | CP3# | `production/space-pouch/cp3/index.vue` | ✅ 已修复 |
| 2 | CP5-1# | `production/space-pouch/cp5-1/index.vue` | ✅ 已修复 |
| 3 | CP5-2# | `production/space-pouch/cp5-2/index.vue` | ✅ 已修复 |
| 4 | CP5-3# | `production/space-pouch/cp5-3/index.vue` | ✅ 已修复 |
| 5 | PBP | `production/space-pouch/pbp/index.vue` | ✅ 已修复 |
| 6 | SSP1 | `production/space-pouch/ssp1/index.vue` | ✅ 已修复 |
| 7 | SSP2 | `production/space-pouch/ssp2/index.vue` | ✅ 已修复 |
| 8 | THF | `production/space-pouch/thf/index.vue` | ✅ 已修复 |
| 9 | BBPM-1 | `production/BulkBag/bbpm-1/index.vue` | ✅ 已修复 |

---

## 修复内容

每个文件需要修改 **4处** 代码：

### 1. Excel导出 - getCellCss 函数定义

**修复前**:
```typescript
const getCellCss = (colProp: string, value: any) => {
  const level = getAlarmLevel(colProp, value);
```

**修复后**:
```typescript
const getCellCss = (colProp: string, value: any, rowData?: any) => {
  const level = getAlarmLevel(colProp, value, rowData);
```

### 2. Excel导出 - getCellCss 函数调用

**修复前**:
```typescript
const css = col.isNumeric ? getCellCss(col.prop, cellValue) : '';
```

**修复后**:
```typescript
const css = col.isNumeric ? getCellCss(col.prop, cellValue, item) : '';
```

### 3. PDF导出 - getCellStyle 函数定义

**修复前**:
```typescript
const getCellStyle = (colProp: string, value: any) => {
  const level = getAlarmLevel(colProp, value);
```

**修复后**:
```typescript
const getCellStyle = (colProp: string, value: any, rowData?: any) => {
  const level = getAlarmLevel(colProp, value, rowData);
```

### 4. PDF导出 - getCellStyle 函数调用

**修复前**:
```typescript
? getCellStyle(col.prop, rawValue)
```

**修复后**:
```typescript
? getCellStyle(col.prop, rawValue, item)
```

---

## 技术说明

### 为什么需要 rowData 参数

`getAlarmLevel` 函数支持 **动态阈值模式**，需要根据基准字段值计算实际阈值：

```typescript
if (isDynamic && config.refField && rowData) {
  // 从 rowData 获取基准字段值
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

### 页面表格 vs 导出的调用对比

| 场景 | 调用代码 | rowData传递 |
|------|----------|-------------|
| **页面表格显示** | `getAlarmLevel(col.prop, scope.row[col.prop], scope.row)` | ✅ 有 |
| **Excel导出(修复后)** | `getAlarmLevel(colProp, value, rowData)` | ✅ 有 |
| **PDF导出(修复后)** | `getAlarmLevel(colProp, value, rowData)` | ✅ 有 |

---

## 验证方法

### 1. 固定阈值模式测试

1. 设置字段的固定阈值上下限
2. 查询历史记录
3. 导出Excel/PDF，验证报警颜色与页面表格一致

### 2. 动态阈值模式测试

1. 设置动态阈值，选择基准字段和偏移量
2. 查询历史记录
3. 导出Excel/PDF，验证动态计算后的报警颜色正确

### 3. 预期结果

- 严重告警 (critical): **红色** `#dc2626` + 粗体
- 警告告警 (warning): **橙色** `#f97316` + 粗体
- 正常 (normal): 默认颜色

---

## 相关文档

- [CP3# 产线导出报警修复详细说明](./export-alarm-fix.md)

---

**修复人员**: Claude
**修复日期**: 2026-03-18
**总计修复文件**: 17个
**总计修改点**: 68处 (17文件 × 4处)
