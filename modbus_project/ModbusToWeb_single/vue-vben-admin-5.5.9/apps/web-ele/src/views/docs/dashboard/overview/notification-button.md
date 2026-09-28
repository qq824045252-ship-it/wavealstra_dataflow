# Dashboard Overview 顶部通知按钮运行说明

## 1. 结论

`http://localhost:5778/dashboard/overview` 页面右上角的“通知按钮”不是 `overview/index.vue` 页面内部单独实现的功能，而是 **全局布局层的通知组件**。

它的运行方式是：

1. 页面进入 `/dashboard/overview`。
2. 页面被 `BasicLayout` 包裹，布局通过 `#notification` 插槽挂载顶部通知组件。
3. 布局组件在挂载时启动 `startAlertMonitor()`。
4. 前端每 30 秒向后端 `/api/alerts` 拉取一次“当天未读告警”。
5. 拉到的数据写入 Pinia 的 `alertStore`。
6. `basic.vue` 监听 `alertStore.alerts.length`，把告警转换成通知列表，显示在顶部铃铛按钮里。
7. 点击“查看全部”跳转到告警中心；点击“清空”只会处理前端 store，不会把“已读”状态同步到后端。

因此，这个按钮本质上是一个 **基于告警系统的前端轮询通知入口**，不是独立的通知业务系统。

---

## 2. 涉及文件

### 页面入口

- `apps/web-ele/src/views/dashboard/overview/index.vue`

职责：

- 展示系统概览卡片、产线状态、系统指标。
- 每 30 秒拉取一次当日告警统计。
- 只负责“概览页上的告警数字和产线是否有告警标记”。
- **不直接控制顶部通知按钮的弹层内容。**

### 顶部通知按钮的实际实现

- `apps/web-ele/src/layouts/basic.vue`

职责：

- 在 `BasicLayout` 的 `#notification` 插槽中挂载 `Notification` 组件。
- 启动和停止全局告警监控服务。
- 将 `alertStore` 中的未读告警映射成顶部通知列表。
- 处理通知按钮的 `clear` 和 `view-all` 事件。

### 告警轮询服务

- `apps/web-ele/src/services/alertMonitor.ts`

职责：

- 每 30 秒向后端请求最新未读告警。
- 把后端告警格式转换成前端通知格式。
- 调用 `alertStore.addAlertsBatch()` 更新 Pinia store。

### 告警状态存储

- `apps/web-ele/src/store/alert.ts`

职责：

- 存放实时告警 `alerts` 和历史告警 `historyAlerts`。
- 做本地 `localStorage` 持久化。
- 提供 `markAsRead`、`addAlertsBatch` 等方法。

### 后端告警接口

- `Fastapi/api/alerts.py`

职责：

- 提供 `/api/alerts` 查询接口。
- 支持按 `is_read`、日期范围、产线、告警类型过滤。
- 提供 `/api/alerts/{alert_id}/read` 已读接口。

---

## 3. 运行链路

## 3.1 页面访问阶段

访问地址：

```text
http://localhost:5778/dashboard/overview
```

虽然路由进入的是 `dashboard/overview/index.vue`，但页面顶部铃铛按钮来自外层布局：

```vue
<BasicLayout>
  <template #notification>
    <Notification
      :dot="showDot"
      :notifications="notifications"
      :hide-mark-all="true"
      @clear="handleNoticeClear"
      @view-all="handleViewAll"
    />
  </template>
</BasicLayout>
```

这说明：

- `overview` 页面只是显示在布局内部。
- 顶部通知按钮是整个后台框架共享的全局组件。
- 只要进入这个布局，通知按钮机制就会运行，不只是在 `overview` 页面。

---

## 3.2 告警监控启动阶段

在 `basic.vue` 的 `onMounted()` 中：

```ts
onMounted(() => {
  setupDailyClearTimer();
  startAlertMonitor();
});
```

这里有两个动作：

1. 设置每日 23:59 的清零定时器。
2. 启动全局告警监控服务。

