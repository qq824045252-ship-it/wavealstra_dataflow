# PDF 报表硬编码参考手册

> 文件: `Fastapi/services/production_pdf.py`（约609行）
>
> PDF 生成基于 fpdf2 库，完全不读取 `report_config.json`，所有内容、布局、列定义均在代码中硬编码。
> 本文档列出所有硬编码项及其在代码中的位置，方便修改时快速定位。
>
> *索引更新时间: 2026-03-19*

---

## 1. 页面与字体设置

| 项目 | 硬编码值 | 代码位置 |
|------|---------|---------|
| 页面方向 | 横向 (Landscape) | `DashboardPDF.__init__` — `orientation='L'` |
| 页面尺寸 | A4 | `DashboardPDF.__init__` — `format='A4'` |
| 页面单位 | 毫米 (mm) | `DashboardPDF.__init__` — `unit='mm'` |
| 自动分页下边距 | 12mm | `set_auto_page_break(auto=True, margin=12)` |
| 左右边距 | 15mm | `self.margin_lr = 15` |
| 字体搜索顺序 | MSYH → SimHei → SimSun → Helvetica | `DashboardPDF.__init__` 字体注册循环 |
| 字体搜索路径 | `C:\Windows\Fonts`, `C:\Users\user\AppData\Local\...` | `DashboardPDF.__init__`（注意: 第二个路径为旧用户路径硬编码） |

---

## 2. 颜色方案 (COLORS 字典)

所有颜色定义在文件顶部的 `COLORS` 字典中：

| 颜色键名 | RGB 值 | 十六进制 | 用途 |
|----------|--------|---------|------|
| `primary` | (30, 41, 59) | #1E293B | 标题/主文字 |
| `accent` | (59, 130, 246) | #3B82F6 | 主色/强调 |
| `accent_dark` | (37, 99, 235) | #2563EB | 深蓝辅助色/导航栏文字 |
| `text_muted` | (100, 116, 139) | #64748B | 柔和文字/标签 |
| `text_dark` | (51, 65, 85) | #334155 | 表格数据文字 |
| `success` | (5, 150, 105) | #059669 | 成功绿/不良率文字 |
| `danger` | (220, 38, 38) | #DC2626 | 警示红（未使用） |
| `white` | (255, 255, 255) | #FFFFFF | 白色背景 |
| `page_bg` | (248, 249, 250) | #F8F9FA | 页面底色 |
| `nav_bg` | (255, 255, 255) | #FFFFFF | 导航栏背景 |
| `nav_border` | (229, 231, 235) | #E5E7EB | 导航栏底线 |
| `card_border` | (226, 232, 240) | #E2E8F0 | 卡片边框 |
| `kpi_border` | (59, 130, 246) | #3B82F6 | KPI 卡片边框（蓝色） |
| `grid` | (226, 232, 240) | #E2E8F0 | 表格网格线 |
| `header_bg` | (241, 245, 249) | #F1F5F9 | 表头背景 |
| `header_txt` | (100, 116, 139) | #64748B | 表头文字 |
| `row_alt` | (248, 250, 252) | #F8FAFC | 斑马纹交替行 |
| `section_bg` | (248, 250, 252) | #F8FAFC | 节标题/页脚背景 |
| `total_row_bg` | (224, 242, 254) | #E0F2FE | 合计行背景（未使用） |

---

## 3. PDF 结构总览

```
第1页: 概览页
├── 顶部导航栏            draw_top_nav()
├── 标题区               draw_title_section()
├── 4个 KPI 大卡片        draw_kpi_cards()
├── 3个二级统计卡片        draw_secondary_stats()
├── 节标题 "各产线生产概况"  draw_section_header()
├── 汇总表格 (8列)        draw_summary_table()
└── 页脚状态栏            draw_footer_bar()

第2~N页: 产线详情页 (每个产线一组)         draw_batch_detail_page()
├── 面包屑导航            "生产数据 / 产线报表 / {产线名}"
├── 产线标题              "产线: {产线名}"
├── 7个 KPI 卡片 (4+3布局)
├── 节标题 "各批次生产统计（部分数据）"
└── 批次明细表 (11列)      _draw_batch_table()
    └── (自动分页，每页重绘表头)
```

