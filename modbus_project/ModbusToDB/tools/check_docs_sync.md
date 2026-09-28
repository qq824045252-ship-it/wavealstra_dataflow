# check_docs_sync.py 功能说明

## 文件定位

这是一个用于强制检查 `ModbusToDB` 文档同步的校验脚本。

## 核心功能

### 1. 修改前后的一致性检查

- 检查 `ModbusToDB` 下被修改的 `.py` 文件。
- 逐个匹配同名 `.md` 文档。
- 如果 `.py` 改了但对应 `.md` 没改，就直接返回失败。

### 2. 文档索引校验

- 如果 `ModbusToDB` 下新增、删除或重命名了 `.md` 文件。
- 脚本会要求同时更新 `ModbusToDB/文档索引.md`。

### 3. 可复用于本地和 CI

支持两种运行方式：

```powershell
uv run python ModbusToDB/tools/check_docs_sync.py --staged
uv run python ModbusToDB/tools/check_docs_sync.py --from-ref origin/main --to-ref HEAD
```

## 适用场景

- `lefthook` 的 pre-commit 校验
- GitHub Actions / CI 校验
- 本地手工检查

## 退出结果

- `0`：通过
- `1`：失败，通常表示代码改动和文档改动没有同步

## 使用建议

如果这个脚本报错，优先检查：

1. 你有没有同时更新对应的 `.md` 文档。
2. 你有没有在新增或删除文档时同步更新 `文档索引.md`。
3. 你是不是只改了代码，没有改文档。