其中和通知按钮直接相关的是：

```ts
startAlertMonitor();
```

---

## 3.3 前端轮询后端告警接口

`alertMonitor.ts` 的核心机制是定时轮询：

```ts
const FETCH_INTERVAL = 30_000;
```

启动时会：

1. 立即执行一次 `fetchAlertsFromBackend()`。
2. 之后每 30 秒执行一次。

请求的接口是：

```text
/api/alerts?is_read=false&start_date=当天&end_date=当天&limit=50&offset=0&format=json
```

说明：

- 只拉取“当天未读告警”。
- 最多取 50 条。
- 数据源来自后端告警表，不是 `overview` 页面自己生成。

---

## 3.4 后端数据转前端通知数据

后端返回的数据会在 `alertMonitor.ts` 中转换，例如：

- `critical` 转成前端 `error`
- `timestamp` 转成本地时间字符串
- 根据产线生成头像地址

转换后的对象再批量写入 store：

```ts
alertStore.addAlertsBatch(alerts);
```

在 `alertStore` 中：

- `alerts` 表示实时未读告警。
- `historyAlerts` 表示历史记录。
- 数据会同步写入 `localStorage`：
  - `alert_realtime_alerts`
  - `alert_history_alerts`

这意味着：

- 刷新浏览器后，前端可以先从本地恢复一部分状态。
- 但权威数据源仍然是后端 `/api/alerts`。

---

## 3.5 store 到顶部通知按钮的映射

`basic.vue` 中并不是直接把 `alertStore.alerts` 传给通知组件，而是做了一层映射：

```ts
watch(
  () => alertStore.alerts.length,
  () => {
    const validAlerts = alertStore.alerts.filter(
      (alert) => !clearedAlertIds.value.has(alert.id),
    );

    const limitedAlerts = validAlerts.slice(0, 50);

    notificationList.value = limitedAlerts.map(
      (alert) => ({
        avatar: alert.avatar || 'https://avatar.vercel.sh/vercel.svg?text=Alert',
        date: alert.date,
        isRead: alert.isRead,
        message: alert.message,
        title: alert.title,
        id: alert.id,
      }),
    );
  },
  { immediate: true },
);
```

这里的逻辑是：

1. 监听实时告警数量变化。
2. 过滤掉被标记为已清除的告警 ID。
3. 最多展示 50 条。
4. 转成 `Notification` 组件需要的结构。

`showDot` 的计算方式是：

```ts
const showDot = computed(() =>
  notifications.value.some((item) => !item.isRead),
);
```

也就是说，只要通知列表里还有未读项，顶部铃铛按钮就显示红点。

---

## 4. 用户点击按钮后的行为

## 4.1 打开通知弹层

用户点击右上角铃铛按钮后，显示的是 `Notification` 组件的下拉/弹层内容。

内容来源是：

```ts
:notifications="notifications"
```

所以弹层里看到的数据，本质上就是 `notificationList.value` 当前内容。

---

## 4.2 点击“查看全部”

对应方法：

```ts
function handleViewAll() {
  router.push('/dashboard/alert-center');
}
```

运行方式：

- 不做额外数据处理。
- 直接跳转到 `/dashboard/alert-center`。
- 在告警中心页面中，再由该页面单独请求后端告警数据。

也就是说，“查看全部”不是展开本地全部通知，而是进入一个独立的告警中心页面。

---

## 4.3 点击“清空”

对应方法：

```ts
function handleNoticeClear() {
  notificationList.value.forEach((item: any) => {
    if (item.id) {
      alertStore.markAsRead(item.id);
    }
  });

  notificationList.value = [];
  clearedAlertIds.value.clear();
}
```

实际行为：

1. 遍历当前通知列表。
2. 调用 `alertStore.markAsRead(item.id)`。
3. 这会把该告警从前端 `alerts` 移到前端 `historyAlerts`。
4. 然后清空当前顶部通知列表。

### 关键点

这里的“已读”是 **前端 store 级别** 的处理，不是后端数据库级别的处理。