---

## 4. 概览页硬编码内容

### 4.1 顶部导航栏 — `draw_top_nav()`

| 项目 | 硬编码值 |
|------|---------|
| 左侧文字 | `■  DataReports` |
| 右侧文字 | `OP` |
| 导航栏高度 | 10mm |
| 左侧字号 | 10pt Bold |
| 右侧字号 | 9pt Bold |

### 4.2 标题区 — `draw_title_section()`

| 项目 | 硬编码值 |
|------|---------|
| 标题字号 | 18pt Bold |
| 日期徽章字号 | 8pt |
| 验证文字 | `✓  数据完整性验证通过` |
| 标题区总高度 | 20mm |

### 4.3 KPI 大卡片 — `export_production_pdf()` 调用 `draw_kpi_cards()`

4 个卡片，固定内容：

| 序号 | 标签 | 数据来源 (stats 字典键) | 格式 |
|------|------|----------------------|------|
| 1 | `总生产包数` | `total_packages` | 千分位整数 |
| 2 | `平均每包重量(KG)` | `avg_weight` | 2位小数 |
| 3 | `重量标准差(KG)` | `weight_std` | 4位小数 |
| 4 | `重量不良包数` | `defect_count` | 千分位整数 |

卡片尺寸：高度 22mm，间距 3mm，标签字号 7pt，数值字号 16pt Bold

### 4.4 二级统计卡片 — `export_production_pdf()` 调用 `draw_secondary_stats()`

3 个卡片，固定内容：

| 序号 | 标签 | 数据来源 | 格式 |
|------|------|---------|------|
| 1 | `上限规格(KG)` | `max_weight` | 2位小数 |
| 2 | `下限规格(KG)` | `min_weight` | 2位小数 |
| 3 | `重量不良率(%)` | `defect_rate` | 2位小数 + % |

卡片尺寸：高度 12mm，间距 3mm

### 4.5 汇总表格

**节标题**: `各产线生产概况`

**列定义** (8列，固定)：

| 列号 | 列头 | 数据来源 | 宽度比例 |
|------|------|---------|---------|
| 1 | `产线` | 产线显示名 | 0.7 |
| 2 | `总生产包数` | `total_packages` | 0.8 |
| 3 | `上限规格(KG)` | `max_weight` | 0.9 |
| 4 | `下限规格(KG)` | `min_weight` | 0.9 |
| 5 | `重量不良包数` | `defect_count` | 0.8 |
| 6 | `重量不良率(%)` | `defect_rate` | 0.8 |
| 7 | `平均每包重量(KG)` | `avg_weight` | 1.0 |
| 8 | `重量标准差(KG)` | `weight_std` | 0.9 |

行高 9mm，表头字号 6.5pt，数据字号 7pt

### 4.6 页脚状态栏 — `draw_footer_bar()`

| 项目 | 硬编码值 |
|------|---------|
| 状态图标 | `●` (绿色) |
| 状态文字 | `系统健康: 最佳运行状态` |
| 右侧文字 | `报表日期: {日期}` |
| 高度 | 10mm |

---

## 5. 产线详情页硬编码内容

### 5.1 面包屑导航

格式: `生产数据  /  产线报表  /  {产线名}`，字号 7pt

### 5.2 产线标题

格式: `产线: {产线名}`，字号 18pt Bold

### 5.3 产线 KPI 卡片 (7个，每行4个)

