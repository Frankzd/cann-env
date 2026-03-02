# cann-env

华为昇腾 CANN 环境管理工具，提供一键部署和环境管理功能。

## 功能特性

- 🚀 **一键部署**: 克隆后运行 `install.sh` 即可完成配置
- 🔄 **自动恢复**: 重启后一键恢复环境
- 🛠️ **完整功能**: 集成 `setcann` 交互式菜单和 `mancann` 管理器
- 💾 **多环境支持**: 自动识别 WebIDE 和本地环境

## 快速开始

### 步骤 1: 克隆仓库

```bash
git clone https://github.com/Frankzd/cann-env.git
cd cann-env
```

### 步骤 2: 运行安装脚本

```bash
bash install.sh
```

安装脚本会：
1. 自动检测环境类型（WebIDE / 本地环境）
2. 显示默认路径配置
3. 提示确认或输入自定义路径
4. 自动配置 `~/.bashrc`

### 步骤 3: 开始使用

新终端自动加载 CANN 环境，或手动执行：

```bash
source cann-env.sh
```

---

## 命令说明

### 主命令 (setcann)

| 命令 | 说明 |
|------|------|
| `setcann` | 打开交互式菜单 |
| `setcann 1` | 加载 CANN 环境到当前 Shell |
| `setcann 2` | 运行 CANN 管理器 (mancann) |
| `setcann 3` | 列出所有已安装环境 |
| `setcann 4` | 快速加载上次使用的环境 |
| `setcann 5` | 保存当前环境为默认 |
| `setcann 6` | 修改路径配置 |

### 快捷命令

| 命令 | 说明 |
|------|------|
| `cann` | 交互式选择并加载 CANN 环境 |
| `cann-list` | 列出所有已安装环境 |
| `cann-last` | 加载上次使用的环境 |
| `mancann` | 运行 CANN 管理器（交互式） |

---

## 环境类型

### WebIDE 环境

- 检测条件：存在 `/mnt/workspace/gitCode` 目录
- 特点：`/mnt/workspace/gitCode/` 目录在重启后内容保持不变
- 默认路径：
  - 下载目录: `/mnt/workspace/gitCode/download-cann`
  - 安装目录: `/mnt/workspace/gitCode/install-cann`

### 本地环境

- 检测条件：不存在 `/mnt/workspace/gitCode` 目录
- 特点：用户个人环境，重启后数据会重置
- 默认路径：
  - 下载目录: `~/open-cann/download-cann`
  - 安装目录: `~/open-cann/install-cann`

---

## 目录结构

```
cann-env/
├── cann-env.sh           # 主脚本（source 加载）
├── install.sh           # 一键安装脚本
├── README.md           # 本文档
├── mancann/
│   └── cann_manager.py # CANN 管理器 (Python)
└── config/             # 本地配置（不提交）
    ├── cann_paths.conf
    └── .cann_selected_env
```

---

## 工作原理

### 1. 环境自动检测

脚本会自动检测环境类型：
- WebIDE：存在 `/mnt/workspace/gitCode` 目录
- 本地环境：其他情况

### 2. 配置文件

- `config/cann_paths.conf`: 存储用户配置的路径
- `config/.cann_selected_env`: 记录默认加载的 CANN 环境

### 3. 自动加载

每次 sourced 时自动：
1. 读取配置文件
2. 加载默认 CANN 环境（如果存在）

---

## 常见问题

### Q: 重启后需要重新配置吗？

**不需要**。配置保存在 `config/` 目录下，重启后保持不变。

### Q: 如何重新部署？

```bash
bash install.sh
```

### Q: 下载目录和安装目录有什么区别？

- **下载目录**: 存放 CANN 安装包（.run 文件）
- **安装目录**: CANN 实际安装的目标位置

---

## 依赖要求

- Bash 4.0+
- Python 3（用于 mancann）

---

## 许可证

MIT License