原因是当前顶部通知逻辑里：

- 调用了 `alertStore.markAsRead()`
- **没有调用** `markAlertAsRead(alertId)`
- 也 **没有调用** `/api/alerts/{id}/read`

因此：

- 当前页面上通知会消失。
- `localStorage` 中状态会更新。
- 但后端仍可能保持 `is_read = false`。
- 下一轮 30 秒轮询时，这些告警仍可能再次从后端拉回来。

这表示顶部通知按钮当前更像是：

- “前端临时清空视图”
- 而不是“真正把后端告警标记为已读”

---

## 5. 与 overview 页面本身的关系

`overview/index.vue` 也会每 30 秒请求一次告警数据，但它的目的和顶部通知不同。

`overview` 页面对告警的使用方式是：

1. 请求当天所有告警。
2. 统计严重告警数、警告数、总数。
3. 判断每条产线是否存在告警。
4. 把结果显示在概览卡片和产线卡片上。

所以可以把两者区分为：

### overview 页面

- 关注“统计展示”
- 用于页面上的告警数字、产线高亮

### 顶部通知按钮

- 关注“未读通知入口”
- 用于展示轮询得到的最新告警列表

两者都依赖后端告警接口，但用途不同，代码也不在同一个文件中。

---

## 6. 每日 23:59 清零机制

`basic.vue` 中还有一个额外机制：

```ts
clearRealtimeAlerts();
```

它会在每日 23:59 执行，清空：

- `alertStore.alerts`
- `alertStore.historyAlerts`
- `notificationList`
- 对应的 `localStorage`

这意味着顶部通知按钮还有一个时间驱动行为：

- 每天 23:59 前端本地告警状态会被整体清空一次。

注意：

- 这依然只是前端本地清空。
- 如果后端数据库中的告警记录仍满足未读条件，后续轮询时仍可能重新出现在顶部通知里。

---

## 7. 实际运行方式总结

可以把顶部通知按钮理解成下面这条链路：

```text
用户进入 /dashboard/overview
  -> 加载全局 BasicLayout
  -> BasicLayout 挂载 Notification 组件
  -> onMounted 启动 startAlertMonitor()
  -> 前端每 30 秒请求 /api/alerts 获取当天未读告警
  -> 写入 Pinia alertStore
  -> basic.vue 监听 store 并生成 notificationList
  -> 顶部铃铛按钮显示红点和通知条目
  -> 点击“查看全部”跳转告警中心
  -> 点击“清空”仅清理前端 store / 本地显示
```

---

## 8. 当前实现的特点与注意事项

### 优点

- 实现简单，和后端告警系统解耦清晰。
- 顶部通知按钮可以全局复用，不依赖某个具体业务页面。
- 前端有 `localStorage` 持久化，刷新后体验较连续。

### 当前注意点

1. 顶部通知的“清空”没有同步后端已读状态。
2. 前端轮询的是“后端未读告警”，因此清空后可能再次出现。
3. `overview` 页和顶部通知都在 30 秒轮询，会存在一定重复请求。
4. `watch(() => alertStore.alerts.length)` 只监听长度变化，不监听对象内容深改。

---

## 9. 如果要改成“真正已读”的标准做法

如果希望顶部通知按钮点击清空后，不再被下一轮轮询重新带回，建议改成：

1. 在 `handleNoticeClear()` 中调用前端 API `markAlertAsRead(alertId)`。
2. 由后端执行 `/api/alerts/{alert_id}/read`，更新数据库 `is_read=true`。
3. 成功后再更新前端 `alertStore`。

这样通知按钮的行为就会变成：

- 前端清除
- 后端同步已读
- 下次轮询不会重复拉回

---

## 10. 一句话说明

`dashboard/overview` 的通知按钮本质上是 **挂在全局布局上的告警通知入口**：前端通过 30 秒轮询后端未读告警，把结果写入 Pinia store，再映射成顶部铃铛通知；当前“清空”只清前端，不会把后端记录真正设为已读。