| 序号 | 标签 | 数据来源 | 格式 |
|------|------|---------|------|
| 1 | `总生产包数` | `total_packages` | 千分位整数 |
| 2 | `上限规格(KG)` | `max_weight` | 2位小数 |
| 3 | `下限规格(KG)` | `min_weight` | 2位小数 |
| 4 | `重量不良包数` | `defect_count` | 千分位整数 |
| 5 | `重量不良率(%)` | `defect_rate` | 2位小数 |
| 6 | `平均每包重量(KG)` | `avg_weight` | 2位小数 |
| 7 | `重量标准差(KG)` | `weight_std` | 4位小数 |

卡片布局: 每行4个，高度 20mm，间距 3mm，标签字号 6.5pt，数值字号 14pt Bold

### 5.4 批次明细表

**节标题**: `各批次生产统计（部分数据）`

**列定义** (11列，固定)：

| 列号 | 列头 | 数据来源 | 宽度比例 |
|------|------|---------|---------|
| 1 | `序号` | 自增序号 | 0.5 |
| 2 | `批号` | `batch_id` / `批号` 列 | 1.4 |
| 3 | `品级` | `品级` / `grade` / `pj` 列 | 0.6 |
| 4 | `Lot no.` | `Lot no.` / `LOT NO.` / `lot` 列 | 0.7 |
| 5 | `上限规格(kg)` | 该批次 `max_weight` | 0.8 |
| 6 | `下限规格(kg)` | 该批次 `min_weight` | 0.8 |
| 7 | `总生产包数` | 该批次 `total_packages` | 0.7 |
| 8 | `重量不良包数` | 该批次 `defect_count` | 0.7 |
| 9 | `重量不良率` | 该批次 `defect_rate` | 0.8 |
| 10 | `平均每包重量` | 该批次 `avg_weight` | 0.9 |
| 11 | `重量标准差` | 该批次 `weight_std` | 0.8 |

行高 8.5mm，表头字号 6pt，数据字号 6.5pt

---

## 6. 数据列自动识别 (硬编码候选列名)

### 6.1 重量列查找 — `_find_weight_column()`（production_pdf.py 内置）

按顺序匹配，返回第一个存在的列：

```
包装重量(KG) → bzzl → bzzl_cn → 包装重量 → weight → 包装重量(kg)
→ ab_cumulative → 合计质量(kg) → bclz → 磅秤量值(kg)
```

### 6.2 重量列查找 — `ReportScheduler._find_weight_column()`（按产线类型）

| 产线类型 | 候选列（按优先级） |
|---------|-----------------|
| **纸袋 (pbp)** | `ab_cumulative` → `合计质量(kg)` → `zdsjzl1` → `A称实际重量(kg)` |
| **罐充 (thf)** | `bclz` → `磅秤量值(kg)` |
| **太空包 (fibc/默认)** | `包装重量(KG)` → `bzzl` → `bzzl_cn` → `包装重量` → `weight` → `包装重量(kg)` |

### 6.3 批号列查找 — `_find_batch_column()`

```
batch_id → 批号 → batch → lot_no → LOT NO. → Lot no.
```

### 6.4 品级列查找 — `_get_col_value()` 调用

```
品级 → grade → 等级 → pj
```

### 6.5 Lot No. 列查找 — `_get_col_value()` 调用

```
Lot no. → LOT NO. → lot_no → lot
```

---

## 7. 产线类型识别 — `ReportScheduler._get_line_type()`

| 类型 | 产线名匹配 | 列名推断 |
|------|-----------|---------|
| **fibc** (太空包) | `cp5_1`, `cp5_2`, `cp5_3`, `cp3`, `ssp1`, `ssp2` | 含 `bzzl_cn` 或 `包装重量(kg)` |
| **pbp** (纸袋) | `pbp`, `pbp_merged` | 含 `zdsjzl1` 或 `A称实际重量(kg)` |
| **thf** (罐充) | `thf` | 含 `bclz` 或 `磅秤量值(kg)` |

---

## 8. 统计指标计算 — `ReportScheduler._calculate_daily_statistics()`

| 指标键名 | 计算方式 | 备注 |
|----------|---------|------|
| `total_packages` | `len(df)` | 数据行数 = 总包数 |
| `max_weight` | `df[weight_col].max()` | 当日实际最大重量 |
| `min_weight` | `df[weight_col].min()` | 当日实际最小重量 |
| `avg_weight` | `df[weight_col].mean()` | 平均重量 |
| `weight_std` | `df[weight_col].std()` | 标准差 |
| `defect_count` | 遍历行逐条检查阈值规则 | 触发 warning/critical 则计数 |
| `defect_rate` | `defect_count / total_packages * 100` | 百分比 |
| `batches` | `df[batch_col].dropna().unique()` | 批号列表 |
| `line_type` | `_get_line_type(df)` | 产线类型标识 |

**纸袋额外指标**:
| 指标键名 | 候选列 |
|----------|-------|
| `avg_weight_a` | `zdsjzl1` / `A称实际重量(kg)` |
| `avg_weight_b` | `zdsjzl2` / `B称实际重量(kg)` |

**罐充额外指标**:
| 指标键名 | 候选列 |
|----------|-------|
| `avg_static_value` | `gcjdz` / `灌冲静电值` |

> **注意**: 纸袋/罐充的额外指标虽然在统计中计算了，但 PDF 渲染时并未使用，KPI 卡片和表格列均为通用的重量指标。

---

## 9. report_config.json 实际生效范围

| 功能 | 配置字段 | 对 PDF | 对 CSV |
|------|---------|--------|--------|
| 是否生成 | `basic.enable_pdf` | ✅ 生效 | — |
| 是否生成 | `basic.enable_csv` | — | ✅ 生效 |
| 输出目录 | `basic.output_dirs` | ✅ 复制到多目录 | ✅ 复制到多目录 |
| 产线列表 | `production_lines` | ✅ 决定查询哪些产线 | ✅ |
| 产线映射 | `line_mapping` | ✅ 产线名称转显示名 | ✅ |
| 列选择 | `report_contents.{线}.csv.columns` | ❌ 不生效 | ✅ 生效 |
| 列重命名 | `report_contents.{线}.csv.column_names` | ❌ 不生效 | ✅ 生效 |
| 小数位数 | `report_contents.{线}.csv.column_names[].decimals` | ❌ 不生效 | ✅ 生效 |
| 页面配置 | `report_contents.{线}.pages` | ❌ 不生效 | ❌ 不生效 |
| 图表配置 | `report_contents.{线}.charts` | ❌ 不生效 | ❌ 不生效 |

---

## 10. 修改指南

### 要修改 KPI 卡片内容

在 `export_production_pdf()` 函数中找到 `pdf.draw_kpi_cards([...])` 和 `pdf.draw_secondary_stats([...])` 调用，修改列表内容。

### 要修改汇总表格列

在 `export_production_pdf()` 中找到 `summary_headers = [...]`，修改列头列表，同时修改下方 `summary_rows.append([...])` 中的数据填充。

### 要修改批次明细表列

在 `export_production_pdf()` 中找到 `detail_headers = [...]`，修改列头列表，同时修改下方 `batch_rows.append([...])` 中的数据填充。

### 要修改表格列宽比例

- 汇总表: `draw_summary_table()` 中 `if n == 8: ratios = [...]`
- 批次表: `_draw_batch_table()` 中 `if n == 11: ratios = [...]`

### 要修改颜色

修改文件顶部 `COLORS` 字典。

### 要修改字号/间距

各 `draw_*` 方法内的 `set_font()` 和尺寸常量（`card_h`、`row_h`、`gap` 等）。

### 要新增产线类型的特殊列

1. 在 `Fastapi/services/report_scheduler.py` -> `_get_line_type()` 添加类型识别
2. 在 `_find_weight_column()` 添加该类型的重量列候选
3. 在 `_calculate_daily_statistics()` 添加该类型的额外统计
4. 在 `Fastapi/services/production_pdf.py` -> `export_production_pdf()` 中使用额外统计数据